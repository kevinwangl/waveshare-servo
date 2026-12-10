# ST3215 应用层 SDK 方案

状态：已实现。下面的目录和迁移描述（如 `stservo-env`）是当时的设计记录，现状以 `docs/使用说明.md` 为准。控制板已刷 `st-bridge-1` 固件，串口和 WiFi 硬件测试都通过。固件改造见 `docs/固件改造方案.md`。

目标：在现有 `waveshare_st3215_protocol` 之上封装一层应用接口。调用方只使用角度（度）和转速（度/秒）。Windows 和 macOS 安装同一个纯 Python 包。入口只对应微雪控制板，类名用 `Waveshare`，不用缩写。

已验证的硬件链路：

- 舵机：ST3215，ID 1，型号 777，协议 `sms_sts`
- 控制板：微雪 Servo Driver with ESP32，刷 `firmware/` 编出的 `st-bridge-1` 固件，开机即转发
- 电脑到控制板：USB 串口 115200。打开串口时 DTR、RTS 必须保持低，否则 ESP32 复位并退出转发
- 控制板到舵机：板内 1000000，应用层不直接使用这个波特率
- 位置范围：0–4095 步对应 0°–360°
- 当前开发机：Windows，端口 COM3，舵机已连接，硬件测试直接跑

## 1. 顶层目录

现在外层目录和里面的协议库都叫 `STServo_Python`，两层同名。外层实际要放两个项目：微雪应用 SDK，以及它引用的协议库。外层改名为 `waveshare-servo`。

用全名 `Waveshare`，不用 `WS`。顶层目录、包名和代码入口都用这个词。顶层不叫 `ST3215`，因为协议库还包含 SC 系列。也不继续叫 `STServo_Python`，那个名字只留给下层协议库。

```
waveshare-servo/
  README.md
  docs/
    ST3215_SDK方案.md
  waveshare-st3215/                 # 新的应用 SDK，放在协议库的上一级
    pyproject.toml
    src/waveshare_st3215/
    tests/
  STServo_Python/            # 现有协议库，应用 SDK 引用它，不复制代码
    pyproject.toml
    waveshare_st3215_protocol/
    examples/
    requirements.txt
```

应用代码不调用 `WritePosEx`，也不出现 0–4095 步数。

## 2. 应用 SDK `waveshare-st3215`

微雪英文是 Waveshare，代码和包名都用全名，不用 `WS`。PyPI 包名 `waveshare-st3215`，导入名 `waveshare_st3215`。

```python
from waveshare_st3215 import Waveshare

bus = Waveshare.open()
servo = bus.servo(1)
```

```
waveshare-st3215/
  pyproject.toml
  README.md
  LICENSE
  src/
    waveshare_st3215/
      __init__.py      # 导出 Waveshare
      units.py         # 角度、转速、加速度换算，纯函数
      transport.py     # 打开微雪控制板串口，屏蔽 Windows / macOS 差异
      servo.py         # 应用接口
      protocol.py      # 调用 STServo_Python 里的 waveshare_st3215_protocol
  tests/
    test_units.py
    test_servo_api.py
    test_transport.py
    test_hardware.py   # 本机舵机已连接，默认执行
```

`protocol.py` 写 `from waveshare_st3215_protocol import sms_sts`。开发时用可编辑安装把旁边的 `STServo_Python` 放进环境，不把 `waveshare_st3215_protocol` 拷进 `waveshare_st3215`。

## 3. 协议库 `STServo_Python` 的目录

协议源码现在放在 `stservo-env` 里面，那个虚拟环境是另一台电脑建的，解释器路径已经失效。源码和虚拟环境要分开。`STservo_sdk` 与 `scservo_sdk` 重复，且少了 RTS/DTR 处理，不放进包。

```
STServo_Python/
  pyproject.toml           # 包名 waveshare-st3215-protocol，导入名 waveshare_st3215_protocol（0.1.0 发布时仍是 waveshare_st3215_protocol，0.2.0 起统一）
  requirements.txt         # pyserial
  README.md
  scservo_sdk/             # 从 stservo-env/scservo_sdk 移出
  examples/
    sms_sts/               # 从 stservo-env/sms_sts 移出
    scscl/                 # 从 stservo-env/scscl 移出
```

`stservo-env` 删除。本机需要虚拟环境时在 `STServo_Python/.venv` 重建，并且不提交。示例改为安装 `waveshare-st3215-protocol` 后运行，去掉 `sys.path.append("..")`。

## 4. 应用接口

`Waveshare.open(mode)` 有两种模式，应用方法相同。`mode` 不写时是串口。

```python
from waveshare_st3215 import Waveshare

bus = Waveshare.open()                         # 串口转发，自动找 CP210x
bus = Waveshare.open("COM3")                   # Windows 指定串口
bus = Waveshare.open("/dev/cu.usbserial-xxxx") # macOS 指定串口
bus = Waveshare.open(mode="wifi")              # 连上 ESP32_DEV 后走 TCP 原始包通道
bus = Waveshare.open(mode="wifi", host="192.168.4.1")
servo = bus.servo(1)

servo.move_to(180, speed=90)
servo.wait_until_stopped()
state = servo.read()
servo.stop()
servo.torque(False)
```

串口模式：波特率 115200，打开前把 DTR、RTS 置低。直连 USB-TTL 不走这个入口。

WiFi 模式：电脑连接热点 `ESP32_DEV`，密码 `12345678`。SDK 先读 `http://192.168.4.1/api/info`。`st-bridge-1` 固件返回 `bridge_port`（8888），SDK 用 `TcpPortHandler` 连这个端口，收发和串口完全一样的舵机包，所以所有操作都和串口模式相同，`ping()` 也返回型号 777。

旧固件没有 `/api/info`，SDK 退回下面的网页点动方式。旧固件没有“转到指定角度”的单条指令，只有读状态、力矩、停止、中位，以及 `Position+` / `Position-` 和速度加减。因此 WiFi 的 `move_to` 用闭环完成：先把板子上的速度调到目标附近，再向目标方向点动，读到角度进入误差内后停止。`prepare`、`action`、`sync_move` 固件没有对应接口，WiFi 模式下调用会抛出 `ServoError`。

软件零点和方向两种模式都使用：

- `zero_deg`：应用层 0° 相对舵机内部 0° 的偏移
- `invert`：为真时正方向对调

这两个参数只存在于软件里，不写舵机 EPROM。

## 5. 换算

角度：

```
步数 = 角度 / 360 × 4096
```

范围 0°–360°。2048 步约为 180°。小于 0° 或大于 360° 的输入钳位，不绕回。

转速：

```
步/秒 = 度/秒 × 4096 / 360
```

寄存器单位是步/秒。ST3215 上限约 270°/s，超出钳位。

加速度先按固件常用单位实现：每档 100 步/秒²。真机测试用一次定时位移核对；若和实测不符，只改 `units.py` 的换算，不改应用接口。

读回时按同一公式把步数、步/秒转成度和度/秒。

## 6. Windows 和 macOS

两边都用 pyserial。差异只在 `transport.py`。发布物是一个 `py3-none-any` wheel，不分操作系统。

| 项目 | Windows | macOS |
|---|---|---|
| 端口名 | `COM3` 这类 | `/dev/cu.usbserial-*` 或 `/dev/cu.SLAB_USBtoUART` |
| 自动识别 | 描述中含 CP210x 或 USB Serial | 同样规则，只用 `/dev/cu.*`，不用 `/dev/tty.*` |
| 微雪板波特率 | 115200 | 115200 |
| 打开方式 | 打开前 DTR、RTS 置低 | 相同，避免 ESP32 复位 |

SDK 内不使用 `msvcrt` 或 `termios`。Mac 上若 `ls /dev/cu.*` 看不到新设备，需要安装 Silicon Labs CP210x 驱动。

## 7. 指令覆盖

每条应用操作先有 mock 测试。串口断言发给 `sms_sts` 的参数，WiFi 断言发给 `http://192.168.4.1` 的路径和查询参数。

下表的 WiFi 一列只适用于旧固件。新固件下 WiFi 和串口相同。

| 应用操作 | 串口 | WiFi（旧固件） |
|---|---|---|
| `ping()` | Ping，核对型号 777 | `readID` 里包含该 ID |
| `read()` | 位置、速度、负载、电压、温度、电流、运动标志、力矩 | 解析 `readSTS` 的 Position、Speed、Voltage、Temper、Load、Torque |
| `torque(True/False)` | 写地址 40 | `cmd` 的 Torque / Release |
| `move_to(angle, speed)` | `WritePosEx` | 调速度后点动，到位后 Stop |
| `stop()` | 把目标写成当前角度 | `cmd` 的 Stop |
| `wait_until_stopped()` | 轮询运动标志 | 轮询 `readSTS` 直到位置稳定 |
| `prepare` + `action` | `RegWritePosEx` + `ACTION` | 不支持，抛出 `ServoError` |
| `sync_move` | `SyncWritePosEx` | 不支持，抛出 `ServoError` |

不提供、两种模式都不调用：

- 改 ID、改波特率
- 中位校准、零点偏移
- 改角度限位、死区
- 轮模式、步进模式（会改 EPROM 或连续旋转）

## 8. TDD

单元测试不打开串口。用假的 `sms_sts` 记录调用。先写失败测试，再写实现。

`test_units.py`

- 0°、180°、360° 的步数边界
- 90°/s 对应的步/秒
- 超范围钳位
- `invert` 和 `zero_deg`

`test_servo_api.py`

- `move_to(180, speed=90)` 得到位置 2048，速度为换算后的步/秒
- `torque(False)` 把地址 40 写成 0
- `read()` 把步数和步/秒换回度和度/秒
- `stop()` 用当前角度作为新目标

`test_transport.py`

- Windows 的 `COM*` 与 macOS 的 `/dev/cu.*` 都能被选中
- `Waveshare.open()` 打开时 DTR 和 RTS 为低，波特率 115200
- 导入路径是 `from waveshare_st3215 import Waveshare`

`test_wifi_api.py`：假 HTTP 服务。

- `readSTS` 文本能解析成角度、电压、温度、力矩
- `torque(False)` 请求 Release 对应的 `cmd`
- `move_to` 会按目标方向发出点动，进入误差后发出 Stop
- `prepare`、`sync_move` 抛出 `ServoError`

`test_bridge.py`：本机假 TCP 控制板，覆盖原始包通道的 ping、小端读写、超时、丢弃迟到回包，以及按 `/api/info` 选择通道。

`test_hardware.py` 是真机，串口和 WiFi 原始包通道各跑一遍，已经覆盖 ping、读状态、移动、转速、力矩、停止、预写动作、同步写、`zero_deg`、`invert` 和不存在的 ID。

`test_hardware_wifi.py` 只测旧固件的网页点动。板子是新固件或连不上 `http://192.168.4.1` 时跳过。覆盖 ping、读状态、小角度 `move_to`、`stop`、力矩开关，以及 `prepare` 在 WiFi 模式下被拒绝。行程同样限制在 ±15°，结束时回到原角度。

运行：

```powershell
py -3 -m pytest
```

硬件测试包含在这条命令里。只跑不碰舵机的测试时用：

```powershell
py -3 -m pytest -m "not hardware"
```

## 9. 打包和发布

两个项目各自一个 `pyproject.toml`，都用 setuptools，Python 3.9 及以上。Windows 和 macOS 各出一个 `py3-none-any` wheel，不按系统分别构建。

`STServo_Python` 先成为可安装包：

- PyPI 名称：`waveshare-st3215-protocol`
- 导入名：`waveshare_st3215_protocol`，和现在的示例一致
- 依赖：`pyserial`
- 版本：`0.1.0`

`waveshare-st3215` 依赖这个包，不内置协议源码：

- PyPI 名称：`waveshare-st3215`
- 导入名：`waveshare_st3215`
- 依赖：`pyserial`、`waveshare-st3215-protocol`
- 版本：`0.1.0`
- 描述：通过微雪 Servo Driver with ESP32 按角度和转速控制 ST3215

本机开发用可编辑安装，路径就是上一级里的协议库：

```powershell
py -3 -m pip install -e STServo_Python
py -3 -m pip install -e waveshare-st3215
```

发布时不能写死本机路径。先发 `waveshare-st3215-protocol`，再发 `waveshare-st3215`，这样 PyPI 上的依赖关系才成立。顺序都是 TestPyPI 验证 `from waveshare_st3215 import Waveshare`，然后再发 PyPI。

```powershell
py -3 -m pip install build twine
py -3 -m build
py -3 -m twine upload --repository testpypi dist/*
py -3 -m twine upload dist/*
```

许可证与现有 `waveshare_st3215_protocol` 保持一致。wheel 里不带 COM 口号、虚拟环境或本机路径。

## 10. 实现顺序

1. 整理 `STServo_Python` 目录，并把 `waveshare_st3215_protocol` 做成 `waveshare-st3215-protocol` 包
2. 在上一级建立 `waveshare-st3215`：`units.py` 和 `test_units.py`
3. `protocol.py`、`servo.py` 和 `test_servo_api.py`
4. `transport.py`、`Waveshare.open()` 和 `test_transport.py`
5. `test_hardware.py`，在当前 Windows 上用已连接的 COM3 跑通
6. 两个包分别打包。用安装后的 `waveshare_st3215` 再跑一次测试
7. 先发 `waveshare-st3215-protocol`，再发 `waveshare-st3215`

## 11. 不做的事

- 控制板固件只改转发和调度，不加写 EPROM 的功能
- 不把 USB 波特率改成 1000000
- 不在默认测试里让舵机连续旋转
- 不把直连 USB-TTL 做成 `Waveshare.open()` 的一种模式
- 不把 `waveshare_st3215_protocol` 复制进 `waveshare-st3215`
- 不把 `STservo_sdk` 和 `stservo-env` 放进发布包
- 不用 WiFi 接口改 ID、中位或舵机模式
