import socket
import threading

import pytest

from waveshare_st3215 import bridge
from waveshare_st3215.bridge import TcpPortHandler, connect_tcp
from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Waveshare
from waveshare_st3215.wifi import WifiDriver

INST_PING = 1
INST_READ = 2
INST_WRITE = 3


def checksum(body):
    return (~sum(body)) & 0xFF


class FakeBridge:
    """在本机 TCP 端口上模拟控制板固件：按舵机协议回包，内存表里型号是 777。"""

    def __init__(self, servo_id=1):
        self.servo_id = servo_id
        self.memory = bytearray(256)
        self.memory[3:5] = (777).to_bytes(2, "little")
        self.memory[56:58] = (1043).to_bytes(2, "little")
        self.writes = []
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(1)
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _reply(self, conn, params=b""):
        body = bytes([self.servo_id, len(params) + 2, 0]) + params
        conn.sendall(b"\xff\xff" + body + bytes([checksum(body)]))

    def _serve(self):
        conn, _ = self.server.accept()
        buffer = b""
        with conn:
            while True:
                data = conn.recv(256)
                if not data:
                    return
                buffer += data
                while len(buffer) >= 6:
                    start = buffer.find(b"\xff\xff")
                    if start < 0:
                        buffer = b""
                        break
                    buffer = buffer[start:]
                    length = buffer[3]
                    if len(buffer) < length + 4:
                        break
                    packet, buffer = buffer[: length + 4], buffer[length + 4 :]
                    servo_id, instruction, params = packet[2], packet[4], packet[5:-1]
                    if servo_id != self.servo_id:
                        continue
                    if instruction == INST_PING:
                        self._reply(conn)
                    elif instruction == INST_READ:
                        address, count = params[0], params[1]
                        self._reply(conn, bytes(self.memory[address : address + count]))
                    elif instruction == INST_WRITE:
                        address = params[0]
                        self.memory[address : address + len(params) - 1] = params[1:]
                        self.writes.append((address, bytes(params[1:])))
                        self._reply(conn)

    def close(self):
        self.server.close()


@pytest.fixture
def fake():
    board = FakeBridge()
    yield board
    board.close()


def test_tcp_ping_returns_model(fake):
    handler, driver = connect_tcp("127.0.0.1", fake.port)
    try:
        model, result, error = driver.ping(1)
        assert (model, result, error) == (777, 0, 0)
    finally:
        handler.closePort()


def test_tcp_read_and_write_use_little_endian(fake):
    handler, driver = connect_tcp("127.0.0.1", fake.port)
    try:
        position, result, _ = driver.ReadPos(1)
        assert (position, result) == (1043, 0)
        result, _ = driver.WritePosEx(1, 2048, 100, 50)
        assert result == 0
        address, data = fake.writes[-1]
        assert address == 41
        assert data[1:3] == (2048).to_bytes(2, "little")
    finally:
        handler.closePort()


def test_tcp_missing_servo_times_out(fake):
    handler, driver = connect_tcp("127.0.0.1", fake.port)
    try:
        _, result, _ = driver.ping(5)
        assert result != 0
    finally:
        handler.closePort()


def test_stale_reply_is_dropped_before_next_request(fake):
    handler, driver = connect_tcp("127.0.0.1", fake.port)
    try:
        driver.ping(1)
        handler.ser.setblocking(True)
        handler.ser.sendall(b"\xff\xff\x01\x02\x01\xfb")
        handler.ser.setblocking(False)
        import time

        time.sleep(0.05)
        position, result, _ = driver.ReadPos(1)
        assert (position, result) == (1043, 0)
    finally:
        handler.closePort()


def test_unreachable_bridge_raises_servo_error():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    with pytest.raises(ServoError):
        TcpPortHandler("127.0.0.1", port, connect_timeout=0.5).openPort()


def test_wifi_open_uses_tcp_when_firmware_reports_bridge(fake, monkeypatch):
    monkeypatch.setattr(bridge, "board_info", lambda host: {"bridge_port": fake.port})
    bus = Waveshare.open(mode="wifi", host="127.0.0.1")
    try:
        assert isinstance(bus._port, TcpPortHandler)
        servo = bus.servo(1)
        assert servo.ping() == 777
    finally:
        bus.close()


def test_wifi_open_falls_back_to_jog_driver_on_old_firmware(monkeypatch):
    monkeypatch.setattr(bridge, "board_info", lambda host: None)
    bus = Waveshare.open(mode="wifi", host="127.0.0.1")
    assert isinstance(bus._driver._driver, WifiDriver)
    bus.close()


def test_board_info_parses_json(monkeypatch):
    monkeypatch.setattr(
        bridge,
        "http_get",
        lambda host, path, timeout: '{"firmware":"ServoDriverST","version":"st-bridge-1","bridge_port":8888}',
    )
    assert bridge.board_info("192.168.4.1")["bridge_port"] == 8888


def test_board_info_returns_none_for_old_firmware(monkeypatch):
    import urllib.error

    def missing(host, path, timeout):
        raise urllib.error.HTTPError(f"http://{host}/{path}", 404, "Not Found", None, None)

    monkeypatch.setattr(bridge, "http_get", missing)
    assert bridge.board_info("192.168.4.1") is None
