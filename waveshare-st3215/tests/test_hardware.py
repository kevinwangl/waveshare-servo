import os
import time

import pytest

from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Waveshare

pytestmark = pytest.mark.hardware


def shift(angle, delta):
    higher = angle + delta
    lower = angle - delta
    if 15 <= higher <= 345:
        return higher
    if 15 <= lower <= 345:
        return lower
    raise AssertionError(f"当前位置 {angle}° 附近没有安全行程")


def near(actual, expected, tolerance=3):
    assert abs(actual - expected) < tolerance, f"实际 {actual}°，期望 {expected}°"


def open_bus(mode):
    if mode == "serial":
        return Waveshare.open()
    from waveshare_st3215.bridge import TcpPortHandler

    # 电脑连着板子热点时用默认地址；板子在局域网里就设 WAVESHARE_HOST=st-bridge.local。
    opened = Waveshare.open(mode="wifi", host=os.environ.get("WAVESHARE_HOST", "192.168.4.1"))
    if not isinstance(opened._port, TcpPortHandler):
        opened.close()
        pytest.skip("控制板是旧固件，没有 WiFi 原始包通道")
    return opened


# 新固件下串口和 WiFi 原始包通道功能一样，同一套测试各跑一遍。
@pytest.fixture(scope="module", params=["serial", "wifi"])
def bus(request):
    try:
        opened = open_bus(request.param)
    except pytest.skip.Exception:
        raise
    except Exception as exc:
        pytest.skip(f"打不开微雪控制板（{request.param}）: {exc}")
    servo = opened.servo(1)
    try:
        original = servo.read().angle_deg
    except Exception:
        opened.close()
        raise
    yield opened
    try:
        servo.move_to(original, speed=40)
        servo.wait_until_stopped(timeout=8)
        servo.torque(True)
    finally:
        opened.close()


def test_ping_and_settled_status(bus):
    servo = bus.servo(1)
    assert servo.ping() == 777
    state = servo.read()
    assert 9 <= state.voltage <= 14.5
    assert 0 <= state.temperature <= 60
    assert state.moving is False
    assert state.torque is True
    assert abs(state.speed_dps) < 20
    assert isinstance(state.load, int)
    assert isinstance(state.current, int)


def test_move_to_relative_angle(bus):
    servo = bus.servo(1)
    start = servo.read().angle_deg
    target = shift(start, 15)
    servo.move_to(target, speed=30)
    servo.wait_until_stopped(timeout=5)
    near(servo.read().angle_deg, target)


def test_speed_for_thirty_degrees(bus):
    servo = bus.servo(1)
    start = servo.read().angle_deg
    target = shift(start, 30)
    started = time.monotonic()
    servo.move_to(target, speed=30)
    saw_motion = False
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = servo.read()
        if state.moving or abs(state.speed_dps) > 5:
            saw_motion = True
        if not state.moving and abs(state.angle_deg - target) < 3:
            break
        time.sleep(0.05)
    else:
        pytest.fail("30° 位移没有在 5 秒内完成")
    elapsed = time.monotonic() - started
    assert saw_motion
    assert 0.4 <= elapsed <= 2.5
    near(servo.read().angle_deg, target)


def test_torque_off_and_on(bus):
    servo = bus.servo(1)
    servo.torque(False)
    assert servo.read().torque is False
    servo.torque(True)
    assert servo.read().torque is True


def test_stop_before_reaching_the_goal(bus):
    servo = bus.servo(1)
    start = servo.read().angle_deg
    target = shift(start, 50)
    servo.move_to(target, speed=20)
    departed = False
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        if abs(servo.read().angle_deg - start) > 4:
            departed = True
            break
        time.sleep(0.05)
    servo.stop()
    servo.wait_until_stopped(timeout=3)
    stopped = servo.read().angle_deg
    assert departed
    assert abs(stopped - start) > 3
    assert abs(stopped - target) > 8


def test_prepare_does_not_move_until_action(bus):
    servo = bus.servo(1)
    start = servo.read().angle_deg
    target = shift(start, 12)
    servo.prepare(target, speed=30)
    time.sleep(0.4)
    near(servo.read().angle_deg, start)
    servo.action()
    servo.wait_until_stopped(timeout=5)
    near(servo.read().angle_deg, target)


def test_sync_move_one_servo(bus):
    servo = bus.servo(1)
    start = servo.read().angle_deg
    target = shift(start, 12)
    bus.sync_move({1: target}, speed=30)
    servo.wait_until_stopped(timeout=5)
    near(servo.read().angle_deg, target)


def test_zero_deg_shifts_the_physical_angle(bus):
    physical = bus.servo(1).read().angle_deg
    target = shift(physical, 10)
    framed = bus.servo(1, zero_deg=10)
    framed.move_to(target - 10, speed=30)
    framed.wait_until_stopped(timeout=5)
    near(bus.servo(1).read().angle_deg, target)


def test_invert_reverses_the_commanded_direction(bus):
    physical = bus.servo(1).read().angle_deg
    target = shift(physical, 10)
    commanded = (360 - target) % 360
    inverted = bus.servo(1, invert=True)
    inverted.move_to(commanded, speed=30)
    inverted.wait_until_stopped(timeout=5)
    near(bus.servo(1).read().angle_deg, target)


def test_missing_servo_reports_a_communication_error(bus):
    missing = bus.servo(250)
    with pytest.raises(ServoError):
        missing.ping()
