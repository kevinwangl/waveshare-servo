"""多个舵机同时动：先登记目标，再广播一次 action。

只演示 ID 1、2，请按实际接的舵机修改 IDS。舵机会动。
用法：python 03_multi_servo.py [串口]
"""
import sys

from waveshare_st3215 import Waveshare

IDS = [1, 2]
port = sys.argv[1] if len(sys.argv) > 1 else None

with Waveshare.open(port) as bus:
    start = {i: bus.servo(i).read().angle_deg for i in IDS}
    targets = {i: start[i] + 15 if start[i] + 15 <= 345 else start[i] - 15 for i in IDS}

    for i in IDS:
        bus.servo(i).prepare(targets[i], speed=60)  # 登记，暂不动
    bus.action()                                    # 同时开始

    for i in IDS:
        bus.servo(i).wait_until_stopped(timeout=5)

    # 另一种写法：一次写多个，同一速度。这里让它们回到原位。
    bus.sync_move(start, speed=60)
    for i in IDS:
        bus.servo(i).wait_until_stopped(timeout=5)
