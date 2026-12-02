import hashlib, json, tempfile, time, unittest
from unittest.mock import patch
from cloud.portal import create_app, db, COOKIE
from werkzeug.security import generate_password_hash
class PortalTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=self.tmp.name+'/db';self.origin='https://nrl.example.com'
  self.app=create_app({'database':self.path,'origin':self.origin});self.client=self.app.test_client()
  with db(self.path) as c:
   c.execute('INSERT INTO users(username,password,worker,secret) VALUES(?,?,?,?)',('alice',generate_password_hash('long-password-123'),'http://127.0.0.1:19990','secret-a'))
   c.execute('INSERT INTO users(username,password,worker,secret) VALUES(?,?,?,?)',('bob',generate_password_hash('long-password-456'),'http://127.0.0.1:19991','secret-b'))
 def tearDown(self):self.tmp.cleanup()
 def req(self,path,method='GET',**kwargs):return self.client.open(path,method=method,base_url=self.origin,**kwargs)
 def login(self):return self.req('/login','POST',json={'username':'alice','password':'long-password-123'},headers={'Origin':self.origin})
 def test_anonymous_and_csrf(self):
  for p in ('/api/status','/api/audio','/api/channels','/api/connection','/cloud/session'):
   self.assertEqual(self.req(p).status_code,401)
  self.assertEqual(self.login().status_code,200)
  self.assertEqual(self.req('/api/lease','POST',json={}).status_code,403)
 def test_cookie_and_account_proxy(self):
  r=self.login();self.assertIn('HttpOnly',r.headers['Set-Cookie']);self.assertIn('Secure',r.headers['Set-Cookie'])
  with patch('cloud.portal.urllib.request.urlopen',side_effect=OSError) as call:
   self.req('/api/status?user=bob')
   self.assertTrue(call.call_args.args[0].full_url.startswith('http://127.0.0.1:19990/'))
 def test_invite_single_use(self):
  with db(self.path) as c:c.execute('INSERT INTO users(username,invite,invite_until) VALUES(?,?,?)',('new',hashlib.sha256(b'invite').hexdigest(),time.time()+60))
  args={'json':{'invite':'invite','password':'long-password-new'},'headers':{'Origin':self.origin}}
  self.assertEqual(self.req('/activate','POST',**args).status_code,200)
  self.assertEqual(self.req('/activate','POST',**args).status_code,400)
 def test_logout_revokes_session(self):
  self.login();csrf=self.req('/cloud/session').json['csrf']
  with patch('cloud.portal.urllib.request.urlopen',side_effect=OSError):self.assertEqual(self.req('/cloud/logout','POST',json={},headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,200)
  self.assertEqual(self.req('/api/status').status_code,401)
 def test_rate_limit(self):
  for _ in range(12):self.req('/login','POST',json={},headers={'Origin':self.origin})
  self.assertEqual(self.req('/login','POST',json={},headers={'Origin':self.origin}).status_code,429)
 def test_pairing_page_serves_forwarding_script_without_login(self):
  app=create_app({'database':self.path,'origin':self.origin,'device_pairing':True})
  r=app.test_client().get('/room-forwarding.js',base_url=self.origin)
  self.assertEqual(r.status_code,200)
  self.assertIn(b'paintRoomForwarding',r.data)
  r.close()
