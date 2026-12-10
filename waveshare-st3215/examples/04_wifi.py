"""通过 WiFi 读舵机 1 的状态。不会让舵机转动。

用法：python 04_wifi.py                    连板子热点 ESP32_DEV（192.168.4.1）
      python 04_wifi.py st-bridge.local    连局域网里的板子
"""
import sys

from waveshare_st3215 import Waveshare

host = sys.argv[1] if len(sys.argv) > 1 else "192.168.4.1"

with Waveshare.open(mode="wifi", host=host) as bus:
    servo = bus.servo(1)
    print("型号", servo.ping())
    print(f"角度 {servo.read().angle_deg:.1f}°")
