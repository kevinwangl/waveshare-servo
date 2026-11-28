#!/usr/bin/env python
"""通过微雪 Servo Driver with ESP32 的串口转发，读取 ST3215。不会写位置。

控制板网页里要先打开 Serial Forwarding。USB 侧波特率是 115200，
板子再以 1000000 转发给舵机。打开串口时不能拉高 DTR/RTS，否则 ESP32 会复位，
转发被关掉。

用法:
    py -3 test_servo.py
    py -3 test_servo.py COM3
"""

import sys
from pathlib import Path

import serial

SDK_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SDK_ROOT))

from scservo_sdk import (  # noqa: E402
    COMM_SUCCESS,
    PortHandler,
    SMS_STS_PRESENT_TEMPERATURE,
    SMS_STS_PRESENT_VOLTAGE,
    sms_sts,
)

DEFAULT_PORT = "COM3"
USB_BAUDRATE = 115_200
SERVO_ID = 1


def open_without_reset(port_name):
    port = PortHandler(port_name)
    port.baudrate = USB_BAUDRATE
    opened = serial.Serial()
    opened.port = port_name
    opened.baudrate = USB_BAUDRATE
    opened.bytesize = serial.EIGHTBITS
    opened.timeout = 0
    opened.dtr = False
    opened.rts = False
    opened.open()
    opened.dtr = False
    opened.rts = False
    port.ser = opened
    port.is_open = True
    port.tx_time_per_byte = (1000.0 / USB_BAUDRATE) * 10.0
    return port


def main():
    port_name = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PORT
    port = open_without_reset(port_name)
    servo = sms_sts(port)
    try:
        model, result, error = servo.ping(SERVO_ID)
        if result != COMM_SUCCESS:
            print(servo.getTxRxResult(result))
            print("没有读到 ST3215。确认网页上 Serial Forwarding 仍开着，且没有重新插拔 USB。")
            return 1
        position, pos_result, pos_error = servo.ReadPos(SERVO_ID)
        speed, spd_result, spd_error = servo.ReadSpeed(SERVO_ID)
        voltage, volt_result, volt_error = servo.read1ByteTxRx(SERVO_ID, SMS_STS_PRESENT_VOLTAGE)
        temperature, temp_result, temp_error = servo.read1ByteTxRx(SERVO_ID, SMS_STS_PRESENT_TEMPERATURE)
        moving, moving_result, moving_error = servo.ReadMoving(SERVO_ID)
        print(f"串口 {port_name}  {USB_BAUDRATE}  协议 sms_sts")
        print(f"ID {SERVO_ID}  型号 {model}  通信错误 {error}")
        print(f"位置 {position if pos_result == COMM_SUCCESS else '读失败'}  (0-4095)")
        print(f"速度 {speed if spd_result == COMM_SUCCESS else '读失败'}")
        if volt_result == COMM_SUCCESS:
            print(f"电压 {voltage / 10:.1f} V")
        else:
            print(f"电压读失败 {volt_error}")
        print(f"温度 {temperature if temp_result == COMM_SUCCESS else '读失败'} °C")
        print(f"运动中 {moving if moving_result == COMM_SUCCESS else '读失败'}")
        print("通信正常。这次只读了状态，没有发送转动指令。")
        return 0
    finally:
        port.closePort()


if __name__ == "__main__":
    raise SystemExit(main())
