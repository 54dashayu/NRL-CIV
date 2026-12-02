"""Persist non-secret routing separately; serialize controller identity allocation."""
import fcntl, json, os
from pathlib import Path
from contextlib import contextmanager
FIELDS=('server_host','server_port','room_mode','private_room','controller_ssid')
class Routing:
    def __init__(self, config_file):
        self.config=Path(config_file) if config_file else None
        self.path=self.config.with_name('route.json') if self.config else None
    def load(self):
        if not self.path or not self.path.exists():return {}
        data=json.loads(self.path.read_text())
        return {k:data[k] for k in FIELDS if k in data}
    @contextmanager
    def reserve(self,cfg):
        if not self.path:
            yield;return
        root=self.config.parent.parent
        fd=os.open(root/'.routing.lock',os.O_CREAT|os.O_RDWR,0o600)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            for file in root.glob('*/config.json'):
                if file.resolve()==self.config.resolve():continue
                other=json.loads(file.read_text())['gateway']
                route=file.with_name('route.json')
                if route.exists():other.update(json.loads(route.read_text()))
                if (other.get('server_host'),other.get('server_port',60050),other.get('callsign'),other.get('controller_ssid'))==(cfg.get('server_host'),cfg.get('server_port',60050),cfg.get('callsign'),cfg.get('controller_ssid')):
                    raise ValueError('控制端 SSID 已被另一台站使用，请选择空闲号码')
            yield
        finally:
            fcntl.flock(fd,fcntl.LOCK_UN);os.close(fd)
    def save(self,cfg):
        if not self.path:return
        temp=self.path.with_suffix('.tmp')
        fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,'w') as f:
            json.dump({k:cfg[k] for k in FIELDS},f);f.flush();os.fsync(f.fileno())
        temp.replace(self.path)
    def authorize(self,key,save=False):
        import hashlib, hmac
        if not self.path:return False
        digest=hashlib.sha256(b'NRL routing authorization\0'+bytes.fromhex(key)).hexdigest()
        path=self.path.with_name('route-auth.json')
        if save:
            temp=path.with_suffix('.tmp');fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
            with os.fdopen(fd,'w') as f:json.dump({'key_hash':digest},f)
            temp.replace(path);return True
        return path.exists() and hmac.compare_digest(json.loads(path.read_text()).get('key_hash',''),digest)
