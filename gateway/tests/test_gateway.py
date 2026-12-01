import importlib.util
import io
import tempfile
import json
from pathlib import Path
import socket
import struct
import threading
import time
import unittest
import urllib.request
import urllib.error
import wave
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gateway', ROOT/'server.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((ROOT/'config.example.json').read_text())
        self.g = module.Gateway(self.cfg)
        self.addr = (self.cfg['device_ip'], 60050)

    def packet(self, kind, payload=b'', seq=1):
        p = bytearray(self.g.packet(kind, payload))
        p[30] = self.cfg['device_ssid']
        p[22:24] = seq.to_bytes(2, 'big')
        return bytes(p)

    def test_periodic_refresh_updates_only_confirmed_main(self):
        self.g.selected_band='B'
        original={'frequency':145500000,'mode':'FM','read_at':1}
        self.g.band_values={'A':dict(original),'B':{'frequency':430000000,'read_at':2}}
        calls=[]
        def exchange(body,expected):
            calls.append(body)
            if body==b'\x03':return b'\x03'+module.bcd(438125000,5,True)
            if body==b'\x04':return bytes.fromhex('04 05 01')
            raise AssertionError('Refresh must not write or switch MAIN')
        self.g.exchange=exchange
        result=self.g.command('refresh')
        self.assertEqual(result.get('band'),'B')
        self.assertEqual(self.g.band_values['A'],original)
        self.assertEqual(self.g.band_values['B']['frequency'],438125000)
        self.assertGreater(self.g.band_values['B']['read_at'],2)
        self.assertEqual(calls,[b'\x03',b'\x04'])
        self.g.selected_band=None;before=dict(self.g.band_values)
        result=self.g.command('refresh')
        self.assertIsNone(result.get('band'))
        self.assertEqual(self.g.band_values,before)

    def test_b_read_failure_preserves_a_and_b_snapshots(self):
        from unittest.mock import Mock
        before={'A':{'frequency':145500000,'read_at':1},'B':{'frequency':438100000,'read_at':2}}
        self.g.band_values=dict(before)
        self.g.select_band=Mock()
        self.g.read_current=Mock(side_effect=TimeoutError('no response'))
        for action,value in [('read_band','B'),('refresh',None)]:
            with self.assertRaises(TimeoutError):self.g.command(action,value)
            self.assertEqual(self.g.band_values,before)

    def test_ptt_diagnostic_disabled_and_one_shot(self):
        with self.assertRaises(ValueError): self.g.command('ptt_silence_test', {})
        self.g.cfg['ptt_test_enabled']=True
        with self.assertRaises(ValueError): self.g.command('ptt_silence_test', {})
        self.assertFalse(self.g.cfg['ptt_test_enabled'])

    def test_ptt_diagnostic_bounded_and_read_only_civ(self):
        from unittest.mock import Mock, patch
        self.g.cfg['ptt_test_enabled']=True
        self.g.peer=self.addr;self.g.heartbeat=time.monotonic()
        self.g.read_current=Mock(return_value={'frequency':439250000,'duplex':'-','offset':6950000,'mode':'FM'})
        self.g.exchange=Mock(return_value=bytes.fromhex('1c0000'))
        self.g.sock=Mock()
        with patch.object(module.time,'sleep'):
            result=self.g.command('ptt_silence_test',{'expected_rx_hz':439250000,'expected_tx_hz':432300000})
        self.assertEqual(result['packets_sent'],25)
        self.assertTrue(result['rx_confirmed_after'])
        self.assertFalse(self.g.cfg['ptt_test_enabled'])
        for args in self.g.sock.sendto.call_args_list:
            self.assertEqual(args.args[0][20],1)
            self.assertEqual(args.args[0][48:],b'\xd5'*160)
        for args in self.g.exchange.call_args_list:
            self.assertEqual(args.args,(bytes.fromhex('1c00'),bytes.fromhex('1c00')))
        with self.assertRaises(ValueError): self.g.command('ptt_silence_test',{})

    def test_tone_test_and_power_read(self):
        from unittest.mock import Mock, patch
        self.g.exchange=Mock(return_value=bytes.fromhex('140a0084'))
        self.assertEqual(self.g.command('read_power'),{'raw':84,'level':'LOW'})
        self.assertEqual(self.g.exchange.call_args.args,(b'\x14\x0a',b'\x14\x0a'))
        self.g.cfg.update(ptt_test_enabled=True,ptt_test_tone=True,ptt_test_target={'expected_rx_hz':438100000,'expected_tx_hz':438100000})
        self.g.peer=self.addr;self.g.heartbeat=time.monotonic();self.g.sock=Mock()
        self.g.read_current=Mock(return_value={'frequency':438100000,'duplex':'OFF','offset':6950000,'mode':'FM'})
        self.g.exchange=Mock(return_value=bytes.fromhex('1c0000'))
        with patch.object(module.time,'sleep'):
            r=self.g.command('ptt_silence_test',dict(self.g.cfg['ptt_test_target']))
        self.assertEqual(r['packets_sent'],100);self.assertEqual(r['max_send_s'],2)
        payload=self.g.sock.sendto.call_args.args[0][48:]
        samples=struct.unpack('<160h',module.alaw_pcm(payload))
        self.assertTrue(1000<max(samples)<2600)
        self.assertFalse(self.g.cfg['ptt_test_enabled'])

    def test_levels_codec_and_limits(self):
        self.assertEqual(module.operation('volume',128)[0],bytes.fromhex('14010128'))
        self.assertEqual(module.decode_parameter('squelch',bytes.fromhex('14030255')),255)
        for value in (-1,256,1.5):
            with self.assertRaises(ValueError):module.operation('volume',value)

    def test_server_channels_persist_and_validate_without_radio(self):
        settings=self.batch_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            self.cfg['presets_file']=str(Path(tmp)/'channels.json')
            self.g.exchange=lambda *args: self.fail('Saving preset must not contact radio')
            self.g.presets({'slot':1,'name':'中继','settings':settings})
            second=module.Gateway(self.cfg)
            self.assertEqual(second.presets()['channels'][0]['settings'],settings)
            with self.assertRaises(ValueError):self.g.presets({'slot':1,'name':'bad','settings':{**settings,'duplex':'-','offset':-1}})
            self.assertEqual(second.presets()['channels'][0]['name'],'中继')

    def batch_fixture(self):
        settings={'frequency':430000000,'mode':'FM','duplex':'OFF','offset':600000,'tone_mode':'OFF','tx_tone':88.5,'rx_tone':88.5,'dtcs':{'code':'023','polarity':'NN'}}
        self.cfg.update(control_enabled=True,write_actions=['main',*settings])
        return settings

    def test_batch_invalid_last_field_sends_nothing(self):
        settings=self.batch_fixture();settings['tone_mode']='BAD'
        calls=[];self.g.exchange=lambda *args:calls.append(args)
        with self.assertRaises(ValueError):self.g.command('apply_settings',{'band':'B','settings':settings})
        self.assertEqual(calls,[])

    def test_batch_unchanged_skips_writes_and_reads_back(self):
        settings=self.batch_fixture();calls=[]
        self.g.exchange=lambda body,expected:calls.append(body) or b'\xfb'
        self.g.read_current=lambda band:dict(settings)
        result=self.g.command('apply_settings',{'band':'B','settings':settings})
        self.assertTrue(result['ok']);self.assertEqual(result['confirmed'],[])
        self.assertEqual(calls,[b'\x07\xd1'])

    def test_batch_failure_stops_remaining_fields(self):
        settings=self.batch_fixture();settings.update(duplex='-',tone_mode='TSQL');before={**settings,'offset':7600000,'tx_tone':100.0};calls=[]
        self.g.read_current=lambda band:dict(before)
        def exchange(body,expected):
            calls.append(body)
            if body[:1]==b'\x0d':raise TimeoutError('timeout')
            return b'\xfb'
        self.g.exchange=exchange
        result=self.g.command('apply_settings',{'band':'B','settings':settings})
        self.assertFalse(result['ok']);self.assertEqual(result['failed'],'offset')
        self.assertEqual(result['remaining'],['tx_tone']);self.assertEqual(len(calls),2)

    def test_optional_settings_and_am_presets(self):
        self.batch_fixture()
        for mode in ('AM','AM-N','FM'):
            settings={'frequency':120600000 if mode.startswith('AM') else 438100000,'mode':mode,'duplex':'OFF','tone_mode':'OFF'}
            self.assertNotIn('offset',module.validate_settings(settings))
            with tempfile.TemporaryDirectory() as tmp:
                self.cfg['presets_file']=str(Path(tmp)/'channels.json')
                self.g.presets({'slot':3,'name':'航空','settings':settings})
                self.assertEqual(self.g.presets()['channels'][0]['settings'],settings)
            for band in ('A','B'):
                calls=[];state={'frequency':430000000,'mode':'FM','duplex':'OFF','tone_mode':'OFF'}
                self.g.read_current=lambda band:dict(state)
                def exchange(body,expected):
                    calls.append(body)
                    if body[:1]==b'\x05':state['frequency']=settings['frequency']
                    if body[:1]==b'\x06':state['mode']=settings['mode']
                    return b'\xfb'
                self.g.exchange=exchange
                self.assertTrue(self.g.command('apply_settings',{'band':band,'settings':settings})['ok'])
                self.assertTrue(all(body[:1] in (b'\x07',b'\x05',b'\x06') for body in calls))
        with self.assertRaises(ValueError):module.validate_settings({**settings,'duplex':'-'})
        with self.assertRaises(ValueError):module.validate_settings({**settings,'tone_mode':'TONE'})
        with self.assertRaises(ValueError):module.validate_settings({**settings,'tone_mode':'DTCS'})

    def test_parameter_write_requires_matching_readback(self):
        self.cfg.update(control_enabled=True,write_actions=['main','offset'])
        self.g.exchange=lambda body,expected:b'\xfb'
        self.g.read_current=lambda band:{'frequency':430000000,'mode':'FM','offset':7600000}
        with self.assertRaisesRegex(ValueError,'读回未确认'):
            self.g.command('offset',{'band':'B','value':600000})
        self.assertEqual(self.g.command('offset',{'band':'B','value':7600000})['offset'],7600000)

    def test_extended_parameter_decode(self):
        cases={'duplex':('0f12','+'),'offset':('0c006000',600000),'tone_mode':('1a0009','TONE(T)/TSQL(R)'), 'tx_tone':('1b00000885',88.5),'rx_tone':('1b01001230',123.0),'dtcs':('1b02110023',{'code':'023','polarity':'RR'})}
        for name,(frame,value) in cases.items():
            self.assertEqual(module.decode_parameter(name,bytes.fromhex(frame)),value)
            with self.assertRaises(ValueError):module.decode_parameter(name,bytes.fromhex(frame)[:-1])
        self.assertEqual(module.operation('tone_mode','DTCS(T)')[0],bytes.fromhex('1a0006'))

    def test_admission_and_heartbeat(self):
        heartbeat = self.packet(2)
        self.assertIsNone(self.g.ingest(heartbeat, ('127.0.0.2', 60050)))
        self.assertFalse(self.g.status()['online'])
        self.assertEqual(self.g.ingest(heartbeat, self.addr), heartbeat)
        self.assertTrue(self.g.status()['online'])
        bad = bytearray(heartbeat); bad[30] = 33
        self.assertIsNone(self.g.ingest(bytes(bad), self.addr))
        bad = bytearray(heartbeat); bad[5] = 49
        self.assertIsNone(self.g.ingest(bytes(bad), self.addr))

    def test_audio_decode_wav_duplicate_and_expiry(self):
        self.g.ingest(self.packet(2), self.addr)
        p = self.packet(1, bytes([0xd5, 0x55, 0xaa, 0x2a]))
        self.g.ingest(p, self.addr); self.g.ingest(p, self.addr)
        self.assertEqual(self.g.audio_id, 1)
        with wave.open(io.BytesIO(self.g.wav())) as w:
            self.assertEqual(w.getframerate(), 8000)
            self.assertEqual(struct.unpack('<4h', w.readframes(4)), (8,-8,32256,-32256))
        self.g.audio[0] = (1, time.monotonic()-31, b'\0\0')
        self.assertEqual(self.g.audio_frames(0)['frames'], [])
        with wave.open(io.BytesIO(self.g.wav())) as w:
            self.assertEqual(w.getnframes(), 0)

    def test_no_audio_before_heartbeat_and_no_opus_misdecode(self):
        self.g.ingest(self.packet(1, b'\xd5'*160), self.addr)
        self.assertEqual(self.g.audio_id, 0)
        self.g.ingest(self.packet(2), self.addr)
        self.g.ingest(self.packet(8, b'\xd5'*160), self.addr)
        self.assertEqual(self.g.audio_id, 0)
        self.assertEqual(self.g.counts['8'], 1)

    def test_ci_v_encoding_and_forbidden_commands(self):
        self.assertEqual(module.operation('frequency', 145000000)[0], bytes.fromhex('05 00 00 00 45 01'))
        self.assertEqual(module.operation('offset', 600000)[0], bytes.fromhex('0d 00 60 00'))
        self.assertEqual(module.operation('tx_tone', 88.5)[0], bytes.fromhex('1b 00 08 85'))
        self.assertEqual(module.operation('dtcs', {'code':'023','polarity':'RN'})[0], bytes.fromhex('1b 02 10 00 23'))
        for action in ['ptt','raw','power','ts']:
            with self.assertRaises(ValueError): module.operation(action, 1)
        for hz in [float('nan'), float('inf'), 1, 145002500]:
            with self.assertRaises(ValueError): module.operation('frequency', hz)

    def test_disabled_commands_never_send(self):
        class Sock:
            def sendto(self, *_): raise AssertionError('must not send')
        self.g.sock = Sock()
        self.g.ingest(self.packet(2), self.addr)
        with self.assertRaises(ValueError): self.g.command('refresh')
        self.assertEqual(self.g.command_count, 0)

    def test_read_only_blocks_every_write_before_send(self):
        self.cfg.update(read_enabled=True, control_enabled=False)
        class Sock:
            def sendto(self, *_): raise AssertionError('must not send')
        self.g.sock=Sock(); self.g.ingest(self.packet(2),self.addr)
        for action,value in [('frequency',145000000),('main','A'),('mode','FM'),('ptt',1),('raw','03')]:
            with self.assertRaises(ValueError):self.g.command(action,value)
        for body in [b'\x05',b'\x03\x00',b'\x1c\x00\x01']:
            with self.assertRaises(ValueError):self.g.exchange(body,b'\xfb')
        self.assertEqual(self.g.command_count,0)
        self.assertTrue(self.g.status()['read_enabled'])

    def test_offline_status_hides_cached_readback(self):
        self.g.values={'frequency':430000000,'mode':'FM','read_at':time.time()}
        self.assertEqual(self.g.status()['values'],{})
        self.g.ingest(self.packet(2),self.addr)
        self.assertEqual(self.g.status()['values'],{})

    def test_fragmented_reply_ignores_echo_and_wrong_address(self):
        self.g.ingest(self.packet(2), self.addr)
        self.g.pending = b'\x03'
        echo = bytes.fromhex('fe fe 90 e0 03 fd')
        wrong = bytes.fromhex('fe fe e0 92 03 00 00 00 45 01 fd')
        self.g.ingest(self.packet(12, echo+wrong), self.addr)
        self.assertIsNone(self.g.answer)
        self.g.ingest(self.packet(12, bytes.fromhex('fe fe e0')), self.addr)
        self.g.ingest(self.packet(12, bytes.fromhex('90 03 00 00 00 45 01 fd')), self.addr)
        self.assertEqual(self.g.answer, bytes.fromhex('03 00 00 00 45 01'))

    def test_loopback_device_real_udp_and_readback(self):
        self.cfg.update(device_ip='127.0.0.1', read_enabled=True, control_enabled=False)
        self.g.sock = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.g.sock.bind(('127.0.0.1',0)); self.g.sock.settimeout(.1)
        device = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        device.bind(('127.0.0.1',0)); device.settimeout(2)
        receiver = threading.Thread(target=self.g.run_udp); receiver.start()
        device.sendto(self.packet(2),self.g.sock.getsockname())
        self.assertEqual(device.recvfrom(1024)[0],self.packet(2))
        def emulate():
            for answer in ['03 00 00 00 45 01','04 05 01']:
                packet, addr = device.recvfrom(1024)
                self.assertEqual(packet[20],12)
                self.assertEqual(packet[48:], bytes.fromhex("fe fe 90 e0 "+answer[:2]+" fd"))
                body = bytes.fromhex('fe fe e0 90 '+answer+' fd')
                device.sendto(self.packet(12,body),addr)
        emulator = threading.Thread(target=emulate); emulator.start()
        try:
            result=self.g.command('refresh')
            self.assertEqual(result['frequency'],145000000)
            self.assertEqual(result['mode'],'FM')
            self.assertIsNone(result['band'])
            self.assertGreater(result['read_at'],0)
            self.assertEqual(self.g.command_count,2)
        finally:
            emulator.join(3); self.g.stopping.set(); receiver.join(2)
            self.g.sock.close(); device.close()

    def test_dual_read_restores_selected_main_and_labels_snapshots(self):
        self.cfg.update(control_enabled=True,write_actions=['main','frequency','mode'])
        calls=[]
        def exchange(body,expected):
            calls.append(body)
            if body[:1]==b'\x07':return b'\xfb'
            if body==b'\x03':return bytes.fromhex('03 00 00 00 30 04')
            if body==b'\x04':return bytes.fromhex('04 05 01')
            raise AssertionError(body)
        self.g.exchange=exchange
        result=self.g.command('refresh_both','B')
        self.assertEqual(result['final_main'],'B')
        self.assertEqual(set(self.g.band_values),{'A','B'})
        self.assertEqual(calls,[b'\x07\xd0',b'\x03',b'\x04',b'\x07\xd1',b'\x03',b'\x04',b'\x07\xd1'])
        calls.clear()
        with self.assertRaises(ValueError):self.g.command('duplex',{'band':'A','value':'-'})
        self.assertEqual(calls,[])

    def test_failed_dual_read_attempts_restore_and_clears_values(self):
        self.cfg.update(control_enabled=True,write_actions=['main'])
        calls=[]
        def exchange(body,expected):
            calls.append(body)
            if body[:1]==b'\x07':return b'\xfb'
            raise TimeoutError('radio timeout')
        self.g.exchange=exchange
        with self.assertRaises(TimeoutError):self.g.command('refresh_both','B')
        self.assertEqual(calls[-1],b'\x07\xd1')
        self.assertEqual(self.g.band_values,{})

    def test_band_write_validates_before_select_and_reads_back(self):
        self.cfg.update(control_enabled=True,write_actions=['main','frequency','mode'])
        calls=[]
        def exchange(body,expected):
            calls.append(body)
            if body==b'\x03':return bytes.fromhex('03 00 00 00 45 01')
            if body==b'\x04':return bytes.fromhex('04 05 01')
            return b'\xfb'
        self.g.exchange=exchange
        with self.assertRaises(ValueError):self.g.command('frequency',{'band':'A','value':1})
        self.assertEqual(calls,[])
        self.g.command('frequency',{'band':'A','value':145000000})
        self.assertEqual(calls,[b'\x07\xd0',bytes.fromhex('05 00 00 00 45 01'),b'\x03',b'\x04'])

    def test_failed_write_drops_target_snapshot(self):
        self.cfg.update(control_enabled=True,write_actions=['main','frequency'])
        self.g.band_values={'A':{'frequency':145000000},'B':{'frequency':430000000}}
        def exchange(body,expected):
            if body[:1]==b'\x07':return b'\xfb'
            raise TimeoutError('write timeout')
        self.g.exchange=exchange
        with self.assertRaises(TimeoutError):self.g.command('frequency',{'band':'A','value':145005000})
        self.assertNotIn('A',self.g.band_values)
        self.assertIn('B',self.g.band_values)
        self.assertEqual(self.g.values,{})

    def test_http_read_only_refresh_allowed_writes_denied(self):
        self.cfg.update(read_enabled=True,control_enabled=False)
        seen=[]
        def command(action,value=None):
            seen.append(action)
            return {'frequency':430000000,'mode':'FM'}
        self.g.command=command
        http=ThreadingHTTPServer(('127.0.0.1',0),module.handler_for(self.g))
        thread=threading.Thread(target=http.serve_forever);thread.start()
        url='http://127.0.0.1:'+str(http.server_port)+'/api/control'
        try:
            for action in ['frequency','main','mode','ptt','raw']:
                req=urllib.request.Request(url,data=json.dumps({'action':action,'value':1}).encode(),headers={'X-NRL-Panel':'1'})
                with self.assertRaises(urllib.error.HTTPError) as caught:urllib.request.urlopen(req)
                self.assertEqual(caught.exception.code,409);caught.exception.close()
            req=urllib.request.Request(url,data=b'{"action":"refresh"}',headers={'X-NRL-Panel':'1'})
            self.assertEqual(json.load(urllib.request.urlopen(req))['frequency'],430000000)
            self.assertEqual(seen,['refresh'])
        finally:
            http.shutdown();http.server_close();thread.join()

    def test_http_security_and_disabled_controls(self):
        http = ThreadingHTTPServer(('127.0.0.1',0),module.handler_for(self.g))
        thread = threading.Thread(target=http.serve_forever); thread.start()
        url = 'http://127.0.0.1:'+str(http.server_port)
        try:
            self.assertEqual(json.load(urllib.request.urlopen(url+'/api/status'))['commands_sent'],0)
            req=urllib.request.Request(url+'/api/control',data=b'{"action":"refresh"}',headers={'X-NRL-Panel':'1','Content-Type':'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as caught: urllib.request.urlopen(req)
            self.assertEqual(caught.exception.code,409)
            caught.exception.close()
            req.add_header('Origin','https://untrusted.example')
            with self.assertRaises(urllib.error.HTTPError) as caught: urllib.request.urlopen(req)
            self.assertEqual(caught.exception.code,403)
            caught.exception.close()
            req=urllib.request.Request(url+'/api/status',headers={'Host':'untrusted.example'})
            with self.assertRaises(urllib.error.HTTPError) as caught: urllib.request.urlopen(req)
            self.assertEqual(caught.exception.code,403)
            caught.exception.close()
        finally:
            http.shutdown(); http.server_close(); thread.join()


if __name__ == '__main__': unittest.main()
