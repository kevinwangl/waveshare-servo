import serial

from waveshare_st3215.servo import Waveshare
from waveshare_st3215.transport import find_port, wait_until_ready


class Info:
    def __init__(self, device, description="", manufacturer=""):
        self.device = device
        self.description = description
        self.manufacturer = manufacturer


class FakeSerial:
    def __init__(self):
        self.port = None
        self.baudrate = None
        self.bytesize = None
        self.timeout = None
        self.dtr = True
        self.rts = True
        self.opened_flags = None

    def open(self):
        self.opened_flags = (self.dtr, self.rts, self.baudrate)

    def close(self):
        return None


def test_windows_cp210_port_is_chosen(monkeypatch):
    ports = [
        Info("COM9", "USB Serial Device"),
        Info("COM3", "Silicon Labs CP210x USB to UART Bridge"),
    ]
    monkeypatch.setattr("serial.tools.list_ports.comports", lambda: ports)
    assert find_port() == "COM3"


def test_macos_callin_port_is_chosen_and_tty_is_ignored(monkeypatch):
    ports = [
        Info("/dev/tty.usbserial-1", "CP210x"),
        Info("/dev/cu.usbserial-1", "CP210x"),
    ]
    monkeypatch.setattr("serial.tools.list_ports.comports", lambda: ports)
    assert find_port() == "/dev/cu.usbserial-1"


def test_open_keeps_dtr_and_rts_low_at_115200(monkeypatch):
    created = FakeSerial()
    monkeypatch.setattr(serial, "Serial", lambda: created)
    monkeypatch.setattr(
        "waveshare_st3215.transport.serial.Serial",
        lambda: created,
    )
    monkeypatch.setattr("waveshare_st3215.servo.wait_until_ready", lambda *args: True)
    bus = Waveshare.open("COM3")
    assert created.opened_flags == (False, False, 115200)
    assert created.dtr is False
    assert created.rts is False
    bus.close()


def test_wait_until_ready_retries_until_ping_succeeds():
    class Driver:
        def __init__(self):
            self.calls = 0

        def ping(self, servo_id):
            self.calls += 1
            return 777, (0 if self.calls == 3 else -7), 0

    driver = Driver()
    assert wait_until_ready(driver, 1, timeout=2, interval=0.01) is True
    assert driver.calls == 3


def test_wait_until_ready_gives_up_without_raising():
    class Driver:
        def ping(self, servo_id):
            return 0, -6, 0

    assert wait_until_ready(Driver(), 1, timeout=0.05, interval=0.01) is False


def test_open_serial_clears_dtr_and_rts_in_one_ioctl(monkeypatch):
    """逐根清线会产生复位波形：必须只有一次 ioctl，同时清 DTR 和 RTS。"""
    import fcntl
    import struct
    import termios

    from waveshare_st3215 import transport

    calls = []

    class PosixLike(FakeSerial):
        def __init__(self):
            super().__init__()
            self.pyserial_updates = []
            self._update_dtr_state = lambda: self.pyserial_updates.append("dtr")
            self._update_rts_state = lambda: self.pyserial_updates.append("rts")

        def open(self):
            # open() 期间 pyserial 的逐根更新必须已被屏蔽。
            self._update_dtr_state()
            self._update_rts_state()

        def fileno(self):
            return 42

    created = PosixLike()
    monkeypatch.setattr(transport.serial, "Serial", lambda: created)
    monkeypatch.setattr(transport.os, "name", "posix")
    monkeypatch.setattr(fcntl, "ioctl", lambda fd, request, arg: calls.append((fd, request, arg)))

    transport.open_serial("/dev/fake")

    assert created.pyserial_updates == []
    assert calls == [
        (42, termios.TIOCMBIC, struct.pack("I", termios.TIOCM_DTR | termios.TIOCM_RTS))
    ]
