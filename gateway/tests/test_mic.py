import base64
import time
import struct
import unittest
from unittest.mock import Mock
from test_gateway import module, ROOT
import json

class MicrophoneTests(unittest.TestCase):
    def setUp(self):
        self.g=module.Gateway(json.loads((ROOT/'config.example.json').read_text()))
        self.g.cfg['tx_enabled']=True
        self.g.peer=('127.0.0.1',60050);self.g.heartbeat=time.monotonic()
        self.g.sock=Mock();self.g.select_band=Mock()
        self.g.read_current=Mock(return_value=dict(frequency=438100000,mode='FM',power='LOW',duplex='OFF',offset=0))
        self.g.exchange=Mock(return_value=bytes.fromhex('1c0000'))
        self.tx=self.g.tx
    def tearDown(self):
        if self.tx.session:self.tx.session['stop'].set()
        end=time.monotonic()+2
        while self.tx.session and time.monotonic()<end:time.sleep(.01)
        self.assertIsNone(self.tx.session)
    def start(self):
        plan=self.tx.request(dict(action='prepare',band='B'))['expected']
        return self.tx.request(dict(action='start',band='B',expected=plan,ready=True))['token']
    def test_prepare_and_start_do_not_send_audio(self):
        token=self.start();self.g.sock.sendto.assert_not_called()
        self.assertFalse(self.g.command_lock.acquire(False))
        self.tx.request(dict(action='stop',token=token))
    def test_refuse_unconfirmed_and_changed_parameters(self):
        p=self.tx.request(dict(action='prepare',band='B'))['expected']
        for ready,plan in [(False,p),(True,{**p,'power':'HIGH'})]:
            with self.assertRaises(ValueError):self.tx.request(dict(action='start',band='B',expected=plan,ready=ready))
        self.g.sock.sendto.assert_not_called()
    def test_audio_stop_and_rx_readback(self):
        token=self.start()
        self.tx.request(dict(action='audio',token=token,seq=0,pcm=base64.b64encode(struct.pack('<320h',*([12000]*320))).decode()))
        time.sleep(.08)
        self.tx.request(dict(action='stop',token=token));sent=self.g.sock.sendto.call_count
        time.sleep(.5)
        self.assertEqual(self.g.sock.sendto.call_count,sent)
        self.assertEqual(sent,2);self.assertTrue(self.tx.status()['rx_confirmed'])
        for call in self.g.sock.sendto.call_args_list:
            packet=call.args[0];self.assertEqual(packet[20],1);self.assertEqual(len(packet),208)
            self.assertLessEqual(max(struct.unpack('<160h',module.alaw_pcm(packet[48:]))),8192)
    def test_short_network_gap_keeps_session_without_filler_audio(self):
        token=self.start();pcm=base64.b64encode(bytes(640)).decode()
        self.tx.request(dict(action='audio',token=token,seq=0,pcm=pcm))
        time.sleep(1.4)
        self.assertIsNotNone(self.tx.session)
        self.assertFalse(self.tx.session['stop'].is_set())
        self.assertEqual(self.g.sock.sendto.call_count,2)
        self.tx.request(dict(action='audio',token=token,seq=1,pcm=pcm))
        time.sleep(.08)
        self.assertEqual(self.g.sock.sendto.call_count,4)
        self.tx.request(dict(action='stop',token=token))

    def test_invalid_sequence_stops(self):
        token=self.start()
        with self.assertRaises(ValueError):self.tx.request(dict(action='audio',token=token,seq=3,pcm=''))
        self.assertTrue(self.tx.session['stop'].is_set())
    def test_token_and_disabled_gate(self):
        self.g.cfg['tx_enabled']=False
        with self.assertRaises(ValueError):self.start()
        self.g.cfg['tx_enabled']=True;token=self.start()
        with self.assertRaises(ValueError):self.tx.request(dict(action='stop',token='wrong'))
        self.tx.request(dict(action='stop',token=token))
    def test_starvation_and_hard_deadline(self):
        self.tx.STARVE_SECONDS=.04;self.start();time.sleep(.5)
        self.assertEqual(self.tx.status()['reason'],'audio_timeout');self.g.sock.sendto.assert_not_called()
        self.tx.MAX_SECONDS=.04;self.tx.STARVE_SECONDS=5;self.start();time.sleep(.5)
        self.assertEqual(self.tx.status()['reason'],'time_limit')
    def test_toggle_has_no_duration_cap(self):
        self.assertIsNone(self.tx.MAX_SECONDS)
        token=self.start()
        with self.tx.mutex:self.tx.session['started']-=3600
        pcm=base64.b64encode(bytes(640)).decode()
        self.tx.request(dict(action='audio',token=token,seq=0,pcm=pcm))
        time.sleep(.08)
        self.assertEqual(self.tx.session['phase'],'sending')
        self.assertEqual(self.g.sock.sendto.call_count,2)
        self.tx.request(dict(action='stop',token=token))

    def test_realtime_audio_with_send_overhead(self):
        # Model processing/scheduling cost; production must not add it to every 20 ms frame.
        self.g.sock.sendto.side_effect=lambda *_:time.sleep(.006)
        token=self.start();pcm=base64.b64encode(bytes(640)).decode();start=time.monotonic()
        for seq in range(35):
            time.sleep(max(0,start+seq*.04-time.monotonic()))
            self.tx.request(dict(action='audio',token=token,seq=seq,pcm=pcm))
        self.tx.request(dict(action='stop',token=token))
        self.assertGreater(self.g.sock.sendto.call_count,60)

    def test_audio_metrics_distinguish_silence_and_sent_voice(self):
        token=self.start()
        samples=[0]*160+[12000,-12000]*80
        self.tx.request(dict(action='audio',token=token,seq=0,
            pcm=base64.b64encode(struct.pack('<320h',*samples)).decode()))
        time.sleep(.08)
        self.tx.request(dict(action='stop',token=token));time.sleep(.5)
        metrics=self.tx.status()['audio_levels']
        self.assertEqual(metrics['input']['samples'],320)
        self.assertEqual(metrics['input']['peak'],12000)
        self.assertAlmostEqual(metrics['input']['rms'],8485.3,places=1)
        self.assertEqual(metrics['sent']['samples'],320)
        self.assertGreater(metrics['sent']['peak'],7000)
        self.assertLessEqual(metrics['sent']['peak'],8192)
        self.assertEqual(metrics['input']['limited_samples'],160)

    def test_prepare_reads_only_required_parameters(self):
        self.tx.request(dict(action='prepare',band='B'))
        self.g.read_current.assert_called_once_with('B',parameters=('power','duplex'),publish=False)
        self.g.exchange.assert_called_with(bytes.fromhex('1c00'),bytes.fromhex('1c00'))

    def test_prepare_clears_stale_rx_failure(self):
        self.tx.last={'phase':'rx_unconfirmed','rx_confirmed':False}
        self.tx.request(dict(action='prepare',band='B'))
        self.assertTrue(self.tx.status()['rx_confirmed'])
        self.assertEqual(self.tx.status()['phase'],'idle')

    def test_stop_retries_transient_rx_failure(self):
        token=self.start()
        self.g.exchange.side_effect=[TimeoutError('temporary'),bytes.fromhex('1c0001'),bytes.fromhex('1c0000')]
        self.tx.request(dict(action='stop',token=token))
        end=time.monotonic()+2
        while self.tx.session and time.monotonic()<end:time.sleep(.01)
        self.assertTrue(self.tx.status()['rx_confirmed'])
        self.assertIsNone(self.tx.status()['error'])

    def test_power_codec(self):
        for level,value in [('LOW',0),('MID',128),('HIGH',255)]:
            frame=module.operation('power',level)[0]
            self.assertEqual(frame,b'\x14\x0a'+module.bcd(value,2))
            self.assertEqual(module.decode_parameter('power',frame),level)

    def test_batched_upload_preserves_frame_count_and_duration(self):
        token=self.start()
        pcm=base64.b64encode(bytes(2560)).decode()
        self.tx.request(dict(action='audio',token=token,seq=0,pcm=pcm))
        until=time.monotonic()+1
        while self.g.sock.sendto.call_count<8 and time.monotonic()<until:time.sleep(.01)
        self.assertEqual(self.g.sock.sendto.call_count,8)
        self.assertEqual(self.tx.status()['audio_levels']['input']['samples'],1280)
        self.assertEqual(self.tx.status()['audio_levels']['sent']['samples'],1280)
        self.assertTrue(all(len(c.args[0])==208 for c in self.g.sock.sendto.call_args_list))
        self.tx.request(dict(action='stop',token=token))

    def test_mobile_latency_batch_keeps_realtime_packet_pacing(self):
        token=self.start()
        pcm=base64.b64encode(bytes(12800)).decode()
        start=time.monotonic()
        self.tx.request(dict(action='audio',token=token,seq=0,pcm=pcm))
        while self.g.sock.sendto.call_count<40 and time.monotonic()-start<1.5:time.sleep(.01)
        self.assertEqual(self.g.sock.sendto.call_count,40)
        self.assertGreater(time.monotonic()-start,.70)
        self.assertEqual(self.tx.status()['audio_levels']['sent']['samples'],6400)
        self.tx.request(dict(action='stop',token=token))

    def test_mobile_batch_queue_stays_bounded_and_stop_discards_audio(self):
        token=self.start()
        pcm=base64.b64encode(bytes(12800)).decode()
        with self.tx.mutex:
            for seq in range(2):self.tx.request(dict(action='audio',token=token,seq=seq,pcm=pcm))
            with self.assertRaisesRegex(ValueError,'排队过多'):
                self.tx.request(dict(action='audio',token=token,seq=2,pcm=pcm))
            self.assertTrue(self.tx.session['stop'].is_set())
            self.assertEqual(len(self.tx.session['queue']),0)

    def test_simplex_does_not_query_unused_offset(self):
        self.g.read_current.return_value.pop('offset')
        result=self.tx.snapshot('B')
        self.assertEqual(result['offset'],0)
        self.g.exchange.assert_called_once_with(b'\x1c\x00',b'\x1c\x00')

    def test_duplex_still_reads_offset_for_tx_validation(self):
        self.g.read_current.return_value['duplex']='-'
        self.g.exchange.side_effect=[b'\x0c\x00\x00\x06',b'\x1c\x00\x00']
        result=self.tx.snapshot('B')
        self.assertEqual(result['tx_hz'],432100000)
