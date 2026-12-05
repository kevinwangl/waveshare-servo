# waveshare-st3215

通过微雪 Servo Driver with ESP32，按角度和转速控制 ST3215。入口是 `Waveshare.open()`，USB 侧波特率 115200，打开串口时不拉高 DTR/RTS。

控制板要刷 `ST Servo/` 里的 `st-bridge-1` 固件。它开机就打开 USB 串口转发和热点 `ESP32_DEV`，不用再去网页点 Serial Forwarding。

WiFi 模式先读 `http://192.168.4.1/api/info`，再连 TCP 8888 端口收发原始舵机包，功能和串口模式一样。旧固件没有 `/api/info`，会退回网页点动，只能读状态、开关力矩。

```python
bus = Waveshare.open(mode="wifi")   # 电脑先连上 ESP32_DEV，密码 12345678
```

串口和 WiFi 可以同时连着，但同一时间只用一路。

```python
from waveshare_st3215 import Waveshare

bus = Waveshare.open("COM3")
servo = bus.servo(1)
servo.move_to(180, speed=90)
servo.wait_until_stopped()
bus.close()
```

协议库用旁边的 `STServo_Python`（包名 `stservo-sdk`），不复制进本包。

```powershell
py -3 -m pip install -e ../STServo_Python
py -3 -m pip install -e ".[dev]"
py -3 -m pytest
```
