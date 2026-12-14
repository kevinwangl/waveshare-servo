import pytest

from waveshare_st3215.servo import Servo, Waveshare, sync_move


class Group:
    def __init__(self, calls):
        self.calls = calls

    def txPacket(self):
        self.calls.append(("txPacket",))
        return 0

    def clearParam(self):
        self.calls.append(("clearParam",))


class FakeDriver:
    def __init__(self):
        self.calls = []
        self.moving = [0]
        self.groupSyncWrite = Group(self.calls)

    def WritePosEx(self, servo_id, position, speed, acc):
        self.calls.append(("WritePosEx", servo_id, position, speed, acc))
        return 0, 0

    def RegWritePosEx(self, servo_id, position, speed, acc):
        self.calls.append(("RegWritePosEx", servo_id, position, speed, acc))
        return 0, 0

    def RegAction(self):
        self.calls.append(("RegAction",))
        return 0

    def SyncWritePosEx(self, servo_id, position, speed, acc):
        self.calls.append(("SyncWritePosEx", servo_id, position, speed, acc))
        return True

    def write1ByteTxRx(self, servo_id, address, data):
        self.calls.append(("write1ByteTxRx", servo_id, address, data))
        return 0, 0

    def ReadPos(self, servo_id):
        return 2048, 0, 0

    def ReadSpeed(self, servo_id):
        return 1024, 0, 0

    def ReadMoving(self, servo_id):
        value = self.moving.pop(0)
        if not self.moving:
            self.moving.append(value)
        return value, 0, 0

    def read1ByteTxRx(self, servo_id, address):
        values = {62: 123, 63: 29, 40: 1}
        return values.get(address, 0), 0, 0

    def read2ByteTxRx(self, servo_id, address):
        return 0, 0, 0

    def ping(self, servo_id):
        self.calls.append(("ping", servo_id))
        return 777, 0, 0


class BlockDriver(FakeDriver):
    """有 readTxRx 的驱动（串口和 WiFi 原始包通道），read() 应该一次读完状态段。"""

    def __init__(self):
        super().__init__()
        self.memory = bytearray(256)
        self.memory[40] = 1
        self.memory[56:58] = (2048).to_bytes(2, "little")
        self.memory[58:60] = (1024).to_bytes(2, "little")
        self.memory[60:62] = (0x0474).to_bytes(2, "little")
        self.memory[62] = 123
        self.memory[63] = 29
        self.memory[66] = 1
        self.memory[69:71] = (7).to_bytes(2, "little")

    def readTxRx(self, servo_id, address, length):
        self.calls.append(("readTxRx", servo_id, address, length))
        return list(self.memory[address : address + length]), 0, 0


def test_move_to_converts_angle_and_speed():
    driver = FakeDriver()
    Servo(driver, 1).move_to(180, speed=90)
    assert driver.calls == [("WritePosEx", 1, 2048, 1024, 50)]


def test_torque_off_writes_address_40():
    driver = FakeDriver()
    Servo(driver, 1).torque(False)
    assert driver.calls == [("write1ByteTxRx", 1, 40, 0)]


def test_read_converts_steps_back_to_degrees():
    state = Servo(FakeDriver(), 1).read()
    assert state.angle_deg == 180
    assert state.speed_dps == 90
    assert state.voltage == 12.3
    assert state.temperature == 29
    assert state.moving is False
    assert state.torque is True


def test_read_uses_one_block_request():
    driver = BlockDriver()
    state = Servo(driver, 1).read()
    assert driver.calls == [("readTxRx", 1, 40, 31)]
    assert state.angle_deg == 180
    assert state.speed_dps == 90
    assert state.load == -0x074  # BIT10 是方向位
    assert state.voltage == 12.3
    assert state.temperature == 29
    assert state.current == 7
    assert state.moving is True
    assert state.torque is True


def test_read_returns_a_temperature_spike_as_is():
    # 舵机转动时温度读数会偶尔跳变，回包本身是完整的，不能当成通信错误。
    driver = BlockDriver()
    driver.memory[63] = 150
    assert Servo(driver, 1).read().temperature == 150


def test_stop_uses_the_current_position_as_the_goal():
    driver = FakeDriver()
    Servo(driver, 1).stop()
    assert driver.calls[0][0:3] == ("WritePosEx", 1, 2048)


def test_prepare_then_action():
    driver = FakeDriver()
    servo = Servo(driver, 1)
    servo.prepare(180, speed=90)
    servo.action()
    assert ("RegWritePosEx", 1, 2048, 1024, 50) in driver.calls
    assert ("RegAction",) in driver.calls


def test_sync_move_one_servo():
    driver = FakeDriver()
    sync_move(driver, {1: 180}, speed=90)
    assert driver.calls[0] == ("SyncWritePosEx", 1, 2048, 1024, 50)
    assert ("txPacket",) in driver.calls
    assert ("clearParam",) in driver.calls


def test_wait_until_stopped_polls_the_moving_flag():
    driver = FakeDriver()
    driver.moving = [1, 0, 0]
    Servo(driver, 1).wait_until_stopped(timeout=1)
    assert driver.moving == [0]


def test_wait_until_stopped_does_not_trust_a_single_zero():
    """命令刚发出时舵机还没开始动，第一次读到 0 要再确认一次。"""
    driver = FakeDriver()
    driver.moving = [0, 1, 1, 0, 0]
    Servo(driver, 1).wait_until_stopped(timeout=2)
    assert driver.moving == [0]


def test_wait_until_stopped_times_out():
    driver = FakeDriver()
    driver.moving = [1]
    with pytest.raises(TimeoutError):
        Servo(driver, 1).wait_until_stopped(timeout=0.05)


def test_ping_returns_the_model_number():
    driver = FakeDriver()
    assert Servo(driver, 1).ping() == 777


def test_with_closes_the_port_even_when_the_body_raises():
    class Port:
        closed = 0

        def closePort(self):
            self.closed += 1

    port = Port()
    with pytest.raises(RuntimeError):
        with Waveshare(FakeDriver(), port) as bus:
            assert isinstance(bus, Waveshare)
            raise RuntimeError("boom")
    assert port.closed == 1
