import json, threading, time, unittest
from unittest.mock import Mock
from cloud.worker import create_app
from cloud.security import signed_headers
class WorkerTests(unittest.TestCase):
 def setUp(self):
  self.g=Mock();self.g.cfg={'callsign':'ALICE','connection_mode':'remote'};self.g.tx.mutex=threading.RLock();self.g.tx.session=None
  self.app=create_app({'secret':'secret'},self.g);self.client=self.app.test_client();self.lease=self.app.extensions['nrl'][1]
 def post(self,path,data=None,owner='session:client'):
  body=json.dumps(data or {}).encode();return self.client.post(path,data=body,headers=signed_headers('secret','POST',path,body,owner))
 def test_unsigned_denied(self):self.assertEqual(self.client.get('/api/status').status_code,403)
 def test_competing_client_and_expiry(self):
  self.assertEqual(self.post('/api/lease').status_code,200)
  self.assertEqual(self.post('/api/lease',owner='session:other').status_code,409)
  self.assertEqual(self.post('/api/control',{'action':'frequency'},owner='session:other').status_code,409)
  self.g.command.assert_not_called()
  stop=threading.Event();self.g.tx.session={'stop':stop,'queue':[1]}
  self.lease.until=time.monotonic()-1;self.lease.expire()
  self.assertTrue(stop.is_set());self.assertEqual(self.g.tx.session['queue'],[])
 def test_revoke_only_own_session(self):
  self.post('/api/lease');self.post('/internal/revoke',owner='other')
  self.assertEqual(self.lease.owner,'session:client')
  self.post('/internal/revoke',owner='session');self.assertIsNone(self.lease.owner)
  self.assertEqual(self.post('/api/lease').status_code,403)
 def test_cannot_change_identity_or_endpoint(self):
  self.post('/api/lease');self.assertEqual(self.post('/api/connection',{'callsign':'BOB','server_host':'127.0.0.1'}).status_code,409)
  self.g.connection_settings.assert_not_called()
 def test_room_forwarding_requires_control_lease(self):
  self.g.set_room_forwarding.return_value={'room_forwarding':3}
  self.assertEqual(self.post('/api/room-forwarding',{'mode':3}).status_code,409)
  self.g.set_room_forwarding.assert_not_called()
  self.post('/api/lease')
  self.assertEqual(self.post('/api/room-forwarding',{'mode':3},owner='session:other').status_code,409)
  r=self.post('/api/room-forwarding',{'mode':3})
  self.assertEqual(r.status_code,200);self.assertEqual(r.json['room_forwarding'],3)
  self.g.set_room_forwarding.assert_called_once_with(3)

 def test_mobile_audio_batch_passes_authenticated_http_limit(self):
  import base64
  self.post('/api/lease');self.g.tx.request.return_value={'ok':True}
  data={'action':'audio','token':'test','seq':0,'pcm':base64.b64encode(bytes(12800)).decode()}
  self.assertEqual(self.post('/api/tx',data).status_code,200)
  self.g.tx.request.assert_called_once_with(data)
  self.assertEqual(self.post('/api/tx',{'padding':'x'*25000}).status_code,413)
