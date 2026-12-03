"""Invitation-only HTTPS portal. Radio identities are administrator-bound."""
import hashlib, json, os, re, secrets, sqlite3, time, urllib.request, urllib.error
from pathlib import Path
from flask import Flask, request, jsonify, redirect, make_response, render_template_string, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from cloud.security import signed_headers
ROOT=Path(__file__).resolve().parents[1]
COOKIE='__Host-nrl_session'

class Connection(sqlite3.Connection):
    def __exit__(self,*args):
        try:return super().__exit__(*args)
        finally:self.close()

def db(path):
    c=sqlite3.connect(path,timeout=5,factory=Connection);c.row_factory=sqlite3.Row
    return c

def initialize(path):
    with db(path) as c:c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,password TEXT,invite TEXT UNIQUE,invite_until REAL,worker TEXT,secret TEXT);
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,user_id INTEGER NOT NULL,csrf TEXT NOT NULL,expires REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS attempts(key TEXT PRIMARY KEY,count INTEGER NOT NULL,until REAL NOT NULL);''')

def create_app(settings=None):
    settings=settings or json.loads(Path(os.environ['NRL_PORTAL_CONFIG']).read_text())
    app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=24576
    path=settings['database'];origin=settings['origin'];initialize(path);pairing=bool(settings.get('device_pairing'))
    def connect():return db(path)
    def worker(user,method,url,body=b'',owner=''):
        if not user['worker']:return {'error':'台站尚未分配，请联系管理员'},409
        headers=signed_headers(user['secret'],method,url,body,owner)
        req=urllib.request.Request(user['worker']+url,data=body if method=='POST' else None,headers=headers,method=method)
        try:
            with urllib.request.urlopen(req,timeout=25) as r:return json.loads(r.read()),r.status
        except urllib.error.HTTPError as e:return json.loads(e.read()),e.code
        except (OSError,ValueError):return {'error':'台站服务暂不可用'},503
    @app.before_request
    def auth():
        if request.host!=origin.split('://')[1]:return jsonify(error='无效站点'),400
        if request.method=='POST' and request.headers.get('Origin')!=origin:return jsonify(error='请求来源无效'),403
        request.user=None;request.sid=None;request.csrf=None
        raw=request.cookies.get(COOKIE,'');sid=hashlib.sha256(raw.encode()).hexdigest()
        with connect() as c:
            s=c.execute('SELECT * FROM sessions WHERE id=? AND expires>?',(sid,time.time())).fetchone()
            if s:
                request.user=c.execute('SELECT * FROM users WHERE id=?',(s['user_id'],)).fetchone();request.sid=sid;request.csrf=s['csrf']
        public=('/login','/activate','/cloud/auth.js','/cloud/auth.css','/healthz')
        if pairing:
            public=public+('/','/cloud/pair','/cloud/session','/cloud/pairing.js','/cloud/bootstrap.js','/panel.js','/controls.js','/mic.js','/mic-worklet.js','/vox.js','/connection.js','/room-forwarding.js','/style.css')
        if request.path not in public and not request.user:
            return (jsonify(error='请先登录'),401) if request.path.startswith(('/api/','/cloud/')) else redirect('/login')
        if request.method=='POST' and request.path not in ('/login','/activate','/cloud/pair'):
            if not secrets.compare_digest(request.headers.get('X-CSRF-Token',''),request.csrf or ''):return jsonify(error='会话校验失败'),403
    @app.after_request
    def headers(r):
        r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"})
        return r
    def throttled():
        # Nginx supplies real address and removes incoming spoofed value.
        key=request.headers.get('X-Real-IP',request.remote_addr);now=time.time()
        with connect() as c:
            c.execute('DELETE FROM attempts WHERE until<?',(now,))
            c.execute('INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1',(key,now+300))
            return c.execute('SELECT count FROM attempts WHERE key=?',(key,)).fetchone()[0]>12
    def issue(user_id,raw=None):
        raw=raw or secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32);sid=hashlib.sha256(raw.encode()).hexdigest()
        with connect() as c:
            c.execute('DELETE FROM sessions WHERE expires<?',(time.time(),))
            c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(sid,user_id,csrf,time.time()+43200))
        r=jsonify(ok=True);r.set_cookie(COOKIE,raw,secure=True,httponly=True,samesite='Strict',max_age=43200,path='/');return r
    @app.post('/cloud/pair')
    def pair():
        if not pairing:return jsonify(error='未启用设备密钥模式'),404
        if throttled():return jsonify(error='尝试过于频繁，请稍后重试'),429
        data=request.get_json(silent=True) or {}
        if not isinstance(data,dict):return jsonify(error='请求格式错误'),400
        call=str(data.get('callsign','')).strip().upper();ssid=str(data.get('device_ssid',''))
        key=data.get('key','')
        if not isinstance(key,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',key):return jsonify(error='请输入64位十六进制设备密钥'),400
        username=settings.get('pairing_routes',{}).get(call+'-'+ssid)
        with connect() as c:u=c.execute('SELECT * FROM users WHERE username=?',(username or '',)).fetchone()
        if not u:return jsonify(error='设备未配置到此网关'),403
        raw=secrets.token_urlsafe(32);sid=hashlib.sha256(raw.encode()).hexdigest()
        result,code=worker(u,'POST','/internal/pair',json.dumps({'key':key,**{k:data[k] for k in ('controller_ssid','room_mode','private_room') if k in data}}).encode(),sid)
        if code!=200:return jsonify(result),code
        return issue(u['id'],raw)
    @app.route('/login',methods=['GET','POST'])
    def login():
        if request.method=='GET':return send_from_directory(ROOT/'cloud/web','auth.html')
        if throttled():return jsonify(error='尝试过于频繁，请稍后重试'),429
        data=request.get_json(silent=True) or {};username=str(data.get('username','')).strip().lower();password=data.get('password','')
        if not isinstance(password,str) or len(password)>256:return jsonify(error='登录失败'),400
        with connect() as c:u=c.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
        if not u or not u['password'] or not check_password_hash(u['password'],password):return jsonify(error='账号或密码不正确'),401
        return issue(u['id'])
    @app.route('/activate',methods=['GET','POST'])
    def activate():
        if request.method=='GET':return send_from_directory(ROOT/'cloud/web','auth.html')
        if throttled():return jsonify(error='尝试过于频繁，请稍后重试'),429
        data=request.get_json(silent=True) or {};token=data.get('invite','');password=data.get('password','')
        if not isinstance(token,str) or not isinstance(password,str) or not 12<=len(password)<=256:return jsonify(error='密码须为 12–256 个字符'),400
        digest=hashlib.sha256(token.encode()).hexdigest()
        with connect() as c:
            u=c.execute('SELECT * FROM users WHERE invite=? AND invite_until>? AND password IS NULL',(digest,time.time())).fetchone()
            if not u:return jsonify(error='邀请无效或已过期'),400
            result=c.execute('UPDATE users SET password=?,invite=NULL WHERE id=? AND password IS NULL',(generate_password_hash(password),u['id']))
            if not result.rowcount:return jsonify(error='邀请已使用'),400
        return issue(u['id'])
    @app.get('/healthz')
    def health():return jsonify(service='NRL portal',ok=True)
    @app.get('/cloud/session')
    def session():
        if not request.user:return jsonify(paired=False,device_pairing=pairing)
        return jsonify(paired=True,device_pairing=pairing,username=request.user['username'],csrf=request.csrf,station_ready=bool(request.user['worker']))
    @app.post('/cloud/logout')
    def logout():
        with connect() as c:c.execute('DELETE FROM sessions WHERE id=?',(request.sid,))
        worker(request.user,'POST','/internal/revoke',b'{}',request.sid)
        r=jsonify(ok=True);r.delete_cookie(COOKIE,path='/',secure=True,httponly=True,samesite='Strict');return r
    @app.route('/api/<name>',methods=['GET','POST'])
    def proxy(name):
        if name not in ('status','connection','channels','audio','control','tx','lease','release','room-forwarding'):return jsonify(error='不存在'),404
        client=request.headers.get('X-NRL-Client','')
        if request.method=='POST' and not re.fullmatch(r'[a-f0-9]{32}',client):return jsonify(error='无效客户端'),400
        url=request.full_path.rstrip('?')
        payload,code=worker(request.user,request.method,url,request.get_data(),request.sid+':'+client)
        return jsonify(payload),code
    @app.get('/')
    def panel():
        html=(ROOT/'gateway/web/index.html').read_text().replace('<script src="/panel.js">','<script src="/cloud/bootstrap.js"></script><script src="/panel.js">')
        html=html.replace('<body>','<body><nav id="cloudBar"><span id="cloudIdentity">正在验证账号…</span><span id="cloudLease">控制权未获取</span><button id="cloudAcquire">获取控制权</button><button id="cloudLogout">退出登录</button></nav>')
        if pairing:
            html=html.replace('/cloud/bootstrap.js','/cloud/pairing.js')
            html=html.replace('退出登录','断开配对').replace('正在验证账号…','未配对 · 请输入盒子密钥')
            form='<form id="devicePairForm"><label>呼号 <input name="callsign" required maxlength="6" autocomplete="off"></label><label>盒子 SSID <input name="device_ssid" required type="number" min="1" max="99"></label><label>控制端 SSID <input name="controller_ssid" type="number" min="100" max="199" value="100" required></label><label>房间方式 <select name="room_mode"><option value="follow">跟随主站分配</option><option value="manual">手动申请房间</option></select></label><label>房间编号 <input name="private_room" type="number" min="0" max="4294967295" value="1" required></label><label>设备密钥 <input name="key" required type="password" minlength="64" maxlength="64" autocomplete="off"></label><button>配对设备</button><span id="pairMessage" role="status"></span></form>'
            html=html.replace('</nav>','</nav>'+form,1)
        html=html.replace('</head>','<link rel="stylesheet" href="/cloud/auth.css"></head>')
        return html
    @app.get('/cloud/<name>')
    def cloud_assets(name):
        if name not in ('auth.js','auth.css','bootstrap.js','pairing.js'):return '',404
        return send_from_directory(ROOT/'cloud/web',name)
    @app.get('/<name>')
    def assets(name):
        if name not in ('panel.js','controls.js','mic.js','mic-worklet.js','vox.js','connection.js','room-forwarding.js','style.css'):return '',404
        return send_from_directory(ROOT/'gateway/web',name)
    return app
