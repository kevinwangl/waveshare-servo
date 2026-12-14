import os

import pytest

from metrics import Recorder
from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Waveshare


def pytest_addoption(parser):
    parser.addoption(
        "--confirm-motion",
        action="store_true",
        help="确认舵机周围没有障碍物，允许稳定性测试让舵机运动",
    )


@pytest.fixture
def motion_allowed(request):
    if not request.config.getoption("--confirm-motion"):
        pytest.skip("会让舵机运动，确认安全后加 --confirm-motion 运行")


@pytest.fixture
def recorder(request):
    """每个测试一个记录器，结束时把指标打印出来并存成 CSV。"""
    rec = Recorder(request.node.name)
    yield rec
    if rec.total:
        print("\n" + rec.describe())
        print("报告：", rec.save())


def stability_modes():
    """要测的连接方式。默认串口和 WiFi 都测，环境变量 WAVESHARE_MODES=serial 可只测一种。"""
    return [m for m in os.environ.get("WAVESHARE_MODES", "serial,wifi").split(",") if m]


def open_bus(mode):
    if mode == "serial":
        return Waveshare.open(os.environ.get("WAVESHARE_PORT"))
    return Waveshare.open(mode="wifi", host=os.environ.get("WAVESHARE_HOST", "192.168.4.1"))


@pytest.fixture(params=stability_modes())
def mode(request):
    return request.param


@pytest.fixture
def bus(mode):
    try:
        opened = open_bus(mode)
    except ServoError as exc:
        pytest.skip(f"打不开控制板（{mode}）：{exc}")
    yield opened
    opened.close()



def rounds(count):
    """按环境变量 WAVESHARE_ROUNDS_SCALE 缩放重复次数（默认 1，调试时可以设 0.1）。"""
    return max(1, int(count * float(os.environ.get("WAVESHARE_ROUNDS_SCALE", "1"))))


# 安全约束，见 docs/测试方案.md 第 7 节
MIN_ANGLE, MAX_ANGLE = 15.0, 345.0
MAX_TEMPERATURE_C = 55
VOLTAGE_RANGE_V = (9.0, 14.5)
MAX_CONSECUTIVE_ERRORS = 5
# 舵机转动时温度读数会偶尔跳变（实测转动 30 秒里有 9 次跳到 42 到 60 ℃，测试中见过 150 ℃），
# 连续这么多次超限才算真的过热。
OVERHEAT_READINGS = 3


def sustained_max(values, count=OVERHEAT_READINGS):
    """连续 count 次读数都达到的最高值，单次跳变不算。读数不够 count 次时返回其中最小值。"""
    if len(values) < count:
        return min(values) if values else None
    return max(min(values[i : i + count]) for i in range(len(values) - count + 1))


def clamp_target(angle):
    return min(MAX_ANGLE, max(MIN_ANGLE, angle))


def swing_target(start, delta):
    """从起点往行程里面的方向偏 delta 度，避开 0° 和 360° 附近。"""
    return clamp_target(start + delta if start + delta <= MAX_ANGLE else start - delta)


class Safety:
    """中止条件：温度过高、电压异常、连续出错。任何一条成立就立刻让测试失败并收尾。"""

    def __init__(self, servo):
        self.servo = servo
        self.consecutive_errors = 0
        self.hot_readings = 0

    def note(self, ok):
        self.consecutive_errors = 0 if ok else self.consecutive_errors + 1
        if self.consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            pytest.fail(f"连续 {MAX_CONSECUTIVE_ERRORS} 次出错，中止测试")

    def check(self):
        try:
            state = self.servo.read()
        except Exception:  # noqa: BLE001 读不到状态由各用例自己的统计处理
            return None
        self.hot_readings = self.hot_readings + 1 if state.temperature >= MAX_TEMPERATURE_C else 0
        if self.hot_readings >= OVERHEAT_READINGS:
            pytest.fail(
                f"舵机温度连续 {OVERHEAT_READINGS} 次达到中止条件 {MAX_TEMPERATURE_C} ℃（最近一次 {state.temperature} ℃）"
            )
        if not VOLTAGE_RANGE_V[0] <= state.voltage <= VOLTAGE_RANGE_V[1]:
            pytest.fail(f"电压 {state.voltage} V 超出 {VOLTAGE_RANGE_V}，中止测试")
        return state


@pytest.fixture
def parked(bus, motion_allowed):
    """运动类用例用。结束时不管成败，都让舵机回到起始位置并打开力矩。"""
    servo = bus.servo(1)
    start = servo.read().angle_deg
    safety = Safety(servo)
    yield servo, start, safety
    try:
        servo.torque(True)
        servo.move_to(clamp_target(start) if MIN_ANGLE <= start <= MAX_ANGLE else 180.0, speed=40)
        servo.wait_until_stopped(timeout=10)
    except Exception:  # noqa: BLE001
        try:
            servo.stop()
        except Exception:  # noqa: BLE001
            pass


def pulse_reset(port=None):
    """通过 USB 串口的 RTS 给 ESP32 一个复位脉冲（GPIO0 保持高，正常启动）。"""
    import time

    import serial

    from waveshare_st3215.transport import find_port

    with serial.Serial(port or os.environ.get("WAVESHARE_PORT") or find_port(), 115200, timeout=0) as port_handle:
        port_handle.dtr = False
        port_handle.rts = True
        time.sleep(0.15)
        port_handle.rts = False
        time.sleep(0.2)
