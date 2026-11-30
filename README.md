# waveshare-servo

微雪 Servo Driver with ESP32 和飞特协议库放在一起。顶层目录是 `waveshare-servo`。

- `STServo_Python`：协议库，包名 `stservo-sdk`，导入名 `scservo_sdk`
- `waveshare-st3215`：应用 SDK，导入名 `waveshare_st3215`，入口 `Waveshare.open()`
- `docs/ST3215_SDK方案.md`：方案
- `ST Servo`：ESP32 控制板固件源码，以及编译脚本 `build.sh` 和刷写脚本 `flash.sh`，用法见 `ST Servo/README.md`

应用包只引用协议库，不复制 `scservo_sdk`。

```powershell
py -3 -m pip install -e STServo_Python
py -3 -m pip install -e "waveshare-st3215[dev]"
py -3 -m pytest waveshare-st3215
```

网页上要先打开 Serial Forwarding。本机硬件测试默认使用 COM3。
