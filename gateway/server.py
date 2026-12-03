#!/usr/bin/env python3
"""Single-station NRL2 gateway. Standard library only; no automatic radio queries.

HTTP stays on loopback. LAN UDP admission is IP + callsign + SSID, not encryption
or strong authentication. Never expose UDP directly to the Internet.
"""
import argparse
import ctypes
import ctypes.util
import base64
from collections import deque
import io
import json
import math
from pathlib import Path
import signal
import secrets
import bisect
import socket
import struct
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


ROOT = Path(__file__).resolve().parent
TONES = (67.0,69.3,71.9,74.4,77.0,79.7,82.5,85.4,88.5,91.5,94.8,97.4,
         100.0,103.5,107.2,110.9,114.8,118.8,123.0,127.3,131.8,136.5,141.3,
         146.2,151.4,156.7,159.8,162.2,165.5,167.9,171.3,173.8,177.3,179.9,183.5,
         186.2,189.9,192.8,196.6,199.5,203.5,206.5,210.7,218.1,225.7,229.1,
         233.6,241.8,250.3,254.1)
DCS = set('023 025 026 031 032 036 043 047 051 053 054 065 071 072 073 074 114 115 116 122 125 131 132 134 143 145 152 155 156 162 165 172 174 205 212 223 225 226 243 244 245 246 251 252 255 261 263 265 266 271 274 306 311 315 325 331 332 343 346 351 356 364 365 371 411 412 413 423 431 432 445 446 452 454 455 462 464 465 466 503 506 516 523 526 532 546 565 606 612 624 627 631 632 654 662 664 703 712 723 731 732 734 743 754'.split())


def settings_fields(settings):
    if not isinstance(settings,dict):raise ValueError('信道参数格式错误')
    fields=['frequency','mode']
    if settings.get('mode') not in ('AM','AM-N'):
        tone=settings.get('tone_mode','')
        if settings.get('duplex')!='OFF':fields.append('offset')
        if tone in ('TONE','TSQL','TSQL-R','TONE(T)/DTCS(R)','TONE(T)/TSQL(R)'):fields.append('tx_tone')
        if tone in ('TSQL','TSQL-R','DTCS(T)/TSQL(R)','TONE(T)/TSQL(R)'):fields.append('rx_tone')
        if 'DTCS' in tone:fields.append('dtcs')
        fields+=['duplex','tone_mode']
        if 'power' in settings:fields.append('power')
    return fields

def validate_settings(settings):
    fields=settings_fields(settings)
    allowed={'frequency','mode','duplex','offset','tone_mode','tx_tone','rx_tone','dtcs','power'}
    if not set(fields)<=set(settings) or not set(settings)<=allowed:raise ValueError('当前模式所需参数不完整')
    for key in fields:operation(key,settings[key])
    return fields


def number(value, minimum, maximum):
    if isinstance(value, bool):
        raise ValueError('数值格式错误')
    n = float(value)
    if not math.isfinite(n) or not minimum <= n <= maximum:
        raise ValueError('数值超出范围')
    return n


def bcd(n, count, little=False):
    s = str(int(n)).zfill(count * 2)
    if len(s) != count * 2 or not s.isdigit():
        raise ValueError('BCD 数值超限')
    result = bytes(int(s[i:i+2], 16) for i in range(0, len(s), 2))
    return result[::-1] if little else result


def from_bcd(data, little=False):
    if little:
        data = data[::-1]
    if any((v >> 4) > 9 or (v & 15) > 9 for v in data):
        raise ValueError('非法 BCD 应答')
    return int(data.hex())


TONE_MODES = ('OFF','TONE','TSQL','DTCS','TSQL-R','DTCS-R','DTCS(T)','TONE(T)/DTCS(R)','DTCS(T)/TSQL(R)','TONE(T)/TSQL(R)')
PARAM_READS = {'power':b'\x14\x0a','volume':b'\x14\x01','squelch':b'\x14\x03','duplex':b'\x0f','offset':b'\x0c','tone_mode':b'\x1a\x00','tx_tone':b'\x1b\x00','rx_tone':b'\x1b\x01','dtcs':b'\x1b\x02'}

def decode_parameter(name, frame):
    prefix=PARAM_READS[name]
    if not frame.startswith(prefix):raise ValueError('参数应答前缀错误')
    data=frame[len(prefix):]
    if name == 'power' and len(data)==2:
        level=from_bcd(data)
        if 0<=level<=255:return 'LOW' if level<=84 else 'MID' if level<=170 else 'HIGH'
    if name in ('volume','squelch') and len(data)==2:
        level=from_bcd(data)
        if 0<=level<=255:return level
    if name=='duplex' and len(data)==1 and data[0] in (16,17,18):return {16:'OFF',17:'-',18:'+'}[data[0]]
    if name=='offset' and len(data)==3:return from_bcd(data,True)*100
    if name=='tone_mode' and len(data)==1 and data[0]<len(TONE_MODES):return TONE_MODES[data[0]]
    if name in ('tx_tone','rx_tone') and len(data)==3 and data[0]==0:
        tone=from_bcd(data[1:])/10
        if tone in TONES:return tone
    if name=='dtcs' and len(data)==3 and data[0] in (0,1,16,17):
        code=str(from_bcd(data[1:])).zfill(3)
        if code in DCS:return {'code':code,'polarity':('R' if data[0]&16 else 'N')+('R' if data[0]&1 else 'N')}
    raise ValueError('参数应答长度或数值错误：'+name)


def operation(action, value=None):
    """Return write and readback payloads. No arbitrary raw commands or CI-V TX command."""
    if action == 'power':
        if value not in ('LOW','MID','HIGH'):raise ValueError('请选择 LOW/MID/HIGH')
        return b'\x14\x0a'+bcd({'LOW':0,'MID':128,'HIGH':255}[value],2),b'\x14\x0a'
    if action in ('volume','squelch'):
        level=number(value,0,255)
        if level!=int(level):raise ValueError('电平必须是整数')
        prefix=PARAM_READS[action]
        return prefix+bcd(int(level),2),prefix
    if action == 'frequency':
        hz = round(number(value, 118_000_000, 550_000_000))
        if hz % 5000:
            raise ValueError('首版实机频率限定在 5 kHz 网格，其他步进待验证')
        return b'\x05' + bcd(hz, 5, True), b'\x03'
    if action == 'mode':
        modes = {'FM': b'\x05\x01', 'FM-N': b'\x05\x02',
                 'AM': b'\x02\x01', 'AM-N': b'\x02\x02'}
        return b'\x06' + modes[value], b'\x04'
    if action == 'main':
        return b'\x07' + {'A': b'\xd0', 'B': b'\xd1'}[value], None
    if action == 'duplex':
        return b'\x0f' + {'OFF': b'\x10', '-': b'\x11', '+': b'\x12'}[value], b'\x0f'
    if action == 'offset':
        hz = round(number(value, 0, 59_995_000))
        if hz % 5000:
            raise ValueError('频差必须为 5 kHz 的倍数')
        return b'\x0d' + bcd(hz // 100, 3, True), b'\x0c'
    if action == 'tone_mode':
        return b'\x1a\x00' + bytes([TONE_MODES.index(value)]), b'\x1a\x00'
    if action in ('tx_tone', 'rx_tone'):
        tone = float(value)
        if tone not in TONES:
            raise ValueError('不支持的 CTCSS 频率')
        prefix = b'\x1b' + (b'\x00' if action == 'tx_tone' else b'\x01')
        return prefix + bcd(round(tone * 10), 2), prefix
    if action == 'dtcs':
        code = str(value.get('code', '')).zfill(3)
        polarity = value.get('polarity', 'NN')
        if code not in DCS or polarity not in ('NN', 'NR', 'RN', 'RR'):
            raise ValueError('DTCS 代码或极性错误')
        # Icom: bit4 TX reverse, bit0 RX reverse.
        pol = (16 if polarity[0] == 'R' else 0) | (1 if polarity[1] == 'R' else 0)
        return b'\x1b\x02' + bytes([pol]) + bcd(int(code), 2), b'\x1b\x02'
    raise ValueError('未知或未开放的操作')


def alaw_pcm(payload):
    samples = []
    for byte in payload:
        a = byte ^ 0x55
        n = (a & 15) << 4
        seg = (a & 0x70) >> 4
        n += 8 if seg == 0 else 0x108
        if seg > 1:
            n <<= seg - 1
        samples.append(n if a & 0x80 else -n)
    return struct.pack('<' + 'h' * len(samples), *samples)


class MicrophoneTx:
    """Exclusive, bounded PCM uplink. Voice packets key the box's hardware PTT."""
    MAX_SECONDS = None  # Toggle PTT: no duration cap; stream/device watchdogs remain.
    # Tolerate short browser/network stalls; no filler audio is sent while empty.
    # Explicit release still stops immediately; sustained loss closes the session.
    STARVE_SECONDS = 3.0

    def __init__(self, gateway):
        self.g = gateway
        self.mutex = threading.RLock()
        self.session = None
        self.last = {'phase':'idle','rx_confirmed':None}
        pairs=sorted((struct.unpack('<h',alaw_pcm(bytes([c])))[0],c) for c in range(256))
        self.levels=[p[0] for p in pairs]
        self.codes=[p[1] for p in pairs]

    def encode(self, pcm):
        out=bytearray()
        for n in struct.unpack('<'+'h'*(len(pcm)//2),pcm):
            n=max(-8000,min(8000,n))
            i=bisect.bisect_left(self.levels,n)
            i=min(255,i)
            if i and abs(n-self.levels[i-1])<=abs(n-self.levels[i]):i-=1
            out.append(self.codes[i])
        return bytes(out)

    @staticmethod
    def measure(s, key, pcm):
        values=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
        m=s.setdefault('audio_stats',{}).setdefault(key,
            {'samples':0,'peak':0,'square_sum':0,'limited_samples':0})
        m['samples']+=len(values)
        m['peak']=max(m['peak'],max((abs(v) for v in values),default=0))
        m['square_sum']+=sum(v*v for v in values)
        m['limited_samples']+=sum(abs(v)>8000 for v in values) if key=='input' else 0

    @staticmethod
    def audio_levels(s):
        return {key:{'samples':m['samples'],'peak':m['peak'],
                     'rms':round(math.sqrt(m['square_sum']/max(1,m['samples'])),1),
                     'limited_samples':m['limited_samples']}
                for key,m in s.get('audio_stats',{}).items()}

    def status(self):
        with self.mutex:
            if self.session:
                s=self.session
                return {'phase':s['phase'],'band':s['band'],'tx_hz':s['expected']['tx_hz'],
                        'power':s['expected']['power'],'packets':s['sent'],
                        'seconds':round(time.monotonic()-s['started'],1),
                        'audio_levels':self.audio_levels(s)}
            return dict(self.last)

    def snapshot(self, band):
        self.g.select_band(band)
        v=self.g.read_current(band, parameters=('power','duplex'), publish=False)
        if v.get('duplex')=='OFF':v['offset']=0
        elif v.get('duplex') in ('-','+'):
            prefix=PARAM_READS['offset']
            v['offset']=decode_parameter('offset',self.g.exchange(prefix,prefix))
        required=('frequency','duplex','offset','power','mode')
        if any(k not in v for k in required):raise ValueError('频率/模式/功率读取不完整')
        hz=v['frequency']+{'-':-1,'+':1}.get(v['duplex'],0)*v['offset']
        if v['mode'] not in ('FM','FM-N'):raise ValueError('首版上行只支持 FM/FM-N')
        if not (144000000<=hz<=148000000 or 430000000<=hz<=450000000):
            raise ValueError('发射频率超出首版测试范围')
        if self.g.exchange(b'\x1c\x00',b'\x1c\x00')!=b'\x1c\x00\x00':
            raise ValueError('未确认电台处于接收状态')
        return {'band':band,'rx_hz':v['frequency'],'tx_hz':hz,'power':v['power'],'mode':v['mode'],
                'duplex':v['duplex'],'offset':v['offset']}

    def request(self, obj):
        action=obj.get('action')
        if action in ('stop','audio'):
            with self.mutex:
                s=self.session
                if not s or not isinstance(obj.get('token'),str) or not secrets.compare_digest(obj['token'],s['token']):
                    raise ValueError('发射会话已结束或不属于当前页面')
                if action=='stop':
                    s['stop'].set();s['queue'].clear();s['phase']='stopping'
                    return {'ok':True,'phase':'stopping'}
                if s['stop'].is_set():raise ValueError('会话正在停止')
                try:
                    if type(obj.get('seq')) is not int or obj['seq']!=s['seq']:raise ValueError('音频包次序错误')
                    pcm=base64.b64decode(obj.get('pcm',''),validate=True)
                    if not 640<=len(pcm)<=12800 or len(pcm)%640:raise ValueError('需要 1–20 块 320 个 PCM16/8k 单声道采样')
                    if len(s['queue'])+len(pcm)//320>80:raise ValueError('音频排队过多，已停止')
                    payload=self.encode(pcm)
                    self.measure(s,'input',pcm)
                    s['queue'].extend(payload[i:i+160] for i in range(0,len(payload),160))
                    s['seq']+=1
                except (ValueError,TypeError) as e:
                    s['failure']=str(e);s['stop'].set();s['queue'].clear();raise
                return {'ok':True}
        if action not in ('prepare','start'):raise ValueError('未知音频操作')
        if not self.g.cfg.get('tx_enabled',False):raise ValueError('网页上行未启用')
        band=obj.get('band')
        if band not in ('A','B'):raise ValueError('请选择 A/B')
        if not self.g.command_lock.acquire(blocking=False):raise ValueError('电台忙，请稍后重试')
        handed_off=False
        try:
            if self.session:raise ValueError('已有发射会话')
            snapshot=self.snapshot(band)
            if action=='prepare':
                with self.mutex:self.last={**self.last,'phase':'idle','rx_confirmed':True,'error':None}
                return {'ok':True,'expected':snapshot,'rx_confirmed':True,'max_seconds':self.MAX_SECONDS}
            if obj.get('expected')!=snapshot:raise ValueError('频率、模式或功率已变化，请重新准备')
            if obj.get('ready') is not True:raise ValueError('请先确认接收机已准备监听')
            with self.g.lock:
                peer=self.g.peer
                if not peer or time.monotonic()-self.g.heartbeat>=10:raise ValueError('设备离线')
            s={'token':secrets.token_urlsafe(24),'band':band,'expected':snapshot,'peer':peer,
               'queue':deque(),'seq':0,'sent':0,'phase':'waiting_audio','stop':threading.Event(),
               'started':time.monotonic(),'last_audio':time.monotonic()}
            with self.mutex:self.session=s
            thread=threading.Thread(target=self.run,args=(s,),daemon=True)
            thread.start();handed_off=True
            return {'ok':True,'token':s['token'],'max_seconds':self.MAX_SECONDS}
        finally:
            if not handed_off:self.g.command_lock.release()

    def run(self, s):
        reason='released';rx=None;error=None
        next_send=time.monotonic()
        try:
            while not s['stop'].is_set():
                now=time.monotonic()
                if self.g.stopping.is_set():reason='server_stop';break
                if self.MAX_SECONDS is not None and now-s['started']>=self.MAX_SECONDS:reason='time_limit';break
                with self.g.lock:
                    valid=self.g.peer==s['peer'] and now-self.g.heartbeat<10
                if not valid:reason='device_lost';break
                with self.mutex:
                    if s['stop'].is_set():break
                    if s['queue']:
                        audio_payload=s['queue'].popleft()
                        self.g.send_voice(audio_payload,s['sent'],s['peer'])
                        self.measure(s,'sent',alaw_pcm(audio_payload))
                        s['sent']+=1;s['last_audio']=now;s['phase']='sending'
                    elif now-s['last_audio']>=self.STARVE_SECONDS:
                        reason='audio_timeout';break
                # Absolute pacing: encode/socket/scheduler overhead is part of 20 ms,
                # not an additional delay per packet. A long stall resets the clock.
                next_send+=.02
                now_after=time.monotonic()
                if now_after-next_send>=.02:next_send=now_after+.02
                s['stop'].wait(max(0,next_send-now_after))
        except Exception as e:
            reason='send_error';error=str(e)
        finally:
            with self.mutex:s['phase']='stopping';s['stop'].set();s['queue'].clear()
            time.sleep(.4)
            for attempt in range(3):
                try:
                    rx=self.g.exchange(b'\x1c\x00',b'\x1c\x00')==b'\x1c\x00\x00'
                    if rx:
                        error=None;break
                except Exception as e:error=str(e)
                if attempt<2:time.sleep(.2)
            with self.mutex:
                if s.get('failure'):reason='audio_rejected';error=s['failure']
                self.last={'phase':'idle' if rx else 'rx_unconfirmed','rx_confirmed':rx,
                           'reason':reason,'packets':s['sent'],'error':error,
                           'seconds':round(time.monotonic()-s['started'],2),
                           'audio_levels':self.audio_levels(s)}
                self.session=None
            self.g.command_lock.release()


class RoomOpusEncoder:
    """Experimental standard-room Opus: 8 kHz PCM -> 16 kHz, fixed 20 ms."""
    def __init__(self):
        self.ptr=None
        self.lib=ctypes.CDLL(ctypes.util.find_library('opus') or 'libopus.so.0')
        self.lib.opus_encoder_create.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.POINTER(ctypes.c_int)]
        self.lib.opus_encoder_create.restype=ctypes.c_void_p
        self.lib.opus_encoder_destroy.argtypes=[ctypes.c_void_p]
        self.lib.opus_encode.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_int16),ctypes.c_int,ctypes.POINTER(ctypes.c_ubyte),ctypes.c_int32]
        self.lib.opus_encode.restype=ctypes.c_int32
        error=ctypes.c_int()
        self.ptr=self.lib.opus_encoder_create(16000,1,2048,ctypes.byref(error))
        if error.value or not self.ptr:raise ValueError('Opus encoder initialization failed')
        self.previous=0
    def close(self):
        if self.ptr:self.lib.opus_encoder_destroy(self.ptr);self.ptr=None
    def encode(self,pcm):
        if len(pcm)!=320:raise ValueError('Opus uplink expects 20 ms PCM at 8 kHz')
        samples=struct.unpack('<160h',pcm);up=[]
        for sample in samples:
            up.extend(((self.previous+sample)//2,sample));self.previous=sample
        data=(ctypes.c_int16*320)(*up);out=(ctypes.c_ubyte*1275)()
        n=self.lib.opus_encode(self.ptr,data,320,out,1275)
        if n<0:raise ValueError('Opus encoding failed: '+str(n))
        return bytes(out[:n])


class RoomOpusDecoder:
    """One active talker, decoded to the same 8 kHz mono PCM as G.711."""
    def __init__(self):
        self.lib=ctypes.CDLL(ctypes.util.find_library('opus') or 'libopus.so.0')
        self.lib.opus_decoder_create.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.POINTER(ctypes.c_int)]
        self.lib.opus_decoder_create.restype=ctypes.c_void_p
        self.lib.opus_decoder_destroy.argtypes=[ctypes.c_void_p]
        self.lib.opus_decode.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_int,ctypes.POINTER(ctypes.c_int16),ctypes.c_int,ctypes.c_int]
        self.ptr=None;self.source=None
    def close(self):
        if getattr(self,'ptr',None):self.lib.opus_decoder_destroy(self.ptr);self.ptr=None
    def decode(self,payload,source):
        if self.source!=source or not self.ptr:
            self.close();error=ctypes.c_int()
            self.ptr=self.lib.opus_decoder_create(8000,1,ctypes.byref(error))
            if error.value or not self.ptr:raise ValueError('Opus decoder creation failed')
            self.source=source
        pcm=(ctypes.c_int16*960)()
        count=self.lib.opus_decode(self.ptr,payload,len(payload),pcm,960,0)
        if count<=0:raise ValueError('Invalid room Opus packet')
        return struct.pack('<'+'h'*count,*pcm[:count])
    def __del__(self):
        self.close()


class Gateway:
    def __init__(self, config):
        self.cfg = config
        self.cfg.setdefault("room_mode", "follow")
        self.room_forwarding = 0
        self.room_forward_nonce = None
        self.room_forward_event = threading.Event()
        self.room_voice = False
        self.room_voice_source = None
        self.room_voice_last = 0
        self.room_opus = None
        self.room_encoder = None
        self.pair_client = None
        self.pair_event = threading.Event()
        self.pair_error = ""
        self.pair_sent = 0
        self.config_path = None
        self.remote_endpoint = None
        self.remote_heartbeat = self.remote_sent = self.remote_probe = self.remote_join_sent = 0
        self.remote_joined = False
        self.remote_started = time.monotonic()
        self.remote_probe_count = 0
        self.remote_civ_seen = 0
        self.lock = threading.RLock()
        self.command_lock = threading.Lock()
        self.response = threading.Condition(self.lock)
        self.pending = None
        self.answer = None
        self.rx_buffer = bytearray()
        self.peer = None
        self.heartbeat = 0
        self.counts = {}
        self.rejected = 0
        self.last_error = ''
        self.command_count = 0
        self.last_command = ''
        self.values = {}
        self.band_values = {}
        self.selected_band = None
        self.audio = deque(maxlen=1500)
        self.audio_id = 0
        self.audio_last = 0
        self.audio_bytes = 0
        self.sequences = deque(maxlen=128)
        self.started = time.time()
        self.sock = None
        self.tx = MicrophoneTx(self)
        self.stopping = threading.Event()

    def pair_device(self, key, timeout=9):
        from device_pairing import Client
        if not self.cfg.get('require_pairing'):raise ValueError('此台站未启用设备密钥')
        if not self.route_ready() or not self.remote_endpoint:raise ValueError('主站未在线或手动入房尚未确认')
        with self.lock:
            if self.pair_client:raise ValueError('设备已配对或正在配对，请先断开旧连接')
            client=Client(key,self.cfg['callsign'],self.cfg['device_ssid'],self.cfg['controller_ssid'])
            self.pair_client=client;self.pair_error='';self.pair_event.clear()
        try:
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                self.sock.sendto(self.packet(12,client.hello(),secure=False),self.remote_endpoint)
                if self.pair_event.wait(.5):break
            if not client.ready:raise ValueError(self.pair_error or '设备握手超时，请检查密钥、房间和盒子固件版本')
            return True
        except Exception:
            self.unpair_device();raise

    def unpair_device(self):
        with self.lock:
            client=self.pair_client
            if client and client.ready and self.sock and self.remote_endpoint:
                try:self.sock.sendto(self.packet(12,client.wrap(0),secure=False),self.remote_endpoint)
                except (OSError,ValueError):pass
            self.pair_client=None
            self.room_voice=False;self.room_forwarding=0;self.room_forward_nonce=None;self.room_voice_source=None;self.room_voice_last=0;self.sequences.clear()
            if self.room_opus:self.room_opus.close();self.room_opus=None
            if self.room_encoder:self.room_encoder.close();self.room_encoder=None
            self.values={};self.band_values={};self.selected_band=None;self.audio.clear();self.rx_buffer.clear();self.remote_civ_seen=0
        with self.tx.mutex:
            if self.tx.session:self.tx.session['stop'].set();self.tx.session['queue'].clear()

    def connection_settings(self, obj=None):
        fields=('connection_mode','server_host','server_port','room_mode','private_room','callsign','device_ssid','controller_ssid','device_ip')
        if obj is not None:
            if not self.command_lock.acquire(blocking=False):raise ValueError('电台忙，请稍后再切换服务器')
            try:
                if self.tx.session:raise ValueError('请先停止发射再切换服务器')
                cfg=dict(self.cfg)
                cfg.update({k:obj[k] for k in fields if k in obj})
                if cfg.get('connection_mode','local') not in ('local','remote'):raise ValueError('连接模式无效')
                for key,lo,hi in [('server_port',1,65535),('private_room',0,4294967295),('device_ssid',1,99),('controller_ssid',100,199)]:
                    v=cfg.get(key,{'server_port':60050,'private_room':1}.get(key))
                    if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi:raise ValueError(key+' 超出范围')
                    cfg[key]=v
                call=str(cfg['callsign']).strip().upper()
                if not 1<=len(call)<=6 or not call.isascii() or not call.isalnum():raise ValueError('呼号须为 1–6 位英文字母或数字')
                cfg['callsign']=call
                if cfg.get('room_mode','follow') not in ('follow','manual'):raise ValueError('房间模式无效')
                host=str(cfg.get('server_host','www.nrlptt.com')).strip()
                if not host or len(host)>253 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-' for c in host):raise ValueError('服务器填写域名或 IPv4，不含 http:// 或路径')
                cfg['server_host']=host
                socket.inet_aton(cfg['device_ip'])
                endpoint=(socket.gethostbyname(host),cfg['server_port']) if cfg.get('connection_mode')=='remote' else None
                if endpoint and getattr(self,'public_remote_only',False):
                    import ipaddress
                    if not ipaddress.ip_address(endpoint[0]).is_global:raise ValueError('线上服务器必须使用公网域名或 IPv4 地址')
                if self.config_path:
                    path=Path(self.config_path);temp=path.with_suffix('.tmp')
                    temp.write_text(json.dumps(cfg,ensure_ascii=False,indent=2));temp.chmod(0o600);temp.replace(path)
                if any(cfg.get(k)!=self.cfg.get(k) for k in fields):self.unpair_device()
                with self.lock:
                    self.cfg=cfg;self.remote_endpoint=endpoint;self.remote_heartbeat=0;self.remote_joined=False
                    self.remote_sent=0;self.remote_probe=0;self.remote_join_sent=0
                    self.remote_started=time.monotonic();self.remote_probe_count=0;self.remote_civ_seen=0
                    self.peer=None;self.heartbeat=0;self.values={};self.band_values={};self.selected_band=None
                    self.rx_buffer.clear();self.audio.clear();self.sequences.clear();self.audio_last=0
                    self.last_error=''
            finally:self.command_lock.release()
        return {**{k:self.cfg.get(k,{'connection_mode':'local','server_host':'www.nrlptt.com','server_port':60050,'private_room':1}.get(k)) for k in fields},
                'server_online':bool(self.remote_heartbeat and time.monotonic()-self.remote_heartbeat<10),
                'room_joined':self.remote_joined,'route_ready':self.route_ready(),'device_paired':bool(self.pair_client and self.pair_client.ready),'target_online':self.target_online(),
                'verification_seconds':round(time.monotonic()-self.remote_started),
                'probe_count':self.remote_probe_count,'room_voice':self.room_voice,'room_forwarding':self.room_forwarding,
                'verification_timeout':self.cfg.get('connection_mode')=='remote' and not self.target_online() and time.monotonic()-self.remote_started>=20}

    def route_ready(self):
        return bool(self.remote_endpoint and self.remote_heartbeat and time.monotonic()-self.remote_heartbeat<10 and (self.cfg.get('room_mode','follow')=='follow' or self.remote_joined))

    def target_online(self):
        now=time.monotonic()
        if self.cfg.get('connection_mode')=='remote':
            return bool(self.route_ready() and self.remote_civ_seen and now-self.remote_civ_seen<15)
        return bool(self.peer and now-self.heartbeat<10)

    def remote_tick(self):
        if self.cfg.get('connection_mode')!='remote':return
        now=time.monotonic()
        if not self.remote_endpoint:
            self.remote_endpoint=(socket.gethostbyname(self.cfg['server_host']),self.cfg.get('server_port',60050))
        if now-self.remote_sent>=2:
            self.sock.sendto(self.packet(2,secure=False),self.remote_endpoint);self.remote_sent=now
        if now-self.remote_heartbeat>10:
            self.remote_joined=False
            return
        if self.cfg.get('room_mode','follow')=='manual' and not self.remote_joined and now-self.remote_join_sent>=3:
            self.sock.sendto(self.packet(7,b'\x01'+struct.pack('>I',self.cfg.get('private_room',1))),self.remote_endpoint)
            self.remote_join_sent=now
        if self.cfg.get('require_pairing'):
            client=self.pair_client
            if not client or not client.ready:return
            if now-client.last>5:
                self.unpair_device();return
            if now-self.pair_sent>=1:
                self.sock.sendto(self.packet(2,b'',secure=True),self.remote_endpoint);self.pair_sent=now
        # During TX the box may stop its receive-audio stream and the main server
        # does not relay box heartbeats. Probe without blocking the audio sender.
        # The TX session owns command_lock; avoid its RX readback while stopping.
        with self.tx.mutex:
            session=self.tx.session
            if self.route_ready() and session and session['phase']=='sending' and not self.pending and now-self.remote_probe>=2:
                frame=bytes([0xfe,0xfe,self.cfg['radio_address'],0xe0,0x03,0xfd])
                self.sock.sendto(self.packet(12,frame),self.remote_endpoint)
                self.remote_probe=now;self.remote_probe_count+=1
        # Read-only presence probe. Commands are room-scoped in NRL, not unicast by SSID.
        if self.route_ready() and not self.pending and not self.tx.session and now-self.remote_probe>=5 and self.command_lock.acquire(blocking=False):
            try:
                frame=bytes([0xfe,0xfe,self.cfg['radio_address'],0xe0,0x03,0xfd])
                self.sock.sendto(self.packet(12,frame),self.remote_endpoint);self.remote_probe=now;self.remote_probe_count+=1
            finally:self.command_lock.release()

    def packet(self, kind, payload=b'', secure=True):
        if secure and self.cfg.get('require_pairing') and kind in (1,2,12):
            with self.lock:
                client=self.pair_client
                if not client:raise ValueError('设备尚未配对')
                payload=client.wrap(kind,payload);kind=12
        header = bytearray(48)
        header[:4] = b'NRL2'
        header[4:6] = struct.pack('>H', 48 + len(payload))
        header[20] = kind
        header[24:30] = self.cfg['callsign'].encode().ljust(6, b'\0')
        header[30] = self.cfg['controller_ssid']
        header[31] = 100
        return bytes(header) + payload

    def set_room_forwarding(self,mode,timeout=2.5):
        if type(mode) is not int or not 0<=mode<=3:raise ValueError('房间转发模式无效')
        if not self.room_voice or not self.pair_client or not self.pair_client.ready:
            raise ValueError('请先配对支持房间转发的新版盒子固件')
        if not self.command_lock.acquire(blocking=False):raise ValueError('请先结束当前操作或网页发射')
        try:
            if self.tx.session:raise ValueError('请先停止网页发射')
            nonce=secrets.token_bytes(4)
            self.room_forward_nonce=nonce;self.room_forward_event.clear()
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                self.sock.sendto(self.packet(2,b'RV1'+bytes([mode])+nonce),self.remote_endpoint)
                if self.room_forward_event.wait(min(.4,max(0,deadline-time.monotonic()))):
                    if self.room_forwarding!=mode:raise ValueError('盒子未接受所选转发模式')
                    return self.connection_settings()
            raise TimeoutError('未收到盒子确认，请查看实际转发状态后重试')
        finally:
            self.room_forward_nonce=None;self.command_lock.release()

    def send_voice(self,payload,seq,peer):
        if self.room_voice and time.monotonic()-self.room_voice_last<.5:
            raise ValueError('房间有人正在送话，请等待结束')
        packet=bytearray(self.packet(1,payload))
        packet[22:24]=(seq%65536).to_bytes(2,'big')
        self.sock.sendto(packet,peer)
        # Legacy firmware receives only the private stream. New firmware ignores
        # this raw copy from its paired peer, while ordinary room clients hear it.
        if self.room_voice and self.room_forwarding&2 and self.cfg.get('connection_mode')=='remote':
            kind=1;room_payload=payload
            if self.cfg.get('room_tx_codec')=='opus16k':
                if seq==0 and self.room_encoder:self.room_encoder.close();self.room_encoder=None
                if not self.room_encoder:self.room_encoder=RoomOpusEncoder()
                kind=8;room_payload=self.room_encoder.encode(alaw_pcm(payload))
            packet=bytearray(self.packet(kind,room_payload,secure=False))
            packet[22:24]=(seq%65536).to_bytes(2,'big')
            self.sock.sendto(packet,peer)

    def ingest_room_voice(self,data,now):
        if not self.room_forwarding&1:return
        source=bytes(data[24:31]);kind=data[20];payload=data[48:]
        with self.lock:
            if self.tx.session:return
            if self.room_voice_source!=source and now-self.room_voice_last<.5:return
            if now-self.room_voice_last>=.5:
                self.sequences=deque((item for item in self.sequences if item[0]!=source),maxlen=128)
            seq=(source,kind,bytes(data[22:24]))
            # Ordinary NRL clients may leave Count at zero for every voice frame.
            # Zero is therefore not a usable duplicate identifier on this raw path.
            if seq[2]!=b'\x00\x00' and seq in self.sequences:return
            if not payload or len(payload)>1275:return
            try:
                if kind==8:
                    if not self.room_opus:self.room_opus=RoomOpusDecoder()
                    if now-self.room_voice_last>=.5:self.room_opus.close()
                    pcm=self.room_opus.decode(payload,source)
                elif len(payload)<=500:pcm=alaw_pcm(payload)
                else:return
            except (OSError,ValueError) as e:
                self.last_error='房间音频解码失败：'+str(e);return
            self.sequences.append(seq)
            self.counts[str(kind)]=self.counts.get(str(kind),0)+1
            self.room_voice_source=source;self.room_voice_last=now
            self.audio_id+=1;self.audio_last=now;self.audio_bytes+=len(payload)
            self.audio.append((self.audio_id,now,pcm))
            while self.audio and now-self.audio[0][1]>30:self.audio.popleft()

    def ingest(self, data, addr):
        now = time.monotonic()
        if len(data) < 48 or data[:4] != b'NRL2':
            self.rejected += 1
            return None
        length = int.from_bytes(data[4:6], 'big')
        kind = data[20]
        remote=self.cfg.get('connection_mode')=='remote'
        sender=data[24:30].rstrip(b'\0\r')
        join_reply=remote and kind==7 and data[30]==self.cfg['controller_ssid'] and 53<=length<=len(data)
        if length not in (48,len(data)) and not join_reply:
            self.rejected+=1;return None
        same_call=sender==self.cfg['callsign'].encode()
        if remote:
            if addr!=self.remote_endpoint:self.rejected+=1;return None
            if same_call and data[30]==self.cfg['controller_ssid']:
                if kind==2:self.remote_heartbeat=now
                if self.cfg.get('room_mode','follow')=='manual' and kind==7 and len(data)>53 and data[48]==1 and int.from_bytes(data[49:53],'big')==self.cfg.get('private_room',1):
                    self.remote_joined=b'error' not in data[53:].lower()
                    if not self.remote_joined:self.last_error='房间申请被主站拒绝，请检查编号和权限'
                return None
            is_box=same_call and data[30]==self.cfg['device_ssid']
            if self.route_ready() and self.room_voice and self.pair_client and self.pair_client.ready and kind in (1,8,9):
                if not is_box:self.ingest_room_voice(data,now)
                return None
            if not self.route_ready() or not is_box:
                self.rejected+=1;return None
            if kind not in (1,2,8,12):return None
            if self.cfg.get('require_pairing'):
                client=self.pair_client
                if kind!=12 or not client:self.rejected+=1;return None
                try:
                    kind,payload=client.ingest(data[48:])
                    if kind==0:
                        if payload:self.sock.sendto(self.packet(12,payload,secure=False),addr)
                        if client.ready:self.pair_event.set()
                        return None
                    if kind==2:
                        prefix=b'room-voice-v1:'
                        self.room_voice=len(payload)==len(prefix)+5 and payload.startswith(prefix) and payload[len(prefix)]<=3
                        if self.room_voice:
                            self.room_forwarding=payload[len(prefix)]
                            if not self.room_forwarding&1:self.room_voice_last=0;self.room_voice_source=None
                            if self.room_forward_nonce and payload[-4:]==self.room_forward_nonce:self.room_forward_event.set()
                        else:self.room_forwarding=0
                    header=bytearray(data[:48]);header[20]=kind;header[22:24]=(client.rxseq%65536).to_bytes(2,'big');header[4:6]=struct.pack('>H',48+len(payload));data=bytes(header)+payload
                except ValueError as e:
                    self.rejected+=1
                    if not client.ready:self.pair_error=str(e);self.pair_event.set()
                    return None
            self.peer=addr;self.heartbeat=now
            if kind==12 and bytes([0xfe,0xfe,0xe0,self.cfg['radio_address']]) in data[48:] and data.endswith(b'\xfd'):
                self.remote_civ_seen=now
        elif not same_call or addr[0]!=self.cfg['device_ip'] or data[30]!=self.cfg['device_ssid']:
            self.rejected+=1;return None
        with self.lock:
            self.counts[str(kind)] = self.counts.get(str(kind), 0) + 1
            if kind == 2:
                if self.peer != addr or now - self.heartbeat >= 10:
                    self.values = {}
                    self.band_values = {}
                    self.selected_band = None
                    self.rx_buffer.clear()
                self.peer, self.heartbeat = addr, now
                return None if remote else data
            if not self.peer or addr != self.peer or now - self.heartbeat > 10:
                return None
            payload = data[48:]
            if kind == 1 and 0 < len(payload) <= 500:
                if self.room_voice and now-self.room_voice_last<.5:return None
                seq = (bytes(data[24:31]),kind,bytes(data[22:24]))
                if seq in self.sequences:
                    return None
                self.sequences.append(seq)
                pcm = alaw_pcm(payload)
                self.audio_id += 1
                self.audio_last = now
                self.audio.append((self.audio_id, now, pcm))
                self.audio_bytes += len(payload)
                while self.audio and now - self.audio[0][1] > 30:
                    self.audio.popleft()
            elif kind == 12:
                self.rx_buffer.extend(payload)
                self.parse_frames()
        return None

    def parse_frames(self):
        prefix = bytes([0xfe, 0xfe, 0xe0, self.cfg['radio_address']])
        while self.rx_buffer:
            start = self.rx_buffer.find(prefix)
            if start < 0:
                self.rx_buffer[:] = self.rx_buffer[-3:]
                return
            if start:
                del self.rx_buffer[:start]
            end = self.rx_buffer.find(0xfd, 4)
            if end < 0:
                if len(self.rx_buffer) > 128:
                    self.rx_buffer.clear()
                return
            body = bytes(self.rx_buffer[4:end])
            del self.rx_buffer[:end+1]
            if self.pending:
                expected = self.pending
                if body == b'\xfa' or (expected == b'\xfb' and body == expected) or (expected != b'\xfb' and body.startswith(expected) and len(body) > len(expected)):
                    self.answer = body
                    self.pending = None
                    self.response.notify_all()

    def exchange(self, body, expected):
        with self.response:
            if not self.cfg['control_enabled'] and not (self.cfg.get('read_enabled', False) and body in (b'\x03', b'\x04')):
                raise ValueError('当前仅允许已开放的频率、模式读取；写控制未开放')
            if not self.peer or time.monotonic() - self.heartbeat > 10:
                raise ValueError('设备心跳离线')
            self.answer = None
            self.pending = expected
            self.rx_buffer.clear()
            frame = bytes([0xfe, 0xfe, self.cfg['radio_address'], 0xe0]) + body + b'\xfd'
            try:
                self.sock.sendto(self.packet(12, frame), self.peer)
                self.command_count += 1
                if not self.response.wait_for(lambda: self.answer is not None, timeout=3):
                    raise TimeoutError('电台未应答；未自动重发，请检查 CI-V 通道')
                if self.answer == b'\xfa':
                    raise ValueError('电台返回 NG，指令未被接受')
                return self.answer
            finally:
                self.pending = None

    def write_allowed(self, action):
        return bool(self.cfg['control_enabled'] and action in self.cfg.get('write_actions', []))

    def read_current(self, band=None, parameters=None, publish=True):
        freq = self.exchange(b'\x03', b'\x03')
        mode = self.exchange(b'\x04', b'\x04')
        if len(freq) != 6 or len(mode) != 3:
            raise ValueError('电台应答长度错误')
        hz = from_bcd(freq[1:], True)
        mode_name = {(2,1):'AM',(2,2):'AM-N',(5,1):'FM',(5,2):'FM-N'}.get(tuple(mode[1:]), '未知')
        result = {'frequency':hz,'mode':mode_name}
        if self.cfg.get('extended_parameters',False):
            result['parameter_errors']={}
            for name,prefix in PARAM_READS.items():
                if mode_name in ('AM','AM-N') and name in ('duplex','offset','tone_mode','tx_tone','rx_tone','dtcs','power'):continue
                if parameters is not None and name not in parameters:continue
                try: result[name]=decode_parameter(name,self.exchange(prefix,prefix))
                except (ValueError,TimeoutError) as e: result['parameter_errors'][name]=str(e)
        if publish:
            with self.lock:
                self.values = {**result,'read_at':time.time(),'scope':'当前主波段'}
                if band:
                    self.band_values[band] = dict(self.values)
        return result

    def select_band(self, band):
        if band not in ('A','B') or not self.write_allowed('main'):
            raise ValueError('A/B 切换未开放或目标无效')
        self.exchange(operation('main',band)[0], b'\xfb')
        with self.lock:
            self.selected_band = band
            self.values = {}

    def ptt_silence_test(self, value):
        """One-shot, bounded network-audio diagnostic. Caller holds command_lock."""
        if not self.cfg.get('ptt_test_enabled', False):
            raise ValueError('PTT 单次测试未启用')
        self.cfg['ptt_test_enabled'] = False
        if value != self.cfg.get('ptt_test_target', {'expected_rx_hz':439250000,'expected_tx_hz':432300000}):
            raise ValueError('测试频率确认不匹配')
        current = self.read_current()
        tx_hz = current['frequency'] + {'-':-1,'+':1}.get(current.get('duplex'),0)*current.get('offset',0)
        if current['frequency'] != value['expected_rx_hz'] or tx_hz != value['expected_tx_hz'] or current['mode'] != 'FM':
            raise ValueError('电台参数已变化，取消发射测试')
        before = self.exchange(b'\x1c\x00', b'\x1c\x00')
        if before != b'\x1c\x00\x00':
            raise ValueError('未确认电台处于 RX，取消测试')
        with self.lock:
            peer = self.peer
            if not peer or time.monotonic()-self.heartbeat >= 10:
                raise ValueError('设备离线')
        tone = self.cfg.get('ptt_test_tone', False) is True
        duration = 2.0 if tone else .5
        payload = b'\xd5'*160
        if tone:
            # Fixed, low-amplitude 1 kHz diagnostic; no microphone or file input.
            levels = struct.unpack('<256h', alaw_pcm(bytes(range(256))))
            payload = bytes(min(range(256), key=lambda c:abs(levels[c]-int(2400*math.sin(2*math.pi*1000*i/8000)))) for i in range(160))
        sent = 0
        start = time.monotonic()
        # 25 x 20 ms G.711 A-law near-silence. Never catch up delayed frames.
        try:
            for index in range(round(duration/.02)):
                if self.stopping.is_set() or time.monotonic()-start >= duration:
                    break
                with self.lock:
                    if self.peer != peer: raise ValueError('设备地址变化，停止发送')
                packet = bytearray(self.packet(1, payload))
                packet[22:24] = index.to_bytes(2,'big')
                self.sock.sendto(packet,peer)
                sent += 1
                time.sleep(.02)
        finally:
            # No further voice packets: firmware releases GPIO PTT on RX timeout.
            # An independent CI-V key-up cannot override an asserted MIC PTT pin.
            time.sleep(.4)
        after = self.exchange(b'\x1c\x00', b'\x1c\x00')
        return {'kind':'ptt_silence_test','packets_sent':sent,'tx_hz':tx_hz,
                'rx_confirmed_after':after == b'\x1c\x00\x00',
                'after_hex':after.hex(),'elapsed_s':round(time.monotonic()-start,3),
                'tone_hz':1000 if tone else None,'max_send_s':duration,
                'note':'需现场确认 TX 和另一台接收机确认声音；非麦克风上行测试'}

    def command(self, action, value=None):
        if not self.command_lock.acquire(blocking=False):
            raise ValueError('另一个命令正在等待电台应答')
        try:
            if action == 'ptt_silence_test':
                result = self.ptt_silence_test(value)
            elif action == 'read_power':
                frame=self.exchange(b'\x14\x0a',b'\x14\x0a')
                if len(frame)!=4:raise ValueError('功率应答格式错误')
                level=from_bcd(frame[2:])
                if not 0<=level<=255:raise ValueError('功率应答超限')
                result={'raw':level,'level':'LOW' if level<=84 else 'MID' if level<=170 else 'HIGH'}
            elif action == 'refresh':
                # command_lock prevents another web command changing MAIN mid-query.
                # This is the last confirmed web selection, not a hardware MAIN query.
                band=self.selected_band if self.selected_band in ('A','B') else None
                result = self.read_current(band)
                result={**result,'band':band,'band_source':'last_confirmed_main' if band else None,
                        'read_at':self.values.get('read_at')}
            elif action in ('read_band','main'):
                self.select_band(value)
                result = self.read_current(value)
            elif action == 'apply_settings':
                if not isinstance(value,dict) or value.get('band') not in ('A','B'):
                    raise ValueError('必须明确指定 A/B 目标波段')
                band, settings=value['band'],value.get('settings')
                names=validate_settings(settings)
                # Validate every value and permission before any radio command.
                writes={}
                for name in names:
                    if not self.write_allowed(name):raise ValueError('该写操作尚未开放：'+name)
                    writes[name]=operation(name,settings[name])[0]
                self.select_band(band)
                before=self.read_current(band)
                if any(name not in before for name in ('frequency','mode')):raise ValueError('当前频率或模式读取不完整，未写入')
                changed=[name for name in names if before.get(name)!=settings[name] or (before.get('mode')!=settings['mode'] and name not in ('frequency','mode'))]
                confirmed=[]
                for name in changed:
                    try:
                        with self.lock:
                            self.band_values.pop(band,None)
                            self.values={}
                        self.exchange(writes[name],b'\xfb')
                        current=self.read_current(band)
                        if current.get(name)!=settings[name]:raise ValueError('读回不一致')
                        confirmed.append(name)
                    except (ValueError,TimeoutError,KeyError,TypeError,OSError) as e:
                        with self.lock:
                            self.last_error='批量设置未完成：'+name+' '+str(e)
                        return {'ok':False,'band':band,'confirmed':confirmed,'failed':name,
                                'remaining':changed[len(confirmed)+1:], 'error':str(e),
                                'message':'失败项可能已经写入；请重新读取。未自动回滚。'}
                final=self.read_current(band)
                mismatched=[name for name in names if final.get(name)!=settings[name]]
                result={'ok':not mismatched,'band':band,'confirmed':confirmed,'values':final,
                        'mismatched':mismatched}
                if mismatched:
                    with self.lock:self.last_error='最终读回不一致：'+','.join(mismatched)
                    return result
            elif action == 'refresh_both':
                if value not in ('A','B') or not self.write_allowed('main'):
                    raise ValueError('请指定读取结束后 MAIN 留在 A 或 B')
                result = {}
                try:
                    for band in ('A','B'):
                        self.select_band(band)
                        result[band] = self.read_current(band)
                finally:
                    self.select_band(value)
                result['final_main'] = value
            else:
                if not self.write_allowed(action):
                    raise ValueError('该写操作尚未开放')
                if not isinstance(value,dict) or value.get('band') not in ('A','B'):
                    raise ValueError('必须明确指定 A/B 目标波段')
                band, requested = value['band'], value.get('value')
                write, read = operation(action, requested)  # validate before selecting MAIN
                self.select_band(band)
                with self.lock:
                    self.band_values.pop(band, None)
                self.exchange(write,b'\xfb')
                result = self.read_current(band)
                if action in PARAM_READS and result.get(action) != requested:
                    raise ValueError('设置后读回未确认：'+action)
                if action == 'frequency' and result['frequency'] != requested:
                    raise ValueError('设频后读回不一致，请以电台为准')
                if action == 'mode' and result['mode'] != requested:
                    raise ValueError('模式设置后读回不一致，请以电台为准')
            with self.lock:
                self.last_error = ''
                self.last_command = action + '：收到电台应答'
            return result
        except (ValueError, TimeoutError, KeyError, TypeError, OSError) as e:
            with self.lock:
                self.last_error = str(e)
                if action in ('refresh','refresh_both','read_band','main'):
                    # Read failures do not invalidate previously confirmed A/B snapshots.
                    # Their original read_at timestamps remain unchanged.
                    self.values = {}
            raise
        finally:
            self.command_lock.release()

    def presets(self, value=None):
        path=Path(self.cfg.get('presets_file',str(ROOT/'data'/'channels.json')))
        with self.lock:
            entries=json.loads(path.read_text()) if path.exists() else {}
            if value is not None:
                if not isinstance(value,dict):raise ValueError('信道格式错误')
                slot=value.get('slot');name=value.get('name');settings=value.get('settings')
                if not isinstance(slot,int) or isinstance(slot,bool) or not 1<=slot<=99:raise ValueError('信道号为 1–99')
                if not isinstance(name,str) or not 1<=len(name.strip())<=40:raise ValueError('名称长度为 1–40 字')
                validate_settings(settings)
                entries[str(slot)]={'slot':slot,'name':name.strip(),'settings':settings,'saved_at':time.time()}
                path.parent.mkdir(parents=True,exist_ok=True)
                temp=path.with_suffix('.tmp');temp.write_text(json.dumps(entries,ensure_ascii=False,indent=2));temp.replace(path)
            return {'kind':'server_presets','channels':sorted(entries.values(),key=lambda c:c['slot'])}

    def status(self):
        tx_status=self.tx.status()
        with self.lock:
            online = self.target_online()
            return {'room': self.cfg['room'], 'device_ip': self.cfg['device_ip'],
                    'identity': self.cfg['callsign'] + '-' + str(self.cfg['device_ssid']),
                    'connection': self.connection_settings(), 'online': online, 'control_enabled': self.cfg['control_enabled'],
                    'read_enabled': bool(self.cfg.get('read_enabled', False) or self.cfg['control_enabled']),
                    'write_actions': self.cfg.get('write_actions',[]) if self.cfg['control_enabled'] else [],
                    'bands': dict(self.band_values) if online else {},
                    'last_selected_main': self.selected_band if online else None,
                    'counts': dict(self.counts), 'rejected': self.rejected,
                    'values': dict(self.values) if online else {}, 'last_error': self.last_error,
                    'last_command': self.last_command, 'commands_sent': self.command_count,
                    'audio_packets': self.audio_id, 'audio_bytes': self.audio_bytes,
                    'audio_active': bool(self.audio_last and time.monotonic()-self.audio_last < 2),
                    'audio_codec': 'G.711 A-law 8 kHz → PCM16 mono',
                    'opus_note': 'Type 8 仅计数，首版尚未解码',
                    'tx_enabled': bool(self.cfg.get('tx_enabled',False)), 'tx':tx_status, 'uptime': round(time.time()-self.started)}

    def audio_frames(self, after):
        with self.lock:
            now=time.monotonic();cutoff = now-2
            frames = [{'id': i, 'age_ms':round((now-t)*1000,3), 'pcm': base64.b64encode(p).decode()} for i,t,p in self.audio if i>after and t>cutoff]
            return {'latest': self.audio_id, 'sample_rate': 8000, 'frames': frames}

    def wav(self):
        with self.lock:
            pcm = b''.join(p for _,t,p in self.audio if time.monotonic()-t <= 30)
        b = io.BytesIO()
        with wave.open(b, 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(pcm)
        return b.getvalue()

    def run_udp(self):
        while not self.stopping.is_set():
            try:
                self.remote_tick()
                data, addr = self.sock.recvfrom(65535)
                reply = self.ingest(data, addr)
                if reply:
                    self.sock.sendto(reply, addr)
            except socket.timeout:
                pass
            except ValueError:
                if not self.cfg.get('require_pairing'):raise
                # Pairing may be revoked between a tick guard and packet encode.
                # A concurrent logout must not terminate the UDP receiver.
                pass
            except OSError:
                if not self.stopping.is_set():
                    self.last_error = 'UDP 接收异常'


def handler_for(gateway):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # no payloads, identities or query strings in access logs

        def send_bytes(self, status, body, content_type):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def json(self, status, obj):
            self.send_bytes(status, json.dumps(obj, ensure_ascii=False).encode(), 'application/json; charset=utf-8')

        def trusted_host(self):
            return self.headers.get('Host') in ('127.0.0.1:'+str(self.server.server_port), 'localhost:'+str(self.server.server_port))

        def do_GET(self):
            if not self.trusted_host():
                return self.json(403, {'error': '仅允许本机访问；远程使用 SSH 隧道'})
            path = self.path.split('?')[0]
            if path == '/api/connection':return self.json(200,gateway.connection_settings())
            if path == '/api/channels':
                try:return self.json(200,gateway.presets())
                except (ValueError,OSError):return self.json(500,{'error':'信道文件读取失败'})
            if path == '/api/status':
                return self.json(200, gateway.status())
            if path == '/api/audio':
                from urllib.parse import parse_qs, urlsplit
                try:
                    after = int(parse_qs(urlsplit(self.path).query).get('after', ['0'])[0])
                except ValueError:
                    return self.json(400, {'error':'游标错误'})
                return self.json(200, gateway.audio_frames(after))
            if path == '/audio/latest.wav':
                return self.send_bytes(200, gateway.wav(), 'audio/wav')
            files = {'/room-forwarding.js':('room-forwarding.js','text/javascript; charset=utf-8'), '/connection.js':('connection.js','text/javascript; charset=utf-8'), '/vox.js':('vox.js','text/javascript; charset=utf-8'), '/controls.js':('controls.js','text/javascript; charset=utf-8'), '/':('index.html','text/html; charset=utf-8'), '/panel.js':('panel.js','text/javascript; charset=utf-8'), '/style.css':('style.css','text/css; charset=utf-8'), '/mic.js':('mic.js','text/javascript; charset=utf-8'), '/mic-worklet.js':('mic-worklet.js','text/javascript; charset=utf-8')}
            if path in files:
                name, mime = files[path]
                return self.send_bytes(200, (ROOT/'web'/name).read_bytes(), mime)
            self.json(404, {'error':'不存在'})

        def do_POST(self):
            origin = self.headers.get('Origin')
            if not self.trusted_host() or (origin and origin != 'http://'+self.headers['Host']) or self.headers.get('X-NRL-Panel') != '1':
                return self.json(403, {'error':'请求来源不受信任'})
            if self.path not in ('/api/control','/api/channels','/api/tx','/api/connection','/api/room-forwarding'):
                return self.json(404, {'error':'不存在'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= (24576 if self.path == '/api/tx' else 2048):
                    raise ValueError('请求大小错误')
                obj = json.loads(self.rfile.read(size))
                if not isinstance(obj, dict):
                    raise ValueError('请求格式错误')
                if self.path == '/api/room-forwarding':return self.json(200,gateway.set_room_forwarding(obj.get('mode')))
                if self.path == '/api/connection':return self.json(200,gateway.connection_settings(obj))
                if self.path == '/api/tx':
                    return self.json(200,gateway.tx.request(obj))
                if self.path == '/api/channels':
                    return self.json(200,gateway.presets(obj))
                # Reject disabled controls before even validating model fields.
                if not gateway.cfg['control_enabled'] and not (gateway.cfg.get('read_enabled', False) and obj.get('action') == 'refresh'):
                    return self.json(409, {'error':'此操作未开放；当前仅支持已启用的频率、模式读取'})
                result = gateway.command(obj.get('action'), obj.get('value'))
                self.json(200, result)
            except TimeoutError as e:
                self.json(504, {'error':str(e)})
            except (ValueError, KeyError, TypeError, OSError) as e:
                self.json(400, {'error':str(e)})
    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    args = parser.parse_args()
    cfg = json.loads(Path(args.config).read_text())
    if cfg['http_host'] != '127.0.0.1':
        raise SystemExit('首版 HTTP 必须绑定 127.0.0.1；远程访问请使用 SSH 隧道')
    if not cfg['callsign'].isascii() or not 1 <= len(cfg['callsign']) <= 6:
        raise SystemExit('呼号必须是 1–6 字符 ASCII')
    if cfg['device_ssid'] == cfg['controller_ssid']:
        raise SystemExit('控制端和设备 SSID 必须不同')
    g = Gateway(cfg)
    g.config_path = args.config
    g.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    g.sock.bind((cfg['udp_host'], cfg['udp_port']))
    g.sock.settimeout(0.5)
    http = ThreadingHTTPServer((cfg['http_host'], cfg['http_port']), handler_for(g))
    thread = threading.Thread(target=g.run_udp, daemon=True)
    thread.start()
    def stop(*_):
        g.stopping.set()
        threading.Thread(target=http.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print('NRL station gateway ready; HTTP loopback; no automatic radio commands', flush=True)
    try:
        http.serve_forever()
    finally:
        g.stopping.set(); g.sock.close(); http.server_close(); thread.join(2)


if __name__ == '__main__':
    main()
