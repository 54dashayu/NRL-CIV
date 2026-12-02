import json, time, unittest
from unittest.mock import Mock
from test_gateway import module, ROOT

class RoomVoiceTests(unittest.TestCase):
 def setUp(self):
  cfg=json.loads((ROOT/'config.example.json').read_text())
  cfg.update(connection_mode='remote', require_pairing=True)
  self.g=module.Gateway(cfg);self.g.sock=Mock()
  self.g.remote_endpoint=('127.0.0.1',60050)
  self.g.remote_heartbeat=time.monotonic()
  self.g.peer=self.g.remote_endpoint;self.g.heartbeat=time.monotonic()
  self.g.pair_client=Mock(ready=True, rxseq=1)
  self.g.pair_client.wrap.return_value=b"encrypted"
  self.g.room_voice=True
  self.g.room_forwarding=3
 def packet(self,ssid=101,call=b'BH1JSS',kind=1,seq=1):
  p=bytearray(self.g.packet(kind,b'\xd5'*160,secure=False))
  p[24:30]=call.ljust(6,b'\0');p[30]=ssid;p[22:24]=seq.to_bytes(2,'big')
  return bytes(p)
 def test_room_voice_does_not_impersonate_device(self):
  heartbeat=self.g.heartbeat
  self.g.ingest(self.packet(),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,1)
  self.assertEqual(self.g.heartbeat,heartbeat)
  self.assertEqual(self.g.remote_civ_seen,0)
 def test_other_callsign_is_a_room_participant(self):
  self.g.ingest(self.packet(call=b'BH4TDV'),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,1)
 def test_foreign_endpoint_control_and_unpaired_are_rejected(self):
  self.g.ingest(self.packet(),('127.0.0.2',60050))
  self.g.ingest(self.packet(kind=12),self.g.remote_endpoint)
  self.g.pair_client=None
  self.g.ingest(self.packet(),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,0)
 def test_raw_box_and_self_echo_not_played_twice(self):
  for ssid in (30,100):self.g.ingest(self.packet(ssid=ssid),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,0)
 def test_talker_collision_and_release(self):
  self.g.ingest(self.packet(),self.g.remote_endpoint)
  self.g.ingest(self.packet(ssid=102),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,1)
  self.g.room_voice_last-=1
  self.g.ingest(self.packet(ssid=102),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,2)
 def test_web_transmits_private_and_standard_audio_only_after_capability(self):
  self.g.pair_client.wrap.return_value=b'encrypted'
  self.g.send_voice(b'\xd5'*160,7,self.g.remote_endpoint)
  packets=[c.args[0] for c in self.g.sock.sendto.call_args_list]
  self.assertEqual([p[20] for p in packets],[12,1])
  self.assertEqual(packets[1][48:],b'\xd5'*160)
  self.g.room_voice=False;self.g.sock.reset_mock()
  self.g.send_voice(b'\xd5'*160,8,self.g.remote_endpoint)
  self.assertEqual(self.g.sock.sendto.call_count,1)

 def test_opus_client_decodes_to_8khz_pcm(self):
  p=bytearray(self.packet(kind=8));p=p[:48]+bytes.fromhex('f8fffe');p[4:6]=len(p).to_bytes(2,'big')
  self.g.ingest(bytes(p),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,1)
  self.assertEqual(len(self.g.audio[-1][2]),320)
 def test_old_firmware_does_not_enable_room_audio(self):
  self.g.room_voice=False
  self.g.ingest(self.packet(),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,0)
 def test_capability_must_be_authenticated(self):
  self.g.room_voice=False
  self.g.pair_client.ingest.return_value=(2,b'room-voice-v1:'+bytes([3])+bytes(4))
  self.g.ingest(self.packet(ssid=30,kind=12),self.g.remote_endpoint)
  self.assertTrue(self.g.room_voice)
  self.g.unpair_device();self.assertFalse(self.g.room_voice)

 def test_counter_can_restart_after_talker_silence(self):
  self.g.ingest(self.packet(),self.g.remote_endpoint)
  self.g.room_voice_last-=1
  self.g.ingest(self.packet(),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,2)

 def test_forwarding_default_off_and_direction_gates(self):
  fresh=module.Gateway(dict(self.g.cfg))
  self.assertEqual(fresh.room_forwarding,0)
  self.g.room_forwarding=2
  self.g.ingest(self.packet(),self.g.remote_endpoint)
  self.assertEqual(self.g.audio_id,0)
  self.g.room_forwarding=1;self.g.send_voice(b'\xd5'*160,1,self.g.remote_endpoint)
  self.assertEqual(self.g.sock.sendto.call_count,1)
 def test_setting_waits_for_matching_device_ack(self):
  self.g.pair_client.wrap.side_effect=lambda kind,payload=b'':payload
  def reply(packet,addr):
   command=packet[48:]
   self.assertEqual(command[:3],b'RV1')
   self.g.pair_client.ingest.return_value=(2,b'room-voice-v1:'+command[3:])
   self.g.ingest(self.packet(ssid=30,kind=12),addr)
  self.g.sock.sendto.side_effect=reply
  for mode in range(4):
   state=self.g.set_room_forwarding(mode,timeout=.02)
   self.assertEqual(state['room_forwarding'],mode)
 def test_setting_timeout_does_not_claim_success(self):
  self.g.room_forwarding=0
  with self.assertRaises(TimeoutError):self.g.set_room_forwarding(3,timeout=.01)
  self.assertEqual(self.g.room_forwarding,0)
 def test_setting_rejects_invalid_or_unpaired(self):
  for bad in (-1,4,True,'3'):
   with self.assertRaises(ValueError):self.g.set_room_forwarding(bad,timeout=.01)
  self.g.room_voice=False
  with self.assertRaises(ValueError):self.g.set_room_forwarding(1,timeout=.01)

 def test_legacy_zero_counter_keeps_all_voice_frames(self):
  # Observed ordinary client: 160-byte G.711 frames at 50 Hz, count always zero.
  for i in range(258):self.g.ingest_room_voice(self.packet(seq=0),100+i*.02)
  self.assertEqual(self.g.audio_id,258)
  self.assertEqual(sum(len(frame[2]) for frame in self.g.audio),258*320)
 def test_nonzero_counter_duplicate_still_filtered(self):
  p=self.packet(seq=17)
  self.g.ingest_room_voice(p,100)
  self.g.ingest_room_voice(p,100.02)
  self.assertEqual(self.g.audio_id,1)

 def test_opus_trial_preserves_twenty_ms_per_packet(self):
  self.g.cfg['room_tx_codec']='opus16k'
  self.g.send_voice(b'\xd5'*160,0,self.g.remote_endpoint)
  packets=[c.args[0] for c in self.g.sock.sendto.call_args_list]
  self.assertEqual([p[20] for p in packets],[12,8])
  decoder=module.RoomOpusDecoder()
  try:self.assertEqual(len(decoder.decode(bytes(packets[1][48:]),b'test')),320)
  finally:decoder.close()
