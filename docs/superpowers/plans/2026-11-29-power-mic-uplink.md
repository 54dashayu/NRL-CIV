# Power and browser microphone uplink
Authorized: implement LOW/MID/HIGH controls and microphone uplink; VOX unchanged; announce before RF test.
1. Extend 14 0A power decode/write, optional batch/preset field for old preset compatibility. UI unified apply.
2. Add disabled-by-default tx HTTP controller. Prepare reads selected band and real TX frequency/power; does not emit voice. Start rechecks expected settings and holds command lock. Session uses random token, ordered PCM16/8k chunks, bounded queue, 300 ms starvation, 10 s hard limit, peer checks. Stop emits no more voice; query 1C00 after release window.
3. AudioWorklet capture and resampling, local meter first. Hold PTT only after explicit readiness checkbox. Stop on pointer/key release, blur, visibility, track end, unload or request failure. Stop receive playback while transmitting.
4. Offline mock tests for codecs, ordering, permission, session lock, timeout, stop/release verification; frontend syntax and regression. Read power on real device only; no automated RF test this turn.

## 本轮验证结果

- 服务端 32 项离线测试通过；面板及麦克风 Node 测试通过。
- 本地服务已重启，网页麦克风与 PTT 已开放，随机会话令牌、串口互斥、断流释放和 10 秒限时已接入。
- 页面实际显示 SQL 154 / HIGH；当前 MAIN 读回 438.100 MHz FM 单工。未代用户发射，真实麦克风调制听感待用户监听验收。
- VOX 经设备 audio 页只读核验为关闭，未修改盒子配置。
- 自动读取不进入全页 busy 状态，失败保留最近读数；手咪改为普通待提交频率输入框。
