"""打开微雪控制板的 USB 串口。波特率固定 115200，DTR/RTS 保持低，避免 ESP32 复位。

macOS 和 Linux 上打开串口时 pyserial 会先后清 DTR、RTS，中间产生复位波形，所以改成一次清掉，见 _clear_modem_lines_together。"""

import os
import time

import serial
from waveshare_st3215_protocol import PortHandler, sms_sts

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


def _clear_modem_lines_together(fd):
    """把 DTR 和 RTS 用一次 ioctl 同时拉低。

    板子的自动复位电路里，RTS 接 EN，DTR 接 GPIO0。macOS 和 Linux 打开串口时两根线都被
    驱动置高；pyserial 在 open() 里先清 DTR 再清 RTS，中间有一瞬间是 DTR 低、RTS 高，
    这正好是复位波形，ESP32 就重启了（开机输出 rst:0x1 POWERON_RESET）。
    一次清掉两根线，就不会经过这个状态。
    """
    import fcntl
    import struct
    import termios

    mask = termios.TIOCM_DTR | termios.TIOCM_RTS
    fcntl.ioctl(fd, termios.TIOCMBIC, struct.pack("I", mask))


def open_serial(port_name):
    opened = serial.Serial()
    opened.port = port_name
    opened.baudrate = BAUDRATE
    opened.bytesize = serial.EIGHTBITS
    opened.timeout = 0
    opened.dtr = False
    opened.rts = False
    if hasattr(opened, "_update_dtr_state") and hasattr(opened, "fileno") and os.name == "posix":
        # 让 pyserial 在 open() 里不要逐根清线，打开后再一次清掉。
        opened._update_dtr_state = lambda: None
        opened._update_rts_state = lambda: None
        try:
            opened.open()
        finally:
            del opened._update_dtr_state
            del opened._update_rts_state
        try:
            _clear_modem_lines_together(opened.fileno())
        except (OSError, ImportError, AttributeError):
            opened.dtr = False
            opened.rts = False
        return opened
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
