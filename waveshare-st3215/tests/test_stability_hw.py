"""L2 硬件稳定性：重复执行，统计成功率和延迟，和 thresholds.py 里的门槛比较。

运行：pytest -m stability waveshare-st3215/tests/test_stability_hw.py
只测一种连接：WAVESHARE_MODES=serial 或 WAVESHARE_MODES=wifi
WiFi 地址：WAVESHARE_HOST（默认 192.168.4.1，板子在局域网里用 st-bridge.local）
这些用例只读，不会让舵机运动。
"""

import os
import time

import pytest

from conftest import stability_modes
from thresholds import LIMITS, SANE
from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Waveshare

pytestmark = [pytest.mark.hardware, pytest.mark.stability]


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


def check_limits(recorder, mode, keys):
    limit = LIMITS[mode]
    s = recorder.summary()
    problems = []
    if "success_rate" in keys and s["success_rate"] < limit["success_rate"]:
        problems.append(f"成功率 {s['success_rate']:.4f} < {limit['success_rate']}")
    if "ping_median_ms" in keys and "ping_median_ms" in limit and s["median_ms"] > limit["ping_median_ms"]:
        problems.append(f"中位数 {s['median_ms']:.1f} ms > {limit['ping_median_ms']}")
    if "ping_p99_ms" in keys and s["p99_ms"] > limit["ping_p99_ms"]:
        problems.append(f"p99 {s['p99_ms']:.1f} ms > {limit['ping_p99_ms']}")
    if "ping_max_ms" in keys and "ping_max_ms" in limit and s["max_ms"] > limit["ping_max_ms"]:
        problems.append(f"最大 {s['max_ms']:.1f} ms > {limit['ping_max_ms']}")
    assert not problems, recorder.describe() + "；" + "；".join(problems)


# S-1 连续 ping 1000 次
def test_s1_ping_1000_times(bus, mode, recorder):
    servo = bus.servo(1)
    for _ in range(1000):
        recorder.call(servo.ping)
    # 延迟中位数和 p99 受办公室网络影响波动很大，只记录在报告里，不作为通过条件。
    check_limits(recorder, mode, {"success_rate", "ping_max_ms"})


# S-2 连续 read() 500 次，每次的值都要合理
def test_s2_read_500_times(bus, mode, recorder):
    servo = bus.servo(1)
    insane = []
    for _ in range(500):
        state = recorder.call(servo.read)
        if state is None:
            continue
        if not (SANE["angle_deg"][0] <= state.angle_deg <= SANE["angle_deg"][1]):
            insane.append(("angle", state.angle_deg))
        if not (SANE["voltage"][0] <= state.voltage <= SANE["voltage"][1]):
            insane.append(("voltage", state.voltage))
        if not (SANE["temperature"][0] <= state.temperature <= SANE["temperature"][1]):
            insane.append(("temperature", state.temperature))
    assert not insane, f"有 {len(insane)} 次读到不合理的值，例如 {insane[:3]}"
    check_limits(recorder, mode, {"success_rate"})


# S-3 打开、读一次、关闭，重复 100 次；每次首次读取都要成功，串口还不能让板子复位
def test_s3_open_close_100_times(mode, recorder):
    limit_ms = LIMITS[mode]["first_ping_after_open_ms"]
    slow = []
    for _ in range(100):
        started = time.perf_counter()
        try:
            opened = open_bus(mode)
        except ServoError as exc:
            recorder.rows.append((time.time(), False, 0.0, repr(exc)[:80]))
            continue
        try:
            recorder.call(opened.servo(1).ping)
            elapsed = (time.perf_counter() - started) * 1000
            if elapsed > limit_ms:
                slow.append(round(elapsed))
        finally:
            opened.close()
        time.sleep(0.05)
    assert recorder.success_rate == 1.0, recorder.describe()
    assert not slow, f"{len(slow)} 次从打开到首次读取超过 {limit_ms} ms：{slow[:5]}"
