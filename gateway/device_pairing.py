"""NCV1 client; secrets/session keys are memory-only. No legacy fallback."""
import hashlib,hmac,secrets,struct,time,threading
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
MAGIC=b'NCV1'
def identity(call,ssid):
    if not 1<=ssid<=199 or not call.isascii() or not 1<=len(call)<=6:raise ValueError('无效设备身份')
    return call.upper().encode().ljust(6,b'\0')+bytes([ssid])
def digest(key,label,transcript):return hmac.new(key,label+transcript,hashlib.sha256).digest()
class Client:
    def __init__(self,key,call,device_ssid,controller_ssid):
        if isinstance(key,str):
            if len(key)!=64:raise ValueError('设备密钥应为 64 位十六进制字符')
            key=bytes.fromhex(key)
        if len(key)!=32 or not 100<=controller_ssid<=199:raise ValueError('无效密钥或控制端 SSID')
        self.key=key;self.target=identity(call,device_ssid);self.id=identity(call,controller_ssid)
        self.cn=secrets.token_bytes(16);self.transcript=None;self.txkey=self.rxkey=None
        self.ready=False;self.txseq=self.rxseq=0;self.lock=threading.RLock();self.created=time.monotonic();self.last=self.created
    def header(self,op):return MAGIC+bytes([op])+self.target
    def hello(self):return self.header(1)+self.cn
    def ingest(self,p):
        with self.lock:
            if len(p)<12 or p[:4]!=MAGIC or p[5:12]!=self.id:raise ValueError('密钥报文身份不匹配')
            if p[4]==2 and not self.ready and self.key and len(p)==66:
                transcript=self.target+self.id+self.cn+p[12:34]
                if not hmac.compare_digest(digest(self.key,b'challenge',transcript),p[34:]):raise ValueError('设备密钥不匹配')
                self.transcript=transcript;self.txkey=digest(self.key,b'c2d',transcript);self.rxkey=digest(self.key,b'd2c',transcript)
                return 0,self.header(3)+self.cn+p[12:28]+digest(self.key,b'client',transcript)
            if p[4]==4 and not self.ready and self.transcript and len(p)==44:
                if not hmac.compare_digest(digest(self.rxkey,b'ready',self.transcript),p[12:]):raise ValueError('设备握手验证失败')
                self.ready=True;self.key=None;self.last=time.monotonic();return 0,None
            if p[4]!=5 or not self.ready or not 37<=len(p)<=549:raise ValueError('未认证或无效报文')
            seq=int.from_bytes(p[12:20],'big')
            if seq<=self.rxseq:raise ValueError('重放报文')
            try:data=AESGCM(self.rxkey).decrypt(MAGIC+p[12:20],p[21:],p[:21])
            except Exception as e:raise ValueError('报文认证失败') from e
            if p[20] not in (1,2,12):raise ValueError('不支持的报文类型')
            self.rxseq=seq;self.last=time.monotonic();return p[20],data
    def wrap(self,kind,data=b''):
        with self.lock:
            if not self.ready or kind not in (0,1,2,12) or len(data)>512:raise ValueError('设备尚未配对')
            self.txseq+=1;seq=struct.pack('>Q',self.txseq);head=self.header(5)+seq+bytes([kind])
            return head+AESGCM(self.txkey).encrypt(MAGIC+seq,data,head)
