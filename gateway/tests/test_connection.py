import json, struct, time, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch
from test_gateway import module, ROOT

class ConnectionTests(unittest.TestCase):
 def setUp(self):
  self.g=module.Gateway(json.loads((ROOT/'config.example.json').read_text()))
  self.g.sock=Mock()
 def configure(self):
  return self.g.connection_settings({'connection_mode':'remote','server_host':'127.0.0.1','server_port':60051,'private_room':1,'room_mode':'manual'})
 def test_heartbeat_join_and_target_identity(self):
  self.configure();addr=('127.0.0.1',60051)
  self.g.remote_tick();self.assertEqual(self.g.sock.sendto.call_args.args[0][20],2)
  self.g.ingest(self.g.packet(2),addr)
  self.assertTrue(self.g.connection_settings()['server_online']);self.assertFalse(self.g.status()['online'])
  self.g.remote_tick();join=self.g.sock.sendto.call_args.args[0]
  self.assertEqual(join[48:],b'\1'+struct.pack('>I',1))
  self.g.ingest(join+b'1private',addr);self.assertTrue(self.g.remote_joined)
  self.g.remote_tick();self.assertEqual(self.g.sock.sendto.call_args.args[0][48:],bytes.fromhex('fe fe 90 e0 03 fd'))
  reply=bytearray(self.g.packet(12,bytes.fromhex('fe fe e0 90 03 00 00 81 43 00 fd')));reply[30]=30
  self.g.ingest(bytes(reply),('127.0.0.2',60051));self.assertFalse(self.g.status()['online'])
  self.g.ingest(bytes(reply),addr);self.assertTrue(self.g.status()['online'])
  self.g.heartbeat=0;self.g.remote_civ_seen=0;reply[30]=31;self.g.ingest(bytes(reply),addr);self.assertFalse(self.g.status()['online'])
 def test_accept_public_room_and_reset_local(self):
  self.g.connection_settings({'private_room':998})
  self.configure();self.g.remote_joined=True
  self.g.connection_settings({'connection_mode':'local'})
  self.assertIsNone(self.g.remote_endpoint);self.assertFalse(self.g.remote_joined)
 def test_persist_and_block_during_tx(self):
  with tempfile.TemporaryDirectory() as d:
   self.g.config_path=Path(d)/'config.json';self.configure()
   saved=json.loads(self.g.config_path.read_text());self.assertEqual(saved['device_ssid'],30);self.assertEqual(saved['connection_mode'],'remote')
   self.g.tx.session={'phase':'sending'}
   with self.assertRaises(ValueError):self.g.connection_settings({'connection_mode':'local'})
 def test_failed_join_does_not_probe(self):
  self.configure();addr=self.g.remote_endpoint;self.g.ingest(self.g.packet(2),addr)
  self.g.ingest(self.g.packet(7,b'\1'+struct.pack('>I',1))+b'1,error',addr)
  self.assertFalse(self.g.remote_joined)
  self.g.remote_tick();self.assertNotEqual(self.g.sock.sendto.call_args.args[0][20],12)

 def test_verification_timeout_distinguishes_audio_from_civ(self):
  self.configure();self.g.remote_started=time.monotonic()-25
  self.g.remote_heartbeat=time.monotonic();self.g.remote_joined=True
  packet=bytearray(self.g.packet(1,b'\xd5'*160));packet[30]=30
  self.g.ingest(bytes(packet),self.g.remote_endpoint)
  state=self.g.connection_settings()
  self.assertTrue(state['server_online']);self.assertTrue(state['room_joined'])
  self.assertTrue(state['verification_timeout']);self.assertFalse(state['target_online'])

 def test_remote_tx_keeps_readonly_presence_probes(self):
  self.configure();now=time.monotonic()
  self.g.remote_heartbeat=now;self.g.remote_sent=now;self.g.remote_joined=True
  self.g.tx.session={'phase':'sending'}
  self.g.command_lock.acquire()
  try:
   self.g.remote_tick()
   self.g.sock.sendto.assert_called_once()
   self.assertEqual(self.g.sock.sendto.call_args.args[0][48:],bytes.fromhex('fe fe 90 e0 03 fd'))
   reply=bytearray(self.g.packet(12,bytes.fromhex('fe fe e0 90 03 00 00 81 43 00 fd')));reply[30]=30
   self.g.ingest(bytes(reply),self.g.remote_endpoint)
   self.assertTrue(self.g.target_online())
   self.g.sock.sendto.reset_mock();self.g.remote_probe=0
   self.g.tx.session['phase']='stopping';self.g.remote_tick()
   self.g.sock.sendto.assert_not_called()
  finally:self.g.command_lock.release()

 def test_follow_never_sends_join_and_accepts_target(self):
  self.configure();self.g.connection_settings({'room_mode':'follow'})
  addr=self.g.remote_endpoint
  self.g.ingest(self.g.packet(2),addr);self.g.remote_tick()
  self.assertNotIn(7,[c.args[0][20] for c in self.g.sock.sendto.call_args_list])
  self.assertFalse(self.g.connection_settings()['room_joined'])
  reply=bytearray(self.g.packet(12,bytes.fromhex('fe fe e0 90 03 00 00 81 43 00 fd')));reply[30]=30
  self.g.ingest(bytes(reply),addr);self.assertTrue(self.g.target_online())
  self.g.remote_heartbeat=0;self.g.remote_tick()
  self.g.ingest(self.g.packet(2),addr);self.g.remote_tick()
  self.assertNotIn(7,[c.args[0][20] for c in self.g.sock.sendto.call_args_list])
 def test_manual_arbitrary_room_and_validation(self):
  self.configure();self.g.connection_settings({'private_room':1002,'controller_ssid':123})
  self.g.ingest(self.g.packet(2),self.g.remote_endpoint);self.g.remote_tick()
  self.assertEqual(self.g.sock.sendto.call_args.args[0][48:],b'\1'+struct.pack('>I',1002))
  for bad in (-1,2**32,True,1.5):
   with self.assertRaises(ValueError):self.g.connection_settings({'private_room':bad})
  with self.assertRaises(ValueError):self.g.connection_settings({'room_mode':'bogus'})
