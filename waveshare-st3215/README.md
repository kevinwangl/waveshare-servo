# waveshare-st3215

通过微雪 Servo Driver with ESP32，按角度（度）和转速（度/秒）控制 ST3215。入口是 `Waveshare.open()`。

控制板要刷仓库 `firmware/` 里的 `st-bridge-1` 固件。它开机就打开 USB 串口转发和热点 `ESP32_DEV`，也可以加入局域网（见仓库 `docs/使用说明.md`）。

## 安装

这个包和协议库 `stservo-sdk` 都没有上传 PyPI，**先装协议库，再装本包**：

```sh
pip install "git+https://github.com/kevinwangl/waveshare-servo.git#subdirectory=STServo_Python"
pip install "git+https://github.com/kevinwangl/waveshare-servo.git#subdirectory=waveshare-st3215"
```

本地开发：克隆仓库后 `pip install -e STServo_Python -e "waveshare-st3215[dev]"`。

## 快速开始

```python
from waveshare_st3215 import Waveshare

with Waveshare.open() as bus:                 # 自动找 USB 串口
    servo = bus.servo(1)
    servo.move_to(180, speed=90)
    servo.wait_until_stopped(timeout=5)
    print(servo.read().angle_deg)
```

WiFi：

```python
Waveshare.open(mode="wifi")                          # 连板子热点 ESP32_DEV
Waveshare.open(mode="wifi", host="st-bridge.local")  # 连局域网里的板子
```

## 文档

- [集成指南](docs/集成指南.md)：安装、接口参考、单位规则、连接方式、并发约定、错误处理、已知限制。
- [examples/](examples/)：可运行的示例脚本。

## 测试

```sh
pytest waveshare-st3215
```

硬件测试要接着板子和舵机，会让舵机转动。
