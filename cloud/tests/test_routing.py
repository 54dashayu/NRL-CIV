import json, tempfile, unittest, threading, time
from pathlib import Path
from unittest.mock import Mock
from cloud.worker import create_app
from cloud.security import signed_headers
from gateway.server import Gateway

class RoutingTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.cfg={'connection_mode':'remote','server_host':'8.8.8.8','server_port':60050,'callsign':'TEST','device_ssid':30,'controller_ssid':100,'private_room':1,'device_ip':'192.0.2.1','radio_address':144}
  self.file=self.root/'one'/'config.json';self.file.parent.mkdir();self.file.write_text(json.dumps({'gateway':self.cfg}))
  self.g=Gateway(self.cfg);self.g.sock=Mock()
  self.app=create_app({'secret':'secret','routing_config':str(self.file)},self.g);self.c=self.app.test_client()
 def tearDown(self):self.tmp.cleanup()
 def post(self,path,data):
  body=json.dumps(data).encode();return self.c.post(path,data=body,headers=signed_headers('secret','POST',path,body,'session:client'))
 def test_edit_persist_and_duplicate(self):
  self.post('/api/lease',{})
  r=self.post('/api/connection',{'room_mode':'follow','controller_ssid':123,'private_room':1002})
  self.assertEqual(r.status_code,200,r.json);self.assertEqual(self.g.cfg['controller_ssid'],123)
  self.assertEqual(json.loads(self.file.with_name('route.json').read_text())['controller_ssid'],123)
  other=self.root/'two';other.mkdir();(other/'config.json').write_text(json.dumps({'gateway':{**self.cfg,'device_ssid':31,'controller_ssid':125}}))
  self.post('/api/lease',{})
  r=self.post('/api/connection',{'controller_ssid':125});self.assertEqual(r.status_code,409)
  self.assertEqual(self.g.cfg['controller_ssid'],123)
 def test_no_identity_override_or_tx_change(self):
  self.post('/api/lease',{})
  self.assertEqual(self.post('/api/connection',{'callsign':'OTHER'}).status_code,409)
  self.g.tx.session={'phase':'sending'}
  self.assertEqual(self.post('/api/connection',{'controller_ssid':123}).status_code,409)
  self.assertEqual(self.g.cfg['controller_ssid'],100)
 def test_noop_keeps_pair_and_invalid_room_rejected(self):
  self.post('/api/lease',{})
  self.g.pair_client=Mock(ready=True)
  self.g.connection_settings=Mock(return_value={'room_mode':'follow'})
  self.assertEqual(self.post('/api/connection',{'controller_ssid':100}).status_code,200)
  self.g.connection_settings.assert_called_once_with()
 def test_route_authorization_and_restart_overlay(self):
  from cloud.routing import Routing
  r=Routing(str(self.file));key='11'*32
  self.assertFalse(r.authorize(key));r.authorize(key,save=True)
  self.assertTrue(r.authorize(key));self.assertFalse(r.authorize('22'*32))
  r.save({**self.cfg,'room_mode':'follow','controller_ssid':123})
  self.assertEqual(Routing(str(self.file)).load()['controller_ssid'],123)
  self.assertNotIn(key,self.file.with_name('route-auth.json').read_text())
 def test_pair_route_requires_prior_key_proof_and_rolls_back(self):
  from cloud.routing import Routing
  from unittest.mock import patch
  self.g.cfg['require_pairing']=True
  app=create_app({'secret':'secret','device_pairing':True,'routing_config':str(self.file)},self.g)
  self.c=app.test_client();key='11'*32
  def pair(data):return self.post('/internal/pair',data)
  attempt={'key':key,'controller_ssid':123,'room_mode':'follow'}
  with patch.object(self.g,'pair_device') as handshake:
   self.assertEqual(pair(attempt).status_code,403);handshake.assert_not_called()
  self.assertEqual(self.g.cfg['controller_ssid'],100)
  Routing(str(self.file)).authorize(key,save=True)
  with patch.object(self.g,'route_ready',return_value=True),patch.object(self.g,'pair_device',side_effect=ValueError('handshake failed')):
   self.assertEqual(pair(attempt).status_code,403)
  self.assertEqual(self.g.cfg['controller_ssid'],100)
  self.assertFalse(self.file.with_name('route.json').exists())
  with patch.object(self.g,'route_ready',return_value=True),patch.object(self.g,'pair_device',return_value=True):
   self.assertEqual(pair(attempt).status_code,200)
  self.assertEqual(Routing(str(self.file)).load()['controller_ssid'],123)

 def test_server_edit_persist_restart_and_private_rejection(self):
  from cloud.routing import Routing
  from unittest.mock import patch
  self.post('/api/lease',{})
  with patch('socket.gethostbyname',return_value='1.1.1.1'):
   r=self.post('/api/connection',{'server_host':'radio.example.org','server_port':60051})
  self.assertEqual(r.status_code,200,r.json)
  self.assertEqual(self.g.remote_endpoint,('1.1.1.1',60051))
  saved=Routing(str(self.file)).load()
  self.assertEqual(saved['server_host'],'radio.example.org')
  self.assertEqual(saved['server_port'],60051)
  self.post('/api/lease',{})
  before=dict(self.g.cfg)
  with patch('socket.gethostbyname',return_value='127.0.0.1'):
   r=self.post('/api/connection',{'server_host':'internal.example.org'})
  self.assertEqual(r.status_code,409,r.json)
  self.assertEqual(self.g.cfg,before)
  self.assertEqual(self.post('/api/connection',{'server_port':70000}).status_code,409)
  self.assertEqual(self.g.cfg,before)
