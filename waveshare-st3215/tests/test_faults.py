"""L0 故障注入：用可编程的假控制板验证 TCP 通道和 SDK 在异常回包下的行为。

标准见 docs/测试方案.md 的 A 系列。
"""

import time

import pytest

from fakeboard import FakeBoard, packet
from thresholds import SANE
from waveshare_st3215.bridge import connect_tcp
from waveshare_st3215.protocol import ServoError
from waveshare_st3215.servo import Waveshare


@pytest.fixture
def make_bus():
    opened = []

    def build(behavior=None):
        board = FakeBoard(behavior=behavior)
        handler, driver = connect_tcp("127.0.0.1", board.port)
        bus = Waveshare(driver, handler)
        deadline = time.monotonic() + 2
        while not board.conns and time.monotonic() < deadline:
            time.sleep(0.005)  # 等假板子登记好这条连接，否则 drop_connection 会落空
        opened.append((board, bus))
        return board, bus

    yield build
    for board, bus in opened:
        try:
            bus.close()
        finally:
            board.close()


def request_timeout_seconds(make_bus):
    """量一次没有回包的请求要等多久，用来按比例安排延迟。"""
    board, bus = make_bus(lambda index, reply: [])
    bus._driver._driver.RETRIES = 0  # 只量单次尝试的超时，不含重发
    started = time.monotonic()
    bus._driver.ReadPos(1)
    return time.monotonic() - started


# A-1 回包延迟：在超时之内都成功，超过就报错，不挂起
@pytest.mark.parametrize("fraction,should_succeed", [(0.0, True), (0.5, True), (3.0, False)])
def test_a1_reply_delay(make_bus, fraction, should_succeed):
    timeout = request_timeout_seconds(make_bus)
    _, bus = make_bus(lambda index, reply: [(timeout * fraction, reply)])
    bus._driver._driver.RETRIES = 0
    started = time.monotonic()
    position, result, _ = bus._driver.ReadPos(1)
    assert (result == 0) is should_succeed
    if should_succeed:
        assert position == 1043
    assert time.monotonic() - started < timeout * 2


# A-2 回包被拆成每次 1 字节
def test_a2_reply_split_into_single_bytes(make_bus):
    def split(index, reply):
        return [(0.002, bytes([byte])) for byte in reply]

    _, bus = make_bus(split)
    position, result, _ = bus._driver.ReadPos(1)
    assert (position, result) == (1043, 0)


# A-4 上一个请求超时后才到的回包，不能被下一个请求当成自己的回包
def test_a4_late_reply_is_not_taken_by_the_next_request(make_bus):
    timeout = request_timeout_seconds(make_bus)

    def behavior(index, reply):
        if index == 0:
            return [(timeout * 1.2, reply)]  # 第一个请求已超时，回包在第二个请求等待期间到达
        if index == 1:
            return [(timeout * 0.7, reply)]  # 第二个请求自己的回包更晚到
        return [(0, reply)]

    board, bus = make_bus(behavior)
    bus._driver._driver.RETRIES = 0  # 这里单独验证静默期，重发另有用例
    _, result, _ = bus._driver.ReadPos(1)
    assert result != 0  # 第一个请求确实超时了
    board.set_position(2000)
    position, result, _ = bus._driver.ReadPos(1)
    assert result == 0
    assert position == 2000, f"拿到了上一个请求的旧回包（{position}），应该是 2000"


# A-5 回包被截断：必须报错，不能返回数值
def test_a5_truncated_reply_raises(make_bus):
    _, bus = make_bus(lambda index, reply: [(0, reply[:-3])])
    with pytest.raises(ServoError):
        bus.servo(1).read()


# A-6 回包校验和错误：必须报错
def test_a6_bad_checksum_raises(make_bus):
    _, bus = make_bus(lambda index, reply: [(0, reply[:-1] + bytes([reply[-1] ^ 0xFF]))])
    with pytest.raises(ServoError):
        bus.servo(1).read()


# A-7 回包里的舵机 ID 不是请求的 ID：必须报错，不能当成自己的回包
def test_a7_reply_from_another_servo_raises(make_bus):
    _, bus = make_bus(lambda index, reply: [(0, packet(2, reply[5:-1]))])
    with pytest.raises(ServoError):
        bus.servo(1).read()


# A-8 通信中途连接被关闭：报 ServoError，close() 不抛异常
def test_a8_connection_dropped_midway(make_bus):
    board, bus = make_bus()
    assert bus.servo(1).ping() == 777
    board.drop_connection()
    time.sleep(0.1)
    with pytest.raises(ServoError):
        bus.servo(1).ping()
    bus.close()


# A-9 连接被关闭后重新连接，能恢复正常使用
def test_a9_reconnect_after_drop(make_bus):
    board, bus = make_bus()
    board.drop_connection()
    time.sleep(0.1)
    with pytest.raises(ServoError):
        bus.servo(1).ping()
    bus.close()
    handler, driver = connect_tcp("127.0.0.1", board.port)
    try:
        assert Waveshare(driver, handler).servo(1).ping() == 777
    finally:
        handler.closePort()


# A-11 回读值不合理时按错误处理，不能当成真实数据返回
@pytest.mark.parametrize(
    "address,value,label",
    [(62, 255, "电压 25.5 V"), (62, 20, "电压 2.0 V"), (57, 0x20, "角度超过 360°")],
)
def test_a11_insane_readings_raise(make_bus, address, value, label):
    board, bus = make_bus()
    board.memory[address] = value
    with pytest.raises(ServoError):
        bus.servo(1).read()


# 温度不做范围检查：舵机转动时温度传感器会偶尔跳变，回包完整，照实返回，
# 是否过热由调用方看连续多次读数判断。
@pytest.mark.parametrize("value", [150, 200])
def test_a11_temperature_spike_is_returned(make_bus, value):
    board, bus = make_bus()
    board.memory[63] = value
    assert bus.servo(1).read().temperature == value


def test_a11_sane_readings_are_returned(make_bus):
    _, bus = make_bus()
    state = bus.servo(1).read()
    assert SANE["angle_deg"][0] <= state.angle_deg <= SANE["angle_deg"][1]
    assert SANE["voltage"][0] <= state.voltage <= SANE["voltage"][1]
    assert SANE["temperature"][0] <= state.temperature <= SANE["temperature"][1]


# R-6 请求超时后重发一次：第一次的回包丢了，第二次成功
def test_timeout_is_retried_once(make_bus):
    def behavior(index, reply):
        return [] if index == 0 else [(0, reply)]

    board, bus = make_bus(behavior)
    position, result, _ = bus._driver.ReadPos(1)
    assert (position, result) == (1043, 0)
    assert board.requests == 2


# 重发只有一次：连续丢两次就报超时，不会无限等
def test_retry_gives_up_after_one_resend(make_bus):
    board, bus = make_bus(lambda index, reply: [])
    _, result, _ = bus._driver.ReadPos(1)
    assert result != 0
    assert board.requests == 2


# R-7 多个线程共用一个连接：每个请求都拿到自己的回包，不错位
def test_threads_share_one_connection(make_bus):
    import threading

    board, bus = make_bus()
    board.set_position(1500)
    errors = []

    def worker(count):
        servo = bus.servo(1)
        for _ in range(count):
            try:
                state = servo.read()
                if abs(state.angle_deg - 1500 / 4096 * 360) > 0.1:
                    errors.append(("angle", state.angle_deg))
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

    threads = [threading.Thread(target=worker, args=(20,)) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors[:3]


# A-3 两个回包粘在一起一次到达：多出来的那个不能被下一个请求当成自己的回包
def test_a3_coalesced_duplicate_reply_is_dropped(make_bus):
    board, bus = make_bus(lambda index, reply: [(0, reply + reply)])
    position, result, _ = bus._driver.ReadPos(1)
    assert (position, result) == (1043, 0)
    time.sleep(0.05)
    board.set_position(2000)
    position, result, _ = bus._driver.ReadPos(1)
    assert (position, result) == (2000, 0)


# A-10 随机注入故障：只允许返回正确值或抛 ServoError，不能返回错误的数值，也不能崩溃或挂起
def test_a10_random_faults(make_bus):
    import random

    rng = random.Random(10)

    def behavior(index, reply):
        roll = rng.random()
        if roll < 0.55:
            return [(0, reply)]
        if roll < 0.70:
            return [(rng.uniform(0.0, 0.05), reply)]
        if roll < 0.80:
            return [(0.002, bytes([byte])) for byte in reply]
        if roll < 0.86:
            return [(0, reply[:-3])]
        if roll < 0.92:
            return [(0, reply[:-1] + bytes([reply[-1] ^ 0xFF]))]
        if roll < 0.96:
            return [(0, packet(2, reply[5:-1]))]
        return []  # 丢掉

    _, bus = make_bus(behavior)
    started = time.monotonic()
    good = bad = 0
    for _ in range(300):
        try:
            position = bus.servo(1)._driver.ReadPos(1)
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(f"抛出了非预期的异常 {exc!r}") from exc
        value, result, _ = position
        if result == 0:
            assert value == 1043, f"返回了错误的数值 {value}"
            good += 1
        else:
            bad += 1
    assert good > 150, f"成功只有 {good} 次"
    assert time.monotonic() - started < 300
