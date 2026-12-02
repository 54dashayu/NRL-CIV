# NRL-CIV-IC2730

ESP32-S3 控制盒固件与 IC-2730 远程控制面板。当前网页／网关版本 **1.0.2（构建 20261202.1）**；正式固件版本 **1.0.1**。

**1.0.1**（候选版为 1.0.1-rc1） 增加标准 NRL 房间语音和网页四档转发开关（默认关闭），已完成离线测试与编译，并于 2026-12-02 刷入 BH1JSS-30；真实配对、转发关闭确认及 CI-V 读回通过，实机三端通话尚待验收。网页 1.0.2 修复零序号语音包误去重及上行上传等待期间丢帧；2026-12-02 用户确认本轮测试正常。正式包重新构建，未再次刷机；[更新记录](releases/1.0.1/CHANGELOG.md)。使用方式与限制见 [房间转发说明](docs/ROOM-ROUTING.md)。

## 网页控制端预览

[![NRL-CIV 网页控制端：IC-2730 双频虚拟机头、服务器信道名称与虚拟手咪](web-flasher/images/nrl-civ-panel.png)](https://nrl.bh1jss.net/)

双频状态与信道名称一目了然，搭配虚拟手咪完成远程操作。点击图片进入网页控制端。

## 使用入口

- [网页／网关 1.0.2 更新记录](https://github.com/54dashayu/NRL-CIV-IC2730/releases/tag/v1.0.2)

- [远程控制端](https://nrl.bh1jss.net/)
- [在线 USB 刷写](https://app.bh1jss.net/nrl-flasher/)
- [1.0.1 下载与更新记录](https://github.com/54dashayu/NRL-CIV-IC2730/releases/tag/v1.0.1)
- [刷机与回退说明](releases/1.0.1/FLASHING.md)

## 控制盒实物

### 控制盒与配件

![NRL2730_RC 控制盒与配件](web-flasher/images/nrl-civ-kit.jpg)

### 电源、天线与 SP / CI-V 接口

![NRL2730_RC 电源、天线与 SP / CI-V 接口](web-flasher/images/nrl-civ-rear.jpg)

### 指示灯、USB 与电台连接接口

![NRL2730_RC 指示灯、USB 与电台连接接口](web-flasher/images/nrl-civ-front.jpg)

## 内容

- `hardware/`：作者提供的控制盒原理图、接线及联网参考手册。
- `firmware/esp32/`：基于 NRL-ESP32 的完整源码快照，包含 NRL2730_RC 板型与设备密钥功能。
- `firmware/security/`：跨平台 NCV1 握手与加密核心。
- `gateway/`：NRL UDP 音频、CI-V 网关，以及网页机头、手咪、信道、录音、PTT 和网页 VOX。
- `cloud/`：HTTPS 门户、设备配对、会话及控制权隔离。
- `deploy/`：Nginx、systemd 部署模板，路径和域名需按部署环境调整。
- `tests/pairing/`：C++/Python 跨语言握手与权限模拟测试。
- `outputs/NRL-CIV-IC2730-1.0.1.zip`：分文件固件、写入地址、校验值、刷机说明与更新记录。

## 当前行为

网页配对需要盒子 `/nrl` 页面生成的设备密钥，呼号和 SSID 只是身份标识。密钥不提交到仓库。云端通过 NRL 主站和私人房间转发，不直接访问用户局域网 IP。云端设备路由由管理员配置，尚不是任意设备自助注册平台。

配对后自动取得可用控制权并读取状态，默认每 3 秒读取。首次 MAIN 已知时保留原主段，未知时按网页当前操作段初始化 A/B，完成后回到该段；不自动发射。当前 PCB 及固件仅以已验证 ESP32-S3 控制盒为目标，不能作为任意 ESP32 通用固件。

## 验证

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r cloud/requirements.txt
python -m unittest discover -s cloud/tests
python -m unittest discover -s gateway/tests
python -m unittest discover -s tests/pairing
node gateway/tests/test_panel.cjs
python scripts/test-nrl-civ-audio-defaults.py
python firmware/esp32/scripts/test_nrl2730_rc.py
```

跨语言测试需 C++ 编译器和 OpenSSL 开发库。固件使用 ESP-IDF 6.2，配置环境后执行：

```sh
cd firmware/esp32
python scripts/build.py nrl2730_rc build
```

该板型构建助手禁止自动刷写；刷写前应核对硬件、备份完整闪存，并按发布包 manifest.json 的地址写入。不要擦除 NVS。

## 版本与验收边界

1.0.0 已刷入目标盒子，真实 PSA 加密握手、CI-V 读回及音频包接收通过；本次版本验收未进行 RF 发射或听感测试。网页布局及首次自动读取修复属于后续网页更新，不需要重新刷固件。

音频默认值：PGA 6、MIC 193、PCM 1.0、线路输出 190、ADC Scale 1；盒子模拟 VOX 默认关闭。已有有效 NVS 配置保留。

## 来源

固件上游：https://github.com/hicaoc/NRL-ESP32 ，保留其 MIT 许可证和第三方声明。`firmware/esp32/docs/nrl2730-rc.md` 是历史开发记录，部分状态早于 1.0.0；当前状态以本说明及发布包验收记录为准。
界面参考：https://github.com/moface/nrl-ic-2730-simulator 。硬件资料来源及范围见 `hardware/README.md`。

作者主页：https://bh1jss.net/ 。非 Icom 官方产品。
