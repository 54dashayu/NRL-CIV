"""One isolated, authenticated radio worker per invited account."""
import atexit, json, os, socket, sys, threading, time
from pathlib import Path
from flask import Flask, request, jsonify
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'gateway'))
from server import Gateway
from cloud.security import Verifier

class Lease:
    def __init__(self,g):self.g=g;self.lock=threading.RLock();self.owner=None;self.until=0
    def stop(self):
        with self.g.tx.mutex:
            s=self.g.tx.session
            if s:s['stop'].set();s['queue'].clear();s['phase']='stopping'
    def expire(self):
        with self.lock:
            if self.owner and time.monotonic()>=self.until:
                self.stop();self.owner=None
    def acquire(self,owner):
        self.expire()
        if self.owner not in (None,owner):raise ValueError('另一页面正在控制电台')
        if self.owner is None and self.g.tx.session:raise ValueError('正在等待上一次发射停止')
        self.owner=owner;self.until=time.monotonic()+5
    def check(self,owner):
        self.expire()
        if not self.owner or self.owner!=owner:raise ValueError('控制权已失效，请重新获取控制权')

def create_app(config=None,gateway=None):
    config=config or json.loads(Path(os.environ['NRL_WORKER_CONFIG']).read_text())
    app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=4096
    g=gateway or Gateway(config['gateway']);verify=Verifier(config['secret']);lease=Lease(g)
    app.extensions['nrl']=(g,lease);revoked={};pair_owner=None;pair_until=0
    fixed={k:g.cfg.get(k) for k in ('connection_mode','server_host','server_port','callsign','device_ssid','controller_ssid','private_room','device_ip')}
    if gateway is None:
        if g.cfg.get('connection_mode')!='remote':raise RuntimeError('Cloud worker requires remote mode')
        if not g.cfg.get('presets_file') or not Path(g.cfg['presets_file']).is_absolute():raise RuntimeError('An isolated absolute presets_file is required')
        # Only administrator-provisioned endpoints are used; never resolve browser input.
        endpoint=socket.gethostbyname(g.cfg['server_host'])
        import ipaddress
        if not ipaddress.ip_address(endpoint).is_global:raise RuntimeError('NRL server must resolve to a public address')
        g.remote_endpoint=(endpoint,g.cfg['server_port']);g.config_path=None
        g.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);g.sock.bind(('0.0.0.0',0));g.sock.settimeout(.2)
        threading.Thread(target=g.run_udp,daemon=True).start()
        def watch():
            nonlocal pair_owner
            while not g.stopping.wait(.2):
                lease.expire()
                with lease.lock:
                    if pair_owner and time.monotonic()>pair_until:
                        lease.stop();g.unpair_device();pair_owner=None;lease.owner=None
        threading.Thread(target=watch,daemon=True).start()
        def shutdown():
            lease.stop();until=time.monotonic()+5
            while g.tx.session and time.monotonic()<until:time.sleep(.05)
            Path(config['shutdown_state']).write_text(json.dumps(g.tx.status()))
            g.stopping.set();g.sock.close()
        atexit.register(shutdown)
    @app.before_request
    def authenticate():
        nonlocal pair_until
        try:
            with lease.lock:
                request.owner=verify.verify(request.method,request.full_path.rstrip('?'),request.get_data(),request.headers)
                if revoked.get(request.owner.split(':')[0],0)>time.monotonic():raise ValueError('revoked session')
        except (ValueError,KeyError,TypeError):return jsonify(error='内部认证失败'),403
        if config.get('device_pairing') and not request.path.startswith('/internal/'):
            if pair_owner!=request.owner.split(':')[0] or not g.pair_client or not g.pair_client.ready:
                return jsonify(error='设备配对已失效，请重新配对'),401
            pair_until=time.monotonic()+15
    @app.after_request
    def no_cache(response):response.headers['Cache-Control']='no-store';return response
    @app.post('/internal/pair')
    def pair():
        nonlocal pair_owner,pair_until
        if not config.get('device_pairing') or not g.cfg.get('require_pairing'):return jsonify(error='设备密钥模式尚未启用'),409
        data=request.get_json(silent=True) or {}
        try:
            with lease.lock:
                if g.pair_client:raise ValueError('已有页面配对，请先断开原连接')
                g.pair_device(data.get('key',''))
                pair_owner=request.owner;pair_until=time.monotonic()+15
            return jsonify(ok=True)
        except (ValueError,TypeError):return jsonify(error='配对失败：请核对设备密钥、房间及固件，或断开已有连接'),403
    @app.route('/api/lease',methods=['POST'])
    def acquire():
        try:
            with lease.lock:lease.acquire(request.owner)
            return jsonify(ok=True,expires_in=5)
        except ValueError as e:return jsonify(error=str(e)),409
    @app.route('/api/release',methods=['POST'])
    def release():
        with lease.lock:
            if lease.owner==request.owner:lease.stop();lease.owner=None
        return jsonify(ok=True)
    @app.route('/internal/revoke',methods=['POST'])
    def revoke():
        nonlocal pair_owner
        with lease.lock:
            for sid,expires in list(revoked.items()):
                if expires<time.monotonic():del revoked[sid]
            revoked[request.owner]=time.monotonic()+60
            if pair_owner==request.owner:g.unpair_device();pair_owner=None
            if lease.owner and lease.owner.split(':')[0]==request.owner:lease.stop();lease.owner=None
        return jsonify(ok=True)
    @app.route('/api/<name>',methods=['GET','POST'])
    def api(name):
        try:
            if request.method=='GET':
                if name=='status':return jsonify(g.status())
                if name=='connection':return jsonify(g.connection_settings())
                if name=='channels':return jsonify(g.presets())
                if name=='audio':return jsonify(g.audio_frames(int(request.args.get('after','0'))))
                return jsonify(error='不存在'),404
            with lease.lock:
                lease.check(request.owner)
                data=request.get_json()
                if not isinstance(data,dict):raise ValueError('请求格式错误')
                if name=='connection':
                    if any(data.get(k)!=v for k,v in fixed.items()):raise ValueError('云端台站身份和房间由管理员绑定，请联系管理员调整')
                    return jsonify(g.connection_settings())
                if name=='channels':return jsonify(g.presets(data))
                if name=='control':
                    if data.get('action')=='ptt_silence_test':raise ValueError('线上不开放诊断发射')
                    return jsonify(g.command(data.get('action'),data.get('value')))
                if name=='tx':
                    result=g.tx.request(data)
                    # Preparation can take longer than the lease; never keep a late start alive.
                    try:lease.check(request.owner)
                    except ValueError:lease.stop();raise
                    return jsonify(result)
            return jsonify(error='不存在'),404
        except TimeoutError as e:return jsonify(error=str(e)),504
        except (ValueError,KeyError,TypeError,OSError) as e:return jsonify(error=str(e)),409
    return app
