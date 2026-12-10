"""打开微雪控制板的 USB 串口。波特率固定 115200，DTR/RTS 保持低，避免 ESP32 复位。"""

import time

import serial
from scservo_sdk import PortHandler, sms_sts

from waveshare_st3215.protocol import ServoError

BAUDRATE = 115_200


def find_port():
    from serial.tools import list_ports

    ranked = []
    for info in list_ports.comports():
        device = info.device
        if device.startswith("/dev/tty."):
            continue
        text = f"{info.description or ''} {info.manufacturer or ''} {device}"
        if "CP210" in text:
            ranked.append((2, device))
        elif "USB Serial" in text or "usbserial" in device or "SLAB_USBtoUART" in device:
            ranked.append((1, device))
    if not ranked:
        raise ServoError("没有找到微雪控制板串口")
    ranked.sort(key=lambda item: -item[0])
    return ranked[0][1]


def open_serial(port_name):
    opened = serial.Serial()
    opened.port = port_name
    opened.baudrate = BAUDRATE
    opened.bytesize = serial.EIGHTBITS
    opened.timeout = 0
    opened.dtr = False
    opened.rts = False
    opened.open()
    opened.dtr = False
    opened.rts = False
    return opened


def connect(port_name):
    handler = PortHandler(port_name)
    handler.baudrate = BAUDRATE
    handler.ser = open_serial(port_name)
    handler.is_open = True
    handler.tx_time_per_byte = (1000.0 / BAUDRATE) * 10.0
    return handler, sms_sts(handler)


def wait_until_ready(driver, probe_id, timeout, interval=0.25):
    """打开串口可能让板子复位，开机扫描约 2 秒内读不到舵机。

    反复 ping probe_id，通了就返回；超时也不报错（舵机可能真的不在），交给后续操作报告。
    """
    deadline = time.monotonic() + timeout
    while True:
        _, result, _ = driver.ping(probe_id)
        if result == 0:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)
