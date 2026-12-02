# NRL-CIV 1.0.1 刷机说明

## 适用范围

仅用于 NRL2730_RC 定制控制盒：ESP32-S3、16 MB Flash、8 MB PSRAM。CI-V TX GPIO43 / RX GPIO44。请先核对 hardware/reference 原理图与实物，不能用于任意 ESP32-S3 板。

## 在线 USB 刷写

入口：https://app.bh1jss.net/nrl-flasher/

使用电脑 Chrome/Edge，经 USB 数据线连接。先停止发射、退出串口监视器并备份。核对页面板型后勾选确认，点击连接，选择对应 USB 串口，再在工具对话框中安装。
**不要勾选 Erase device**；勾选后会清空现有配置和设备密钥。网页使用分文件写入，保留分区间隙中的 NVS；它不自动备份闪存。工具能识别芯片系列，但不能判断你的 PCB 接线和 PSRAM 是否适配。

## 命令行备份及写入

安装 Python 与 esptool 5.x，将下列 PORT 替换成实际串口（例如 /dev/cu.usbmodem... 或 COM3）。

```sh
python -m pip install 'esptool>=5,<6'
python -m esptool --chip esp32s3 --port PORT flash-id
python -m esptool --chip esp32s3 --port PORT read-flash 0 0x1000000 backup-16mb.bin
```

确认检测到 16 MB Flash，再解压发布包，进入 NRL-CIV-IC2730-1.0.1 目录：

```sh
python -m esptool --chip esp32s3 --port PORT --baud 921600 write-flash --flash-mode dio --flash-freq 80m --flash-size 16MB 0x0 bootloader.bin 0x8000 partition-table.bin 0x19000 ota_data_initial.bin 0x20000 nrl-esp32.bin 0xa20000 srmodels.bin
```

| 地址 | 文件 |
|---|---|
| 0x0 | bootloader.bin |
| 0x8000 | partition-table.bin |
| 0x19000 | ota_data_initial.bin |
| 0x20000 | nrl-esp32.bin |
| 0xa20000 | srmodels.bin |

这是已验证分区布局；从其他固件迁移前应比对分区表，不能假设任意旧固件配置兼容。保留 NVS 需要不擦除整片且布局一致。首次没有有效配置时按原硬件手册完成 Wi-Fi/串口配置。

## 配对与验收

启动后检查固件显示 NRL-CIV 1.0.1。在盒子 /nrl 页面复制随机设备密钥，网页使用呼号、SSID 和密钥配对。密钥不等于 MAC，也不应公开。
网页配对后，可在“服务器、SSID 与房间设置”中修改公网服务器域名/IP、UDP 端口、控制端 SSID 和房间方式。盒子后台也需配置相同服务器、端口，并与网页端处于同一房间；保存后重新配对。此项为网页与网关更新，无需重刷固件，在线刷写仍提供正式版 1.0.1。

先检查 CI-V 参数读回，再自行进行受控音频/PTT 验收。音频默认 PGA=6、MIC=193、PCM=1.0、线路输出=190，盒子模拟 VOX 默认关闭。网页 VOX 独立配置。

## 回退

用同一设备刷写前保存的完整备份回退（会恢复备份时全部配置）：

```sh
python -m esptool --chip esp32s3 --port PORT write-flash 0x0 backup-16mb.bin
```

备份可能包含 Wi-Fi 凭据及密钥，不要上传。旧固件与加密网关不兼容时还需恢复配套网关配置。

## 验证边界

候选版 1.0.1-rc1 已完成目标盒子升级、配置保留、真实配对和 CI-V 读回。正式版 1.0.1 已重新构建并通过离线回归，未再次刷机。普通客户端与网页之间的音频加速/卡顿仍在排查；浏览器实际刷写与完整三端听感尚待验收。详见 CHANGELOG.md。
