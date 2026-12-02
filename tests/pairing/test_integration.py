import sys,time,json,secrets,urllib.error
from pathlib import Path
from unittest.mock import patch
import test_protocol as protocol
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from gateway.server import Gateway
from cloud.worker import create_app as worker_app
from cloud.portal import create_app as portal_app,db
class Integration(protocol.Protocol):
 def gateway(self):
  g=Gateway({'connection_mode':'remote','require_pairing':True,'callsign':'BH1JSS','device_ssid':30,'controller_ssid':100,'private_room':1,'radio_address':0x90,'device_ip':'192.0.2.1','allow_control':True})
  g.remote_endpoint=('127.0.0.1',60050);g.remote_joined=True;g.remote_heartbeat=time.monotonic()
  class Socket:
   def sendto(_,packet,addr):
    if packet[20]!=12:return
    kind,payload=self.recv(packet[48:],peer=packet[24:31]);reply=payload
    if kind in (1,12,2):
     import ctypes as C
     out=C.create_string_buffer(1024);n=self.lib.wrap(self.s,kind,payload,len(payload),100,out);reply=out.raw[:n]
    if reply:
     header=bytearray(48);header[:4]=b'NRL2';header[4:6]=(48+len(reply)).to_bytes(2,'big');header[20]=12;header[24:31]=self.client.target
     g.ingest(bytes(header)+reply,g.remote_endpoint)
  g.sock=Socket();return g
 def test_gateway_actual_handshake_and_legacy_rejection(self):
  g=self.gateway();self.assertTrue(g.pair_device(self.key.hex(),timeout=.1));self.assertTrue(g.pair_client.ready)
  packet=g.packet(1,b'voice'*32);self.assertNotIn(b'voice',packet);g.sock.sendto(packet,g.remote_endpoint);self.assertEqual(g.audio_bytes,160)
  old=g.rejected;raw=bytearray(48);raw[:4]=b'NRL2';raw[4:6]=(54).to_bytes(2,'big');raw[20]=12;raw[24:31]=self.client.target
  g.ingest(bytes(raw)+b'\xfe\xfe\xe0\x90\x03\xfd',g.remote_endpoint);self.assertEqual(g.rejected,old+1)
  g.unpair_device();self.assertFalse(self.lib.ready(self.s));self.assertIsNone(g.pair_client);self.assertFalse(g.audio)
 def test_public_portal_worker_firmware_pairing(self):
  g=self.gateway();w=worker_app({'secret':'internal-secret','device_pairing':True},g).test_client()
  import tempfile
  with tempfile.TemporaryDirectory() as d:
   origin='https://nrl.test';path=d+'/db'
   app=portal_app({'origin':origin,'database':path,'device_pairing':True,'pairing_routes':{'BH1JSS-30':'station'}});a=app.test_client();b=app.test_client()
   with db(path) as c:c.execute('INSERT INTO users(username,worker,secret) VALUES(?,?,?)',('station','http://127.0.0.1:19999','internal-secret'))
   def req(c,path,method='GET',data=None,csrf=None):return c.open(path,method=method,base_url=origin,json=data,headers={'Origin':origin,'X-CSRF-Token':csrf or '', 'X-NRL-Client':'a'*32})
   class Reply:
    def __init__(self,r):self.r=r;self.status=r.status_code
    def __enter__(self):return self
    def __exit__(self,*_):pass
    def read(self):return self.r.data
   def forward(request,timeout=None):
    url=request.full_url.removeprefix('http://127.0.0.1:19999');r=w.open(url,method=request.method,data=request.data,headers=dict(request.header_items()))
    if r.status_code>=400:
     import io
     raise urllib.error.HTTPError(request.full_url,r.status_code,'',{},io.BytesIO(r.data))
    return Reply(r)
   with patch('cloud.portal.urllib.request.urlopen',side_effect=forward):
    self.assertEqual(req(a,'/').status_code,200)
    for p in ['/api/status','/api/audio','/api/channels']:self.assertEqual(req(a,p).status_code,401)
    bad={'callsign':'BH1JSS','device_ssid':30,'key':secrets.token_hex(32)}
    self.assertEqual(req(a,'/cloud/pair','POST',bad).status_code,403)
    # Wrong-key attempt leaves an unexpired device challenge; expire it explicitly.
    self.lib.tick(self.s,6000)
    good={**bad,'key':self.key.hex()};self.assertEqual(req(a,'/cloud/pair','POST',good).status_code,200)
    session=req(a,'/cloud/session').json;self.assertTrue(session['paired']);csrf=session['csrf']
    self.assertEqual(req(a,'/api/lease','POST',{},csrf).status_code,200)
    self.assertEqual(req(b,'/api/status').status_code,401)
    self.assertEqual(req(b,'/cloud/pair','POST',bad).status_code,403)
    self.assertEqual(req(a,'/cloud/logout','POST',{},csrf).status_code,200)
    self.assertEqual(req(a,'/api/status').status_code,401);self.assertFalse(self.lib.ready(self.s))

 def test_authenticated_capability_then_ordinary_room_voice(self):
  import ctypes as C
  g=self.gateway();self.assertTrue(g.pair_device(self.key.hex(),timeout=.1))
  self.assertFalse(g.room_voice)
  out=C.create_string_buffer(1024);cap=b'room-voice-v1:'+bytes([3])+bytes(4)
  n=self.lib.wrap(self.s,2,cap,len(cap),100,out)
  packet=bytearray(g.packet(12,out.raw[:n],secure=False));packet[24:31]=self.client.target
  g.ingest(bytes(packet),g.remote_endpoint);self.assertTrue(g.room_voice)
  standard=bytearray(g.packet(1,b'\xd5'*160,secure=False));standard[30]=101
  old=g.heartbeat
  g.ingest(bytes(standard),g.remote_endpoint)
  self.assertEqual(g.audio_bytes,160);self.assertEqual(g.heartbeat,old)
  # Ordinary third endpoint has no ability to execute CI-V or AT commands.
  for kind in (11,12):
   standard[20]=kind;g.ingest(bytes(standard),g.remote_endpoint)
  self.assertFalse(g.values);self.assertFalse(g.rx_buffer)
  g.unpair_device();self.assertFalse(g.room_voice)
