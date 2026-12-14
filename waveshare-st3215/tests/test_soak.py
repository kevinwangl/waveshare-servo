"""L3 长稳：小时级运行。用 pytest -m soak 运行，时长用 WAVESHARE_SOAK_MINUTES 设置（默认 60）。

L-1：10 Hz 只读轮询，同时监控板子的运行时长、堆内存、掉线次数（L-4）。
L-2：低幅往复运动，限制占空比，监控温度和电压。需要 --confirm-motion。
延迟只记录，不作通过条件。
"""

import json
import os
import socket
import statistics
import time

import pytest

from conftest import Safety, sustained_max, swing_target
from waveshare_st3215.servo import Waveshare
from waveshare_st3215.wifi import http_get

pytestmark = [pytest.mark.hardware, pytest.mark.soak]

MINUTES = float(os.environ.get("WAVESHARE_SOAK_MINUTES", "60"))


def board_info():
    host = os.environ.get("WAVESHARE_HOST", "192.168.4.1")
    ip = socket.getaddrinfo(host, 80, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    return json.loads(http_get(ip, "api/info", timeout=5))


def median_of(rows, start, end):
    values = [row[2] for row in rows if row[1] and start <= row[0] < end]
    return statistics.median(values) if values else float("nan")


# L-1 + L-4：1 小时只读轮询（WiFi），同时监控板子
def test_l1_readonly_polling_with_board_monitoring(recorder):
    host = os.environ.get("WAVESHARE_HOST", "192.168.4.1")
    bus = Waveshare.open(mode="wifi", host=host)
    servo = bus.servo(1)
    first_info = board_info()
    infos = [(time.time(), first_info)]
    started = time.time()
    end = started + MINUTES * 60
    next_info = started + 30
    try:
        while time.time() < end:
            tick = time.monotonic()
            recorder.call(servo.read)
            if time.time() >= next_info:
                next_info += 30
                try:
                    infos.append((time.time(), board_info()))
                except Exception as exc:  # noqa: BLE001
                    infos.append((time.time(), {"error": repr(exc)}))
            time.sleep(max(0.0, 0.1 - (time.monotonic() - tick)))
    finally:
        bus.close()

    good = [i for _, i in infos if "error" not in i]
    last = good[-1]
    print(f"\\n监控 {len(infos)} 次，成功 {len(good)} 次")
    print(f"运行时长 {first_info['uptime_s']} -> {last['uptime_s']} 秒；"
          f"掉线 {first_info['sta_disconnects']} -> {last['sta_disconnects']}；"
          f"可用堆 {first_info['free_heap']} -> {last['free_heap']}；"
          f"最小可用堆 {last['min_free_heap']}；信号 {last['rssi']} dBm")
    window = min(600.0, (end - started) / 6)
    print(f"延迟中位数 前 {window:.0f} 秒 {median_of(recorder.rows, started, started + window):.1f} ms，"
          f"后 {window:.0f} 秒 {median_of(recorder.rows, end - window, end + 1):.1f} ms（只记录）")

    uptimes = [i["uptime_s"] for i in good]
    assert uptimes == sorted(uptimes), f"运行时长倒退，板子重启过：{uptimes}"
    assert last["sta_disconnects"] == first_info["sta_disconnects"], "局域网掉线过"
    assert last["free_heap"] >= first_info["free_heap"] * 0.95, "可用堆内存下降超过 5%"
    assert len(good) >= len(infos) * 0.99, f"板子诊断接口有 {len(infos) - len(good)} 次访问失败"
    assert recorder.success_rate >= 0.999, recorder.describe()


# L-2：1 小时低幅往复运动，每 5 秒一个往返，占空比约 30%
@pytest.mark.parametrize("mode", ["serial"])
def test_l2_low_amplitude_swing(mode, motion_allowed, recorder):
    from conftest import open_bus

    bus = open_bus(mode)
    servo = bus.servo(1)
    start = servo.read().angle_deg
    target = swing_target(start, 10)
    safety = Safety(servo)
    temperatures, voltages, wrong = [], [], []
    end = time.time() + MINUTES * 60
    try:
        while time.time() < end:
            cycle = time.monotonic()
            for goal in (target, start):
                ok = recorder.call(lambda: servo.move_to(goal, speed=30)) is None and recorder.rows[-1][1]
                safety.note(ok)
                position = recorder.call(lambda: (servo.wait_until_stopped(5), servo.read().angle_deg)[1])
                if position is not None and abs(position - goal) >= 3.0:
                    wrong.append((round(goal, 1), round(position, 1)))
            state = safety.check()
            if state:
                temperatures.append(state.temperature)
                voltages.append(state.voltage)
            time.sleep(max(0.0, 5.0 - (time.monotonic() - cycle)))
    finally:
        try:
            servo.torque(True)
            servo.move_to(start, speed=40)
            servo.wait_until_stopped(10)
        finally:
            bus.close()
    print(f"\\n温度 {min(temperatures)} 到 {max(temperatures)} ℃；电压 {min(voltages)} 到 {max(voltages)} V")
    assert not wrong, f"{len(wrong)} 次位置不对，例如 {wrong[:3]}"
    assert recorder.success_rate >= 0.999, recorder.describe()
    # 单次读数可能跳变，看连续 3 次都达到的温度。
    assert sustained_max(temperatures) < 55
    assert max(voltages) - min(voltages) < 0.5, "电压波动超过 0.5 V"
