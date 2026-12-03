"""One isolated, authenticated radio worker per invited account."""
import atexit, json, os, socket, sys, threading, time
from pathlib import Path
from flask import Flask, request, jsonify
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'gateway'))
from server import Gateway
from cloud.security import Verifier
from cloud.routing import Routing, FIELDS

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
    app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=24576
    routing=Routing(config.get('routing_config') or os.environ.get('NRL_WORKER_CONFIG'))
    if gateway is None:config['gateway'].update(routing.load())
    g=gateway or Gateway(config['gateway']);verify=Verifier(config['secret']);lease=Lease(g)
    app.extensions['nrl']=(g,lease);revoked={};pair_owner=None;pair_until=0
    g.public_remote_only=True
    fixed={k:g.cfg.get(k) for k in ('connection_mode','callsign','device_ssid','device_ip')}
    if gateway is None:
        if g.cfg.get('connection_mode')!='remote':raise RuntimeError('Cloud worker requires remote mode')
        if not g.cfg.get('presets_file') or not Path(g.cfg['presets_file']).is_absolute():raise RuntimeError('An isolated absolute presets_file is required')
        # Resolve and pin a public endpoint; private destinations remain unavailable in cloud mode.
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
    def route_data(data):
        for k,v in fixed.items():
            if k in data and data[k]!=v:raise ValueError('连接方式和盒子身份由网关绑定，不能修改')
        update={k:data[k] for k in FIELDS if k in data}
        for k in ('server_port','controller_ssid','private_room'):
            if k in update:
                v=update[k]
                if isinstance(v,str) and v.isascii() and v.isdigit():update[k]=int(v)
                elif type(v) is not int:raise ValueError('端口、SSID 和房间编号必须为整数')
        return update
    def wait_route():
        deadline=time.monotonic()+6
        while not g.route_ready() and time.monotonic()<deadline:
            time.sleep(.05)
        if not g.route_ready():raise ValueError('主站未在线或房间申请未确认')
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
        if not isinstance(data,dict):return jsonify(error='请求格式错误'),400
        try:
            with lease.lock:
                if g.pair_client:raise ValueError('已有页面配对，请先断开原连接')
                update=route_data(data)
                old=dict(g.cfg)
                changed=any(old.get(k)!=v for k,v in update.items())
                if changed and not routing.authorize(data.get('key','')):raise ValueError('修改配对路由前，请先用当前 SSID 和房间方式成功配对一次，再在连接设置中修改')
                with routing.reserve({**old,**update}):
                    try:
                        if changed:g.connection_settings(update)
                        wait_route()
                        g.pair_device(data.get('key',''))
                        routing.save(g.cfg)
                        routing.authorize(data.get('key',''),save=True)
                    except Exception:
                        g.unpair_device()
                        if changed:g.connection_settings(old)
                        raise
                pair_owner=request.owner;pair_until=time.monotonic()+15
            return jsonify(ok=True)
        except (ValueError,TypeError,OSError) as e:return jsonify(error='配对失败：'+str(e)+'。请确认两端在同一房间且主站允许远控透传'),403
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
        nonlocal pair_owner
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
                    update=route_data(data)
                    if all(g.cfg.get(k)==v for k,v in update.items()):return jsonify(g.connection_settings())
                    with routing.reserve({**g.cfg,**update}):
                        old=dict(g.cfg)
                        try:
                            result=g.connection_settings(update)
                            routing.save(g.cfg)
                        except Exception:
                            if g.cfg!=old:g.connection_settings(old)
                            raise
                    pair_owner=None;lease.owner=None
                    return jsonify({**result,'requires_pairing':bool(config.get('device_pairing'))})
                if name=='room-forwarding':return jsonify(g.set_room_forwarding(data.get('mode')))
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
