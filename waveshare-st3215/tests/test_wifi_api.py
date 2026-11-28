import pytest

from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Servo
from waveshare_st3215.wifi import WifiDriver, parse_ids, parse_status


STATUS = """Active ID:1  Position:1800
<p>Device Mode: Normal
<p>Voltage:12.30  Load:5
<p>Speed:0  Temper:29
<p>Speed Set:100
<p>ID to Set:0
<p>Mode:Servo Mode
<p>Torque On
"""


def test_parse_status_and_ids():
    status = parse_status(STATUS)
    assert status.active_id == 1
    assert status.position == 1800
    assert status.voltage == 12.3
    assert status.speed_set == 100
    assert status.torque is True
    assert parse_ids("ID:1 2 ") == [1, 2]


class FakeBoard:
    def __init__(self):
        self.position = 1800
        self.speed_set = 100
        self.torque = True
        self.calls = []
        self.jogging = 0

    def get(self, path):
        self.calls.append(path)
        if path == "readID":
            return "ID:1 "
        if path == "readSTS":
            if self.jogging:
                self.position += self.jogging * 80
            torque = "On" if self.torque else "Off"
            return (
                f"Active ID:1  Position:{self.position}\n"
                f"<p>Voltage:12.30  Load:5\n"
                f"<p>Speed:0  Temper:29\n"
                f"<p>Speed Set:{self.speed_set}\n"
                f"<p>Torque {torque}\n"
            )
        if path.startswith("cmd?"):
            command = int(path.split("inputI=")[1].split("&")[0])
            if command == 7:
                self.speed_set += 100
            elif command == 8:
                self.speed_set -= 100
            elif command == 5:
                self.jogging = 1
            elif command == 6:
                self.jogging = -1
            elif command == 2:
                self.jogging = 0
            elif command == 4:
                self.torque = True
            elif command == 3:
                self.torque = False
            return "ok"
        raise AssertionError(path)


def test_read_converts_wifi_position_to_degrees():
    driver = WifiDriver(get=FakeBoard().get)
    state = Servo(driver, 1).read()
    assert state.angle_deg == pytest.approx(158.203125)
    assert state.voltage == 12.3
    assert state.temperature == 29
    assert state.torque is True


def test_torque_off_sends_release():
    board = FakeBoard()
    Servo(WifiDriver(get=board.get), 1).torque(False)
    assert any("inputT=1&inputI=3" in call for call in board.calls)
    assert board.torque is False


def test_move_to_jogs_then_stops():
    board = FakeBoard()
    Servo(WifiDriver(get=board.get), 1).move_to(180, speed=90)
    assert any("inputI=5" in call for call in board.calls)
    assert any("inputI=2" in call for call in board.calls)
    assert abs(board.position - 2048) <= 80


def test_byte_swapped_status_is_corrected_and_jog_is_refused():
    board = FakeBoard()
    board.position = 4868
    driver = WifiDriver(get=board.get)
    state = Servo(driver, 1).read()
    assert state.angle_deg == pytest.approx(1043 / 4096 * 360)
    with pytest.raises(ServoError):
        Servo(driver, 1).move_to(100, speed=15)


def test_prepare_and_sync_move_are_rejected():
    driver = WifiDriver(get=FakeBoard().get)
    servo = Servo(driver, 1)
    with pytest.raises(ServoError):
        servo.prepare(180, speed=30)
    with pytest.raises(ServoError):
        servo.action()
    with pytest.raises(ServoError):
        driver.SyncWritePosEx(1, 2048, 100, 50)
