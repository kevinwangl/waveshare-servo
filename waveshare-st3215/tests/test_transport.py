import serial

from waveshare_st3215.servo import Waveshare
from waveshare_st3215.transport import find_port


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
    bus = Waveshare.open("COM3")
    assert created.opened_flags == (False, False, 115200)
    assert created.dtr is False
    assert created.rts is False
    bus.close()
