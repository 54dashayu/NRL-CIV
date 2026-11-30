import unittest
from cloud.security import signed_headers, Verifier
class SecurityTests(unittest.TestCase):
 def test_auth_binding_replay(self):
  v=Verifier('secret');h=signed_headers('secret','POST','/api/lease',b'{}','session:client')
  with self.assertRaises(ValueError):v.verify('POST','/api/tx',b'{}',h)
  self.assertEqual(v.verify('POST','/api/lease',b'{}',h),'session:client')
  with self.assertRaises(ValueError):v.verify('POST','/api/lease',b'{}',h)
