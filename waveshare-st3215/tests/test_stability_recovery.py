"""故障恢复和并发：不让舵机运动（S-9 之外），可以不加 --confirm-motion 运行。

S-11 串口和 WiFi 同时连接、S-13 复位后恢复时间、S-14 多线程共用连接、
F-1 WiFi 连接中复位板子、F-6 客户端异常退出、F-7 第二个客户端顶替第一个。
"""

import os
import subprocess
import sys
import threading
import time

import pytest

from conftest import open_bus, pulse_reset
from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Waveshare

pytestmark = [pytest.mark.hardware, pytest.mark.stability]

HOST = os.environ.get("WAVESHARE_HOST", "192.168.4.1")


def open_or_skip(mode):
    try:
        return open_bus(mode)
    except ServoError as exc:
        pytest.skip(f"打不开控制板（{mode}）：{exc}")


def wait_for_ready(mode, timeout):
    """反复尝试打开并 ping，返回成功用时（秒），超时返回 None。"""
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        try:
            bus = open_bus(mode)
        except ServoError:
            time.sleep(0.3)
            continue
        try:
            bus.servo(1).ping()
            return time.monotonic() - started
        except ServoError:
            time.sleep(0.3)
        finally:
            bus.close()
    return None


# S-11 串口和 WiFi 同时连接，交替发请求 500 次，每个请求拿到自己的回包
def test_s11_serial_and_wifi_alternating(recorder):
    serial_bus = open_or_skip("serial")
    wifi_bus = open_or_skip("wifi")
    try:
        angle = serial_bus.servo(1).read().angle_deg
        wrong = []
        for i in range(500):
            bus = serial_bus if i % 2 == 0 else wifi_bus
            state = recorder.call(bus.servo(1).read)
            if state is not None and abs(state.angle_deg - angle) > 1.0:
                wrong.append((i, round(state.angle_deg, 1), round(angle, 1)))
        assert not wrong, f"{len(wrong)} 次读到的角度和别的连接对不上，例如 {wrong[:3]}"
        assert len(recorder.failures) <= 1, recorder.describe()
    finally:
        serial_bus.close()
        wifi_bus.close()


# S-13 复位后从发起连接到第一次成功读取。串口 ≤ 3 秒，WiFi 要重新加入局域网，放宽到 40 秒
@pytest.mark.parametrize("mode,limit", [("serial", 3.0), ("wifi", 40.0)])
def test_s13_recovery_time_after_reset(mode, limit, recorder):
    open_or_skip("serial").close()  # 复位脉冲要用串口
    pulse_reset()
    elapsed = wait_for_ready(mode, timeout=limit + 20)
    assert elapsed is not None, f"复位后 {limit + 20} 秒内没有恢复（{mode}）"
    print(f"\n{mode}：复位后 {elapsed:.1f} 秒恢复")
    assert elapsed <= limit, f"{mode} 复位后 {elapsed:.1f} 秒才恢复，门槛 {limit} 秒"


# S-14 多线程共用一个连接（加了锁），每个线程读到的值都合理且一致
@pytest.mark.parametrize("mode", ["serial", "wifi"])
def test_s14_threads_share_a_hardware_connection(mode):
    bus = open_or_skip(mode)
    errors, angles = [], []

    def worker():
        servo = bus.servo(1)
        for _ in range(40):
            try:
                angles.append(servo.read().angle_deg)
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

    try:
        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        bus.close()
    assert len(errors) <= (1 if mode == "wifi" else 0), errors[:3]
    assert angles and max(angles) - min(angles) < 1.5, f"角度不一致：{min(angles):.1f} 到 {max(angles):.1f}"


# F-1 WiFi 连接着的时候复位板子：期间请求报 ServoError，之后重新连接恢复
def test_f1_wifi_connection_survives_a_board_reset():
    open_or_skip("serial").close()
    bus = open_or_skip("wifi")
    try:
        assert bus.servo(1).ping() == 777
        pulse_reset()
        saw_error = False
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                bus.servo(1).ping()
                time.sleep(0.3)
            except ServoError:
                saw_error = True
                break
        assert saw_error, "复位后请求仍然成功，说明板子没有复位"
    finally:
        bus.close()
    assert wait_for_ready("wifi", timeout=60) is not None, "复位后 60 秒内没有重新连上"


# F-6 客户端异常退出（不 close）后，新连接能建立
def test_f6_client_killed_without_close():
    open_or_skip("wifi").close()
    code = f"""
import os, socket
s = socket.create_connection(({HOST!r}, 8888), timeout=3)
s.sendall(bytes([0xFF, 0xFF, 0x01, 0x02, 0x01, 0xFB]))
os._exit(0)
"""
    for _ in range(5):
        subprocess.run([sys.executable, "-c", code], check=True, timeout=10)
    bus = open_or_skip("wifi")
    try:
        assert bus.servo(1).ping() == 777
    finally:
        bus.close()


# F-7 同时只允许一个连接：第二个客户端连上后，第一个被顶掉，第二个正常工作
def test_f7_second_client_replaces_the_first():
    first = open_or_skip("wifi")
    try:
        assert first.servo(1).ping() == 777
        second = open_or_skip("wifi")
        try:
            assert second.servo(1).ping() == 777
            time.sleep(0.2)
            with pytest.raises(ServoError):
                first.servo(1).ping()
        finally:
            second.close()
    finally:
        first.close()
