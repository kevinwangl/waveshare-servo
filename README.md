# waveshare-servo

微雪 Servo Driver with ESP32 和飞特协议库放在一起。顶层目录是 `waveshare-servo`。

- `STServo_Python`：协议库，包名 `waveshare-st3215-protocol`，导入名 `waveshare_st3215_protocol`
- `waveshare-st3215`：应用 SDK，导入名 `waveshare_st3215`，入口 `Waveshare.open()`
- `docs/使用说明.md`：连接、刷固件、局域网配置、Python 用法和常见问题
- `docs/ST3215_SDK方案.md`：应用 SDK 方案
- `docs/固件改造方案.md`：控制板固件 `st-bridge-1` 的改造方案、刷写记录和验证结果
- `firmware`：ESP32 控制板固件 `st-bridge-1` 源码，以及编译和刷写脚本（macOS 用 `build.sh`、`flash.sh`，Windows 用 `build.ps1`、`flash.ps1`），用法见 `firmware/README.md`
- `hardware`：舵机和控制板的 3D 模型（STEP），说明见 `hardware/README.md`

应用包只引用协议库，不复制 `waveshare_st3215_protocol`。

```powershell
py -3 -m pip install -e STServo_Python
py -3 -m pip install -e "waveshare-st3215[dev]"
py -3 -m pytest waveshare-st3215
```

控制板刷 `st-bridge-1` 固件后，开机即打开 USB 串口转发和 WiFi 热点，不用再去网页操作。硬件测试自动找 CP210x 串口；电脑连上 `ESP32_DEV` 时，同一套硬件测试会再走 WiFi 跑一遍。
