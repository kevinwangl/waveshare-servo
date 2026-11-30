# 项目记忆

路径：Windows 上是 `C:\Users\wangl\Downloads\waveshare-servo`，macOS 上是 `/Users/sm4299/Downloads/bryan/waveshare-servo`。原来的 `C:\Users\wangl\Downloads\STServo_Python` 已空，当时被工作区占用删不掉。

GitHub：`https://github.com/kevinwangl/waveshare-servo`，**公开仓库**。不要提交密码、热点账号、flash 备份。

## 目录

- `STServo_Python`：协议库，PyPI 名 `stservo-sdk`，导入名 `scservo_sdk`。源码已移出失效的 `stservo-env`，该虚拟环境已删除。`STservo_sdk` 不打包。
- `waveshare-st3215`：应用 SDK，导入名 `waveshare_st3215`。Windows 本机已 `pip install -e`。未上传 PyPI。
- `docs/ST3215_SDK方案.md`：方案。应用入口用全名 `Waveshare`，不用 `WS`。
- `ST Servo`：控制板固件。`ServoDriverST/` 是微雪 ST 出厂固件源码（与 `SERVO_DRIVER_WITH_ESP32_ST_FACTORY` 的 bin 字符串一致），`SCServo/` 是飞特 Arduino 库。`build.sh` 编译，`flash.sh` 刷写，`check_otadata.py` 判断启动分区，用法见 `ST Servo/README.md`。产物在 `ST Servo/build/`，备份在 `ST Servo/backups/`，都被 git 忽略。
- 源码里原有的 STA 热点账号密码已换成占位符 `YOUR_WIFI_SSID` / `YOUR_WIFI_PASSWORD`。

## 硬件

- 微雪 Servo Driver with ESP32。USB 是 CP210x，Windows 上为 COM3，macOS 上为 `/dev/cu.usbserial-*` 或 `/dev/cu.SLAB_USBtoUART`。热点 `ESP32_DEV`，密码 `12345678`，地址 `http://192.168.4.1`。
- 舵机 ST3215，ID 1，型号 777，协议 `sms_sts`，小端。0–4095 步对应 0°–360°。
- 串口转发：电脑到板子 115200，板子到舵机 1000000。打开串口必须先把 DTR、RTS 置低，否则 ESP32 复位并退出转发。
- 角度限位曾被 SC 大端写坏，已恢复为 0 和 4095。不要在 SC 固件里点 Set Servo Mode。
- 当前板子是 SC 固件，读 16 位数是大端。串口 1043 步时网页显示 4868。网页 Position+ / Position- 会让舵机转，但目标按大端写入，对 ST3215 是错的。
- **尚未刷写任何固件。未获明确要求不要刷。**

## 固件

- ST 固件的 HTTP 接口只有 `/readSTS`、`/readID`、`/cmd?inputT=&inputI=&inputA=&inputB=`，没有写目标位置、读写任意寄存器、同步读写。刷 ST 固件只能修好字节序，WiFi 仍做不到与串口等价。
- WiFi 与串口等价的推荐方案：在固件里加 TCP 透传（参照 `workingModeSelect()` 的串口转发），SDK 用 `serial.serial_for_url("socket://192.168.4.1:<端口>")` 复用 `sms_sts`。尚未实现。
- 固件已知问题：`InfoUpdateThreading` 每 600ms 轮询总线，与网页指令无互斥；`/readSTS` 数据最多滞后 600ms；`handleID()` 在未搜索完时不回包。
- 网页 cmd 1/11（设中位）、1/12 和 1/13（改模式和最大角度限位）、1/16（改 ID）会写 EPROM，SDK 不得发送。
- 编译环境（macOS arm64）：arduino-cli 用 Arduino IDE 自带的，配置 `~/.arduinoIDE/arduino-cli.yaml`；核心固定 `esp32:esp32@2.0.17-cn`（3.x 的 ESP-NOW 回调签名不兼容）；核心自带 esptool 是 x86_64，无 Rosetta 跑不了，用 `~/.cache/esptool-venv` 里的 esptool 4.5.1。已验证能编译，应用约 816KB。
- 刷写方案 1：只写应用到 `0x10000`，保留 bootloader 和分区表。`flash.sh` 会先核对板上分区表、确认 otadata 指向 `0x10000` 的分区、备份整片 4MB，输入 yes 才写入。出厂分区表在 `0x290000` 有 4K `eeprom` 分区，与 Arduino default 分区表不同。
- macOS 自带 bash 3.2：`set -u` 下空数组要写 `${arr[@]+"${arr[@]}"}`；变量后紧跟中文标点要写 `${VAR}`。

## API

- 串口：`Waveshare.open()` 或 `Waveshare.open("COM3")`。`move_to`、`stop`、`torque`、`prepare`、`action`、`sync_move` 可用。`ping()` 返回型号 777。
- WiFi：`Waveshare.open(mode="wifi")`。`read`、`torque`、`ping` 可用。`ping()` 返回 ID，不是型号。`prepare`、`action`、`sync_move` 抛 `ServoError`。检测到位置字节序反了时，`move_to` 和 `stop` 也拒绝，避免点动到错误角度。
- `zero_deg`、`invert` 只在软件里生效，不写 EPROM。不要改 ID、波特率、中位校准、轮模式、步进模式。
- 已核对 `servo.py`，待处理：`sync_move` 忽略每个舵机的 `zero_deg`、`invert`；负载按 BIT15 取符号，文档说方向位是 BIT10，待真机确认；缺状态字节（0x41）解析、RESET（0x0A）、SYNC READ（0x82）。

## 测试

Windows 在 `waveshare-servo` 下执行 `py -3 -m pytest waveshare-st3215`，macOS 用 `python3 -m pytest waveshare-st3215`（本机尚未装 pytest）。最近一次完整跑是 38 项通过，串口真机测试全部通过；WiFi 模式的移动类操作不可用。串口真机默认走自动找到的 CP210x。WiFi 真机连不上 `192.168.4.1` 就跳过。WiFi 测试结束会重新打开串口转发。
