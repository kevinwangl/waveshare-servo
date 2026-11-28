# waveshare-st3215

通过微雪 Servo Driver with ESP32，按角度和转速控制 ST3215。入口是 `Waveshare.open()`，USB 侧波特率 115200，打开串口时不拉高 DTR/RTS。

网页上要先打开 Serial Forwarding。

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
