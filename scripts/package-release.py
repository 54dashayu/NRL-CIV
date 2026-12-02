#!/usr/bin/env python3
"""Package the 1.0.1 release from the verified local build, without device data."""
from pathlib import Path
import hashlib,json,shutil,subprocess,zipfile
root=Path(__file__).resolve().parents[1]
version='1.0.1'
build=root/'work/nrl-esp32-review/build/nrl2730_rc'
out=root/'outputs'/('NRL-CIV-IC2730-'+version)
out.mkdir(parents=True,exist_ok=True)
app=(build/'nrl-esp32.bin').read_bytes()
assert (version+'\0').encode() in app and b'room-voice-v1:' in app
manifest={'name':'NRL-CIV-IC2730','version':version,'target':'ESP32-S3 / NRL2730_RC / 16MB Flash / 8MB PSRAM','source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'live_validation':False,'validation_note':'104 Python tests and frontend regression scripts passed. RC1 hardware pairing and CI-V verified; final binary not reflashed. Room audio speed/stutter remains a known issue.','files':[]}
files={'0x0':'bootloader/bootloader.bin','0x8000':'partition_table/partition-table.bin','0x19000':'ota_data_initial.bin','0x20000':'nrl-esp32.bin','0xa20000':'srmodels/srmodels.bin'}
parts=[]
web=root/'web-flasher/firmware'/version;web.mkdir(parents=True,exist_ok=True)
for offset,path in files.items():
 src=build/path;dst=out/src.name;shutil.copy2(src,dst);shutil.copy2(src,web/src.name)
 manifest['files'].append({'offset':offset,'file':dst.name,'bytes':dst.stat().st_size,'sha256':hashlib.sha256(dst.read_bytes()).hexdigest()})
 parts.append({'path':f'firmware/{version}/{dst.name}','offset':int(offset,16)})
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
for filename in ('FLASHING.md','CHANGELOG.md'):shutil.copy2(root/'releases'/version/filename,out/filename)
shutil.copy2(root/'docs/ROOM-ROUTING.md',out/'ROOM-ROUTING.md')
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(out.iterdir()) if p.is_file() and p.name!='SHA256SUMS'))
archive=out.parent/(out.name+'.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
 for p in sorted(out.iterdir()):
  if p.is_file():z.write(p,out.name+'/'+p.name)
(root/'web-flasher/manifest.json').write_text(json.dumps({'name':'NRL-CIV-IC2730','version':version,'new_install_prompt_erase':True,'new_install_improv_wait_time':0,'builds':[{'chipFamily':'ESP32-S3','parts':parts}]},indent=2)+'\n')
(root/'releases'/version/'manifest.json').write_text((out/'manifest.json').read_text())
(root/'releases'/version/'SHA256SUMS').write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n'+(out/'SHA256SUMS').read_text())
print(archive)
