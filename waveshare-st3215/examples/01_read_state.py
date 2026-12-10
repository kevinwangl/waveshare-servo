"""读舵机 1 的状态。不会让舵机转动。

用法：python 01_read_state.py [串口]      不写串口就自动查找
"""
import sys

from waveshare_st3215 import Waveshare

port = sys.argv[1] if len(sys.argv) > 1 else None

with Waveshare.open(port) as bus:
    servo = bus.servo(1)
    print("型号", servo.ping())  # ST3215 是 777
    state = servo.read()
    print(f"角度 {state.angle_deg:.1f}°  电压 {state.voltage} V  温度 {state.temperature} ℃")
    print(f"移动中 {state.moving}  力矩 {state.torque}  负载 {state.load}  电流 {state.current}")
