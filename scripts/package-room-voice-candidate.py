#!/usr/bin/env python3
"""Package the offline-tested candidate; never publish, flash, or copy private NVS."""
from pathlib import Path
import hashlib,json,shutil,subprocess,zipfile
root=Path(__file__).resolve().parents[1]
version='1.0.1-rc1'
build=root/'work/nrl-esp32-review/build/nrl2730_rc'
out=root/'outputs'/('NRL-CIV-IC2730-'+version)
out.mkdir(parents=True,exist_ok=True)
app=(build/'nrl-esp32.bin').read_bytes()
assert (version+'\0').encode() in app and b'room-voice-v1:' in app
manifest={'name':'NRL-CIV-IC2730','version':version,'target':'ESP32-S3 / NRL2730_RC / 16MB Flash / 8MB PSRAM','source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'live_validation':False,'files':[]}
files={'0x0':'bootloader/bootloader.bin','0x8000':'partition_table/partition-table.bin','0x19000':'ota_data_initial.bin','0x20000':'nrl-esp32.bin','0xa20000':'srmodels/srmodels.bin'}
for offset,path in files.items():
 src=build/path;dst=out/src.name;shutil.copy2(src,dst)
 manifest['files'].append({'offset':offset,'file':dst.name,'bytes':dst.stat().st_size,'sha256':hashlib.sha256(dst.read_bytes()).hexdigest()})
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
shutil.copy2(root/'docs/ROOM-ROUTING.md',out/'ROOM-ROUTING.md')
(out/'README.md').write_text('''# NRL-CIV-IC2730 1.0.1-rc1 候选固件

本包仅完成离线模拟、回归测试和编译，未刷入实机，未验证三端实际音频或射频发射。不是正式 Release，未替换在线刷写页的 1.0.0。

适用本项目 ESP32-S3 定制 CI-V 盒子（16 MB Flash / 8 MB PSRAM）。
新增标准 NRL 多端语音及网页四档转发：关闭（默认）、房间→2730、2730→房间、双向。开启房间→2730会让房间内客户端语音触发电台发射。设置由密钥认证并经盒子确认，保存于 NVS。关闭网页不会关闭已启用的桥接。

盒子→房间需要实际 SQL 或盒子 VOX 门控；无 SQL 接线且盒子 VOX 关闭时，不会广播电台接收音频。网页私有监听仍保持原行为。转发关闭时只保留原有私有远控。

## 升级和回退
先备份目标设备完整闪存并停止发射。已有本项目兼容分区的盒子可在本地固件更新页上传 nrl-esp32.bin 进行应用升级，保留 NVS；完整分文件写入地址见 manifest.json，只适用于确认过的相同分区。不要擦除全芯片，不要覆盖 NVS。回退使用同一设备的升级前备份或已验证正式版，备份可能含设备密钥，勿公开。

完成刷写后，在网页重新配对，先确认四档开关可读回，保持关闭；再按 ROOM-ROUTING.md 分方向进行受控实机验收。固件不会自动开启桥接。
''')
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(out.iterdir()) if p.is_file() and p.name!='SHA256SUMS'))
archive=out.parent/(out.name+'.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
 for p in sorted(out.iterdir()):
  if p.is_file():z.write(p,out.name+'/'+p.name)
print(archive)
print(hashlib.sha256(archive.read_bytes()).hexdigest())
