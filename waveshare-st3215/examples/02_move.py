"""让舵机 1 在当前位置附近来回转 20°，然后回到原位。

舵机会动，运行前确认周围没有东西挡着。
用法：python 02_move.py [串口]
"""
import sys

from waveshare_st3215 import Waveshare

port = sys.argv[1] if len(sys.argv) > 1 else None

with Waveshare.open(port) as bus:
    servo = bus.servo(1)
    start = servo.read().angle_deg
    # 往行程里面的方向转，避开 0° 和 360° 附近。
    target = start + 20 if start + 20 <= 345 else start - 20

    servo.move_to(target, speed=60)  # 速度单位：度/秒
    servo.wait_until_stopped(timeout=5)
    print(f"{start:.1f}° -> {servo.read().angle_deg:.1f}°")

    servo.move_to(start, speed=60)
    servo.wait_until_stopped(timeout=5)
    print(f"回到 {servo.read().angle_deg:.1f}°")
