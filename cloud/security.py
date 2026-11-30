"""Authenticated portal-to-worker requests, never trusted browser headers."""
import hashlib, hmac, json, secrets, time

def signed_headers(secret, method, path, body, owner):
    stamp=str(int(time.time()));nonce=secrets.token_hex(16)
    context=json.dumps({'owner':owner,'time':stamp,'nonce':nonce},separators=(',',':'))
    digest=hmac.new(secret.encode(), context.encode()+b'\n'+method.encode()+b'\n'+path.encode()+b'\n'+body,hashlib.sha256).hexdigest()
    return {'X-NRL-Context':context,'X-NRL-Signature':digest,'Content-Type':'application/json'}

class Verifier:
    def __init__(self, secret):self.secret=secret;self.seen={}
    def verify(self, method, path, body, headers):
        context=headers.get('X-NRL-Context','');signature=headers.get('X-NRL-Signature','')
        expected=hmac.new(self.secret.encode(),context.encode()+b'\n'+method.encode()+b'\n'+path.encode()+b'\n'+body,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature,expected):raise ValueError('internal authentication required')
        data=json.loads(context);now=time.time()
        if abs(now-int(data['time']))>15 or not isinstance(data['owner'],str) or len(data['owner'])>160:raise ValueError('expired context')
        self.seen={key:expiry for key,expiry in self.seen.items() if expiry>now}
        if data['nonce'] in self.seen:raise ValueError('replayed context')
        self.seen[data['nonce']]=now+30
        return data['owner']
