# ESP32 控制盒硬件资料

`reference/` 收录用户提供的 NRL2730-RC 作者原理图、分体电台盒子手册和联网教程。保留原文件及署名；这些是作者参考资料，不是本项目原创 PCB 或可直接下单的生产文件。当前未取得可编辑 PCB、Gerber 和完整 BOM，仓库不宣称包含这些文件。

已验证目标：ESP32-S3，16 MB Flash / 8 MB PSRAM；IC-2730。
CI-V 映射：TX GPIO43、RX GPIO44；具体电平转换和接线必须按原理图及实物核对，不能直接假设电台口是 3.3 V UART。
板型定义见 `../firmware/esp32/src/app/driver/board_pins_nrl2730_rc.h`。接线包括手咪接口及音频链路，详见原作者手册。

硬件参考 PDF 的权利归原作者；软件 MIT 许可证不自动授权这些文档的再发行或硬件生产。
