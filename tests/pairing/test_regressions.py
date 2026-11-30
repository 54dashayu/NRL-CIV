import unittest,sys,socket
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'gateway'))
from server import Gateway
class Regressions(unittest.TestCase):
 def test_packet_rejection_cannot_skip_ptt_maintenance(self):
  source=(ROOT/'firmware/esp32/src/lib/nrl_audio_bridge.cpp').read_text()
  start=source.index('        if (have_packet) {');end=source.index('        const uint32_t now =',start)
  block=source[start:end]
  self.assertNotIn('continue;',block,'Packet rejection must exit packet block, never skip loop maintenance')
  self.assertIn('currentRxPacketTimeoutMs()',source[end:])
 def test_udp_loop_survives_unpair_during_tick(self):
  g=Gateway({'require_pairing':True});calls=[]
  def tick():
   calls.append(1)
   if len(calls)==1:raise ValueError('设备尚未配对')
   g.stopping.set()
  class Socket:
   def recvfrom(self,*a):raise socket.timeout()
  g.sock=Socket();g.remote_tick=tick;g.run_udp();self.assertEqual(len(calls),2)
 def test_sent_audio_levels_ignore_encryption_envelope(self):
  import threading,time
  from collections import deque
  from unittest.mock import patch
  g=Gateway({});g.peer=('127.0.0.1',1);g.heartbeat=time.monotonic();g.packet=lambda kind,data:b'NRL2'+bytes(44)+bytes(197)
  g.exchange=lambda *a:b'\x1c\x00\x00'
  s={'peer':g.peer,'stop':threading.Event(),'queue':deque([b'\xd5'*160]),'sent':0,'started':time.monotonic(),'last_audio':time.monotonic()}
  class Socket:
   def sendto(self,*a):s['stop'].set()
  g.sock=Socket();g.command_lock.acquire()
  with patch('server.time.sleep'):g.tx.run(s)
  self.assertEqual(g.tx.last['audio_levels']['sent']['samples'],160)
  self.assertEqual(g.tx.last['audio_levels']['sent']['peak'],8)
