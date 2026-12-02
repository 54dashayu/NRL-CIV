#!/usr/bin/env python3
"""Compile actual default initializers (no hardware, NVS or network).
The source functions are extracted unchanged; hardware-dependent enums/pins are
provided by the existing host board shim. This checks fresh/reset defaults only.
"""
from pathlib import Path
import json, subprocess, tempfile
root = Path(__file__).resolve().parents[1]
fw = root / 'firmware/esp32'
s = (fw / 'src/app/driver/external_radio.cpp').read_text()
constants = s[s.index('constexpr const char *kConfigNvsNamespace'):s.index('struct PersistedExternalRadioConfig')]
def function(name):
    start = s.index('static void ' + name + '(void)')
    brace = s.index('{', start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (s[end] == '{') - (s[end] == '}')
        end += 1
    return s[start:end]
profile = json.loads((root / 'firmware/esp32/profiles/nrl2730-audio-defaults.json').read_text())['audio']
checks = []
for key, value in profile.items():
    key = {'voice_mix':'voice_mix_enabled', 'mic_pcm_gain':'mic_pcm_gain_milli'}.get(key, key)
    if key == 'mic_pcm_gain_milli': value = round(float(value) * 1000)
    if isinstance(value, bool): value = int(value)
    checks.append(f'assert(s_config.{key} == {value});')
body = '\n'.join(function(n) for n in ['applyDefaultDrcConfig','applyDefaultAdcConfig','applyDefaultAudioConfig'])
code = '''#include <cassert>
#include "app/driver/external_radio.h"
#include "app/driver/board_pins.h"
static ExternalRadioConfig s_config{};
static uint8_t defaultAecReferenceSource(){return 0;}
''' + constants + body + '\nint main(){applyDefaultAudioConfig();\n' + '\n'.join(checks) + '\n}'
with tempfile.TemporaryDirectory() as d:
    source = Path(d) / 'defaults.cpp'; source.write_text(code)
    exe = Path(d) / 'defaults'
    subprocess.run(['c++','-std=c++17','-DNRL_BOARD=NRL_BOARD_NRL2730_RC','-I'+str(fw/'tests/rc_shims'),'-I'+str(fw/'src'),str(source),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print(f'PASS {len(checks)} audio defaults match user-approved recommended profile (host initialization only)')
