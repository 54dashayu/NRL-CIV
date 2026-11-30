import ctypes as C,unittest,sys,secrets,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'gateway'))
from device_pairing import Client,identity
class Protocol(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();out=Path(cls.tmp.name)/'pair.dylib';src=ROOT/'firmware/security'
  subprocess.run(['c++','-std=c++17','-shared','-fPIC','-DNCV_HOST','-I'+str(src),'-I/opt/homebrew/opt/openssl@3/include',str(ROOT/'tests/pairing/host.cpp'),str(src/'ncv_session.cpp'),str(src/'ncv_crypto.cpp'),'-L/opt/homebrew/opt/openssl@3/lib','-lcrypto','-o',str(out)],check=True)
  cls.lib=C.CDLL(str(out));l=cls.lib;l.create.restype=C.c_void_p;l.init.argtypes=[C.c_void_p,C.c_char_p,C.c_char_p,C.c_char_p];l.receive.argtypes=[C.c_void_p,C.c_char_p,C.c_char_p,C.c_int,C.c_uint32,C.c_void_p,C.c_void_p];l.wrap.argtypes=[C.c_void_p,C.c_int,C.c_char_p,C.c_int,C.c_uint32,C.c_void_p];l.ready.argtypes=[C.c_void_p];l.tick.argtypes=[C.c_void_p,C.c_uint32];l.destroy.argtypes=[C.c_void_p]
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def setUp(self):
  self.s=self.lib.create();self.key=secrets.token_bytes(32);self.client=Client(self.key,'BH1JSS',30,100);self.lib.init(self.s,self.key,self.client.target,b'123456')
 def tearDown(self):self.lib.destroy(self.s)
 def recv(self,p,t=100,peer=None):
  out=C.create_string_buffer(1024);kind=C.c_ubyte();n=self.lib.receive(self.s,peer or self.client.id,p,len(p),t,out,C.byref(kind));return kind.value,out.raw[:n]
 def pair(self):
  _,challenge=self.recv(self.client.hello());_,proof=self.client.ingest(challenge);_,ack=self.recv(proof);self.client.ingest(ack);self.assertTrue(self.client.ready);self.assertTrue(self.lib.ready(self.s))
 def test_round_trip_audio_civ(self):
  self.pair()
  for kind,data in [(1,secrets.token_bytes(160)),(12,bytes.fromhex('fefee0900300103843fd')),(2,b'')]:
   self.assertEqual(self.recv(self.client.wrap(kind,data)),(kind,data));out=C.create_string_buffer(1024);n=self.lib.wrap(self.s,kind,data,len(data),100,out);self.assertEqual(self.client.ingest(out.raw[:n]),(kind,data))
 def test_wrong_key(self):
  _,challenge=self.recv(self.client.hello());self.client.key=secrets.token_bytes(32)
  with self.assertRaises(ValueError):self.client.ingest(challenge)
  self.assertFalse(self.lib.ready(self.s))
 def test_forged_proof_and_expiry(self):
  _,challenge=self.recv(self.client.hello());_,proof=self.client.ingest(challenge)
  self.assertEqual(self.recv(proof[:-1]+bytes([proof[-1]^1]))[1],b'');self.assertFalse(self.lib.ready(self.s))
  self.assertEqual(self.recv(proof,5101)[1],b'');self.assertFalse(self.lib.ready(self.s))
 def test_replay_tamper_identity_direction(self):
  self.pair();p=self.client.wrap(12,b'hello');self.assertEqual(self.recv(p),(12,b'hello'));self.assertEqual(self.recv(p)[1],b'')
  p=self.client.wrap(12,b'next');self.assertEqual(self.recv(p[:-1]+bytes([p[-1]^1]))[1],b'');self.assertEqual(self.recv(p,peer=identity('BH1JSS',101))[1],b'');self.assertEqual(self.recv(p),(12,b'next'))
  with self.assertRaises(ValueError):self.client.ingest(p)
 def test_timeout_close_and_rotation(self):
  self.pair();self.assertTrue(self.lib.tick(self.s,5101));self.assertFalse(self.lib.ready(self.s));self.assertEqual(self.recv(self.client.wrap(12,b'bad'),5102)[1],b'')
  self.client=Client(self.key,'BH1JSS',30,100);self.pair();self.recv(self.client.wrap(0));self.assertFalse(self.lib.ready(self.s))
  self.client=Client(self.key,'BH1JSS',30,100);self.pair();self.lib.init(self.s,secrets.token_bytes(32),self.client.target,b'123456');self.assertEqual(self.recv(self.client.wrap(12,b'bad'))[1],b'')
 def test_truncated_and_legacy(self):
  self.pair();p=self.client.wrap(1,b'a'*160)
  for i in range(len(p)):self.assertEqual(self.recv(p[:i])[1],b'')
  for p in [b'\xfe\xfe\x90\xe0\x03\xfd',b'AT+PTT=1',secrets.token_bytes(160)]:self.assertEqual(self.recv(p)[1],b'')
 def test_nonce_freshness(self):
  _,a=self.recv(self.client.hello());self.lib.tick(self.s,5101);_,b=self.recv(self.client.hello(),5102);self.assertNotEqual(a[12:28],b[12:28])
if __name__=='__main__':unittest.main()
