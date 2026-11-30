# IC-2730 本地台站网关 0.1

2026-11-29。本模块是独立的单台站 NRL2 网关和虚拟面板，不是上游完整多房间、账号、管理后台服务器。原 `server/` Go 服务保留，二者不能同时占用 UDP 60050。当前网关无需第三方 Python 依赖或数据库。

## 本机运行

在项目根目录执行：

```sh
python3 scripts/station-server.py start
python3 scripts/station-server.py status
python3 scripts/station-server.py stop
python3 -m unittest discover -s gateway/tests -v
```

面板：http://127.0.0.1:18080/ 。HTTP 仅监听本机，不能使用电脑局域网 IP 打开面板。设备连接 UDP 60050。

启动器首次从 `gateway/config.example.json` 建立 `work/station-server/config.json`；后续保留配置。修改配置后需要 stop/start。PID、日志、配置在 `work/station-server/`，不提交 Git。停止网关不会自动恢复盒子服务器地址。

本次实测：电脑 192.168.31.234；盒子 192.168.31.99、BH1JSS-30。盒子的服务器目标已改为 192.168.31.234:60050，并经管理页读回、真实 Type 2 心跳验证。原目标 101.133.166.204:60050 已记录在本机 `work/station-server/device-target-before.json`。需要回退时，在盒子 `/nrl` 页面只恢复服务器地址和端口。电脑 IP 应做 DHCP 保留；IP 改变后需要同步修改盒子目标。

## 实现与验收边界

- NRL2 Type 2 心跳返回及按设备 IP、呼号、SSID 接入限制；已真实接入。此限制不是密码学认证。
- Type 1 G.711 A-law 8 kHz 转 PCM16，网页监听、最近 30 秒 WAV；环形内存不自动落盘。合成数据解码测试通过，真实音频待现场验证。Type 8 Opus 仅计数。
- 面板有真实/独立演示模式。演示值不会发控制报文，离线状态不会显示虚构的实机频率。
- CI-V 命令编码和 Type 12 收发已实现并通过回环模拟设备验证：频率、模式、MAIN A/B、异频方向及频差、CTCSS/DTCS。不代表实机已经支持。
- `control_enabled` 默认 false：当前固件的 SCI/UART 透传未确认。所查 `bh4tdv_2900w` 源码设置 `NRL_HAS_SCI_SERIAL=0`、SCI RX/TX=-1，设备串口页面也是未启用状态。不能根据模块焊盘号猜 GPIO。应先由作者确认该定制板的 CI-V 管脚和匹配固件。
- CI-V 电台地址为 0x90。界面软件步进不修改电台内部 TS；首版实机频率只接受 5 kHz 网格。A/B 选择会改变 MAIN；没有双波段被动实时同步。亚音等写后读回目前显示原始应答，尚未逐项比对目标值。
- 无自动查询、无原始指令接口、无 PTT/发射音频/开关机接口。本次发送控制指令为 0。
- 心跳失效时间 10 秒；指令超时 3 秒，不自动重试。晚到响应、网络抖动补偿、控制权租约、认证/多房间仍是后续工作。

## 家庭 Linux 服务器迁移基础

已提供 `deploy/nrl-station.service` 模板，未在家庭服务器执行或完成 Linux 实机验收。

1. 安装 Python 3.10 或更新版；创建无登录系统用户/组 `nrl`。
2. 将 `gateway/` 复制到 `/opt/nrl-station/gateway/`，由 root 持有且可供 nrl 读取。
3. 将示例配置复制到 `/etc/nrl-station/config.json`，所有者 root:nrl，权限 0640。按新网络修改 device_ip、呼号/SSID；HTTP 保持 127.0.0.1，控制保持 false。
4. 安装 service 到 `/etc/systemd/system/`，运行 `systemctl daemon-reload`，`systemctl enable --now nrl-station`，检查 `systemctl status nrl-station` 和 `journalctl -u nrl-station`。
5. UDP 60050 仅向设备的可信 LAN/VPN 地址开放，不做公网端口映射。盒子目标改为该服务器可达地址。
6. 管理电脑通过 `ssh -N -L 18080:127.0.0.1:18080 用户@家庭服务器` 访问，浏览器仍打开 http://127.0.0.1:18080/ 。本机旧服务需先停止，避免隧道端口冲突。
7. 重新验证真实心跳、接收音频，再在确认固件通道后逐项验证控制。CI-V 写入测试前记录原频率/模式/MAIN，完成后恢复。

家庭服务停用/回退：停止并禁用 systemd 服务，将盒子目标恢复至迁移前记录的地址。此版本无数据库迁移；需备份的主要是配置和手动下载的音频文件。

## 已执行验证

8 项 unittest：报文准入/心跳、音频解码/WAV/去重/过期、CI-V 编码及禁止命令、控制关闭不发送、分片应答与回显过滤、真实回环 UDP 模拟电台、HTTP 来源限制、Opus 不误解码。

Playwright：演示 A 步进 145.000→145.005；B 设置 439.000；服务端 commands_sent 仍为 0；切回真实模式清除演示值；390px 手机宽度无横向溢出。桌面与手机截图已检查。
