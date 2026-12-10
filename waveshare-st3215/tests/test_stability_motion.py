"""L2 运动类稳定性：会让舵机运动，必须加 --confirm-motion 才会运行。

运行：pytest -m stability --confirm-motion waveshare-st3215/tests/test_stability_motion.py
调试时用 WAVESHARE_ROUNDS_SCALE=0.05 缩短次数。
所有运动都在 15° 到 345° 之间，幅度不超过 30°，速度不超过 60°/秒。
"""

import math
import os
import random
import time

import pytest

from conftest import rounds, swing_target
from waveshare_st3215.protocol import ServoError

pytestmark = [pytest.mark.hardware, pytest.mark.stability]

TOLERANCE_DEG = 3.0


def allowed_failures(mode):
    # WiFi 允许 1 次可重试的超时，串口不允许
    return 1 if mode == "wifi" else 0


def settle(servo, timeout=6):
    servo.wait_until_stopped(timeout=timeout)
    return servo.read().angle_deg


def finish(recorder, mode, wrong):
    assert not wrong, f"{len(wrong)} 次位置不对，例如 {wrong[:3]}"
    assert len(recorder.failures) <= allowed_failures(mode), recorder.describe() + f"；错误：{recorder.failures[:2]}"


def go_and_check(recorder, safety, servo, target, speed, wrong, wait=6):
    """转到 target 并检查到位。每个动作的耗时和成败都记入 recorder。"""
    ok = recorder.call(lambda: servo.move_to(target, speed=speed)) is None and recorder.rows[-1][1]
    safety.note(ok)
    if not ok:
        return
    position = recorder.call(settle, servo, wait)
    safety.note(position is not None)
    if position is not None and abs(position - target) >= TOLERANCE_DEG:
        wrong.append((round(target, 1), round(position, 1)))


# S-4 往复运动 ±20°，30°/秒，200 个来回
def test_s4_swing_200_rounds(parked, mode, recorder):
    servo, start, safety = parked
    target = swing_target(start, 20)
    wrong = []
    for i in range(rounds(200)):
        go_and_check(recorder, safety, servo, target, 30, wrong)
        go_and_check(recorder, safety, servo, start, 30, wrong)
        if i % 20 == 0:
            safety.check()
    finish(recorder, mode, wrong)


# S-5 高频 move_to，20 Hz，持续 30 秒，最后位置正确
def test_s5_high_rate_commands(parked, mode, recorder):
    servo, start, safety = parked
    end = time.monotonic() + 30 * float(os.environ.get("WAVESHARE_ROUNDS_SCALE", "1"))
    n = 0
    last = start
    while time.monotonic() < end:
        tick = time.monotonic()
        last = swing_target(start, 10 * math.sin(n / 10.0) + 12)
        ok = recorder.call(lambda: servo.move_to(last, speed=60)) is None and recorder.rows[-1][1]
        safety.note(ok)
        n += 1
        time.sleep(max(0.0, 0.05 - (time.monotonic() - tick)))
    position = settle(servo)
    wrong = [] if abs(position - last) < TOLERANCE_DEG else [(round(last, 1), round(position, 1))]
    finish(recorder, mode, wrong)


# S-6 prepare + action 重复 200 次
def test_s6_prepare_action(parked, mode, recorder):
    servo, start, safety = parked
    target = swing_target(start, 10)
    wrong = []
    for i in range(rounds(200)):
        goal = target if i % 2 == 0 else start
        ok = recorder.call(lambda: servo.prepare(goal, speed=60)) is None and recorder.rows[-1][1]
        safety.note(ok)
        if not ok:
            continue
        # action 是广播，要通过 Waveshare 对象调用；这里从 servo 取到同一个驱动
        recorder.call(lambda: servo._driver.RegAction())
        time.sleep(0.02)
        position = recorder.call(settle, servo)
        if position is not None and abs(position - goal) >= TOLERANCE_DEG:
            wrong.append((round(goal, 1), round(position, 1)))
        if i % 25 == 0:
            safety.check()
    finish(recorder, mode, wrong)


# S-7 sync_move 重复 200 次
def test_s7_sync_move(parked, bus, mode, recorder):
    servo, start, safety = parked
    target = swing_target(start, 10)
    wrong = []
    for i in range(rounds(200)):
        goal = target if i % 2 == 0 else start
        ok = recorder.call(lambda: bus.sync_move({1: goal}, speed=60)) is None and recorder.rows[-1][1]
        safety.note(ok)
        if not ok:
            continue
        position = recorder.call(settle, servo)
        if position is not None and abs(position - goal) >= TOLERANCE_DEG:
            wrong.append((round(goal, 1), round(position, 1)))
        if i % 25 == 0:
            safety.check()
    finish(recorder, mode, wrong)


# S-8 运动中随机时刻 stop，100 次，每次都停在目标之前
def test_s8_stop_midway(parked, mode, recorder):
    servo, start, safety = parked
    target = swing_target(start, 30)
    rng = random.Random(8)
    wrong = []
    for i in range(rounds(100)):
        ok = recorder.call(lambda: servo.move_to(target, speed=30)) is None and recorder.rows[-1][1]
        safety.note(ok)
        if not ok:
            continue
        time.sleep(rng.uniform(0.15, 0.5))  # 30°/秒走 30° 要 1 秒以上，这个时刻一定还在路上
        recorder.call(servo.stop)
        position = recorder.call(settle, servo)
        if position is not None and abs(position - target) < TOLERANCE_DEG:
            wrong.append(("没有停在目标之前", round(position, 1)))
        recorder.call(lambda: servo.move_to(start, speed=60))
        recorder.call(settle, servo)
        if i % 20 == 0:
            safety.check()
    finish(recorder, mode, wrong)


# S-9 力矩开关 200 次，读回的状态要和设置一致
def test_s9_torque_toggle(parked, mode, recorder):
    servo, start, safety = parked
    wrong = []
    for i in range(rounds(200)):
        want = i % 2 == 1
        recorder.call(servo.torque, want)
        state = recorder.call(servo.read)
        if state is not None and state.torque != want:
            wrong.append((want, state.torque))
    servo.torque(True)
    finish(recorder, mode, wrong)


# S-10 15° 到 345° 之间随机目标，100 次，每次到位误差 < 3°
def test_s10_random_targets(parked, mode, recorder):
    servo, start, safety = parked
    rng = random.Random(10)
    wrong = []
    for i in range(rounds(100)):
        target = swing_target(start, rng.choice([-1, 1]) * rng.uniform(5, 30))
        go_and_check(recorder, safety, servo, target, 60, wrong)
        if i % 20 == 0:
            safety.check()
    finish(recorder, mode, wrong)
