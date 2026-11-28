# 项目记忆

路径：`C:\Users\wangl\Downloads\waveshare-servo`。原来的 `C:\Users\wangl\Downloads\STServo_Python` 已空，当时被工作区占用删不掉。

## 目录

- `STServo_Python`：协议库，PyPI 名 `stservo-sdk`，导入名 `scservo_sdk`。源码已移出失效的 `stservo-env`，该虚拟环境已删除。`STservo_sdk` 不打包。
- `waveshare-st3215`：应用 SDK，导入名 `waveshare_st3215`。本机已 `pip install -e`。未上传 PyPI。
- `docs/ST3215_SDK方案.md`：方案。应用入口用全名 `Waveshare`，不用 `WS`。

## 硬件

- 微雪 Servo Driver with ESP32。USB 是 CP210x，Windows 上为 COM3。热点 `ESP32_DEV`，密码 `12345678`，地址 `http://192.168.4.1`。
- 舵机 ST3215，ID 1，型号 777，协议 `sms_sts`。0–4095 步对应 0°–360°。
- 串口转发：电脑到板子 115200，板子到舵机 1000000。打开串口必须先把 DTR、RTS 置低，否则 ESP32 复位并退出转发。
- 角度限位曾被 SC 大端写坏，已恢复为 0 和 4095。不要在 SC 固件里点 Set Servo Mode。
- 当前板子读 16 位数是大端。串口 1043 步时网页显示 4868。网页 Position+ / Position- 会让舵机转，但目标按大端写入，对 ST3215 是错的。
- WiFi 要正确按角度转动，需要刷下载目录里的 `SERVO_DRIVER_WITH_ESP32_ST_FACTORY`。尚未刷写。未获明确要求不要刷。

## API

- 串口：`Waveshare.open()` 或 `Waveshare.open("COM3")`。`move_to`、`stop`、`torque`、`prepare`、`action`、`sync_move` 可用。`ping()` 返回型号 777。
- WiFi：`Waveshare.open(mode="wifi")`。`read`、`torque`、`ping` 可用。`ping()` 返回 ID，不是型号。`prepare`、`action`、`sync_move` 抛 `ServoError`。检测到位置字节序反了时，`move_to` 和 `stop` 也拒绝，避免点动到错误角度。
- `zero_deg`、`invert` 只在软件里生效，不写 EPROM。不要改 ID、波特率、中位校准、轮模式、步进模式。

## 测试

在 `waveshare-servo` 下执行 `py -3 -m pytest waveshare-st3215`。最近一次完整跑是 38 项通过。串口真机默认走自动找到的 CP210x。WiFi 真机连不上 `192.168.4.1` 就跳过。WiFi 测试结束会重新打开串口转发。
