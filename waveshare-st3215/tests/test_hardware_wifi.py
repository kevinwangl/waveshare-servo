import os
import time

import pytest

from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Waveshare
from waveshare_st3215.wifi import HOST as DEFAULT_HOST, http_get

HOST = os.environ.get("WAVESHARE_HOST", DEFAULT_HOST)

pytestmark = pytest.mark.hardware


def shift(angle, delta):
    higher = angle + delta
    lower = angle - delta
    if 15 <= higher <= 345:
        return higher
    if 15 <= lower <= 345:
        return lower
    raise AssertionError(f"当前位置 {angle}° 附近没有安全行程")


@pytest.fixture(scope="module")
def wifi_bus():
    from waveshare_st3215.bridge import board_info

    try:
        if board_info(HOST) is not None:
            pytest.skip("新固件走 WiFi 原始包通道，由 test_hardware.py 覆盖；这里只测旧固件的网页点动")
    except OSError:
        pass
    bus = None
    driver = None
    servo = None
    original = None
    last_error = None
    for _ in range(6):
        try:
            http_get(HOST, "readID", timeout=1.5)
            bus = Waveshare.open(mode="wifi", host=HOST)
            driver = bus._driver
            servo = bus.servo(1)
            driver.command(1, 15)
            original = servo.read().angle_deg
            break
        except Exception as exc:
            last_error = exc
            if bus is not None:
                bus.close()
                bus = None
            time.sleep(1)
    else:
        pytest.skip(f"连不上 WiFi 控制板: {last_error}")
    yield bus
    try:
        servo.torque(True)
    finally:
        try:
            driver.command(1, 14)
        finally:
            bus.close()


def test_wifi_ping_and_status(wifi_bus):
    servo = wifi_bus.servo(1)
    assert servo.ping() == 1
    state = servo.read()
    assert 9 <= state.voltage <= 14.5
    assert 0 <= state.temperature <= 60
    assert isinstance(state.load, int)
    assert state.torque is True


def test_wifi_read_torque_and_blocked_move(wifi_bus):
    servo = wifi_bus.servo(1)
    state = servo.read()
    assert 0 <= state.angle_deg <= 360
    assert 9 <= state.voltage <= 14.5
    servo.torque(False)
    assert servo.read().torque is False
    servo.torque(True)
    assert servo.read().torque is True
    with pytest.raises(ServoError):
        servo.move_to(shift(state.angle_deg, 15), speed=15)


def test_wifi_prepare_is_rejected(wifi_bus):
    with pytest.raises(ServoError):
        wifi_bus.servo(1).prepare(20, speed=15)
