"""应用接口。调用方使用度和度/秒，不使用 0–4095 步数。"""

import socket
import time
from dataclasses import dataclass

from waveshare_st3215.protocol import (
    MOVING,
    PRESENT_CURRENT,
    PRESENT_LOAD,
    PRESENT_POSITION,
    PRESENT_SPEED,
    PRESENT_TEMPERATURE,
    PRESENT_VOLTAGE,
    STATUS_FIRST,
    STATUS_LENGTH,
    TORQUE_ENABLE,
    ServoError,
    check,
)
from waveshare_st3215.locking import LockedDriver
from waveshare_st3215.transport import connect, find_port, wait_until_ready
from waveshare_st3215.units import (
    angle_to_steps,
    apply_frame,
    clamp_steps,
    speed_to_steps,
    steps_to_angle,
    steps_to_speed,
)

DEFAULT_ACC = 50
ACTION_SETTLE_S = 0.02
# 读到"没在动"后隔这么久再确认一次。命令刚发出时舵机可能还没开始动，
# 在 WiFi 上 action 和随后的读取请求会挤在一起到达，第一次读到 0 并不代表已经停住。
STOP_CONFIRM_S = 0.04

# 回读值的合理范围。超出就说明回包错位或损坏，不是真实数据，按错误处理。
# 温度不在这里检查：舵机转动时温度传感器自己会偶尔跳到几十甚至 150 ℃（回包本身完整、
# 校验正确），这是读数噪声，不是通信错误。判断过热要看连续多次读数，见集成指南。
SANE_VOLTAGE_V = (5.0, 15.0)
SANE_ANGLE_DEG = (0.0, 360.0)
SANE_SPEED_DPS = (-1000.0, 1000.0)


@dataclass
class ServoState:
    angle_deg: float
    speed_dps: float
    load: int
    voltage: float
    temperature: int
    current: int
    moving: bool
    torque: bool


def _signed(driver, value):
    if hasattr(driver, "scs_tohost"):
        return driver.scs_tohost(value, 15)
    return value


# 负载寄存器的方向位是 BIT10，低 10 位是大小（和飞特官方 Arduino 库 ReadLoad 一致）。
LOAD_SIGN_BIT = 10


def _signed_load(value):
    if value & (1 << LOAD_SIGN_BIT):
        return -(value & ~(1 << LOAD_SIGN_BIT))
    return value


def _word(driver, low, high):
    if hasattr(driver, "scs_makeword"):
        return driver.scs_makeword(low, high)
    return low | (high << 8)


class Servo:
    def __init__(self, driver, servo_id, zero_deg=0.0, invert=False):
        self._driver = driver
        self.id = servo_id
        self.zero_deg = zero_deg
        self.invert = invert

    def _target_steps(self, angle, speed):
        framed = apply_frame(angle, self.zero_deg, self.invert)
        return clamp_steps(angle_to_steps(framed)), speed_to_steps(speed)

    def ping(self):
        model, result, error = self._driver.ping(self.id)
        check(self._driver, result, error)
        return model

    def read(self):
        if hasattr(self._driver, "readTxRx"):
            fields = self._read_block()
        else:
            # 旧固件的网页点动驱动只能一项一项读。
            fields = self._read_fields()
        position, speed, load, voltage, temperature, current, moving, torque = fields
        state = ServoState(
            angle_deg=steps_to_angle(position),
            speed_dps=steps_to_speed(speed),
            load=_signed_load(load),
            voltage=voltage / 10.0,
            temperature=temperature,
            current=_signed(self._driver, current),
            moving=bool(moving),
            torque=bool(torque),
        )
        self._check_sane(state)
        return state

    def _read_block(self):
        """一个请求读完 40 到 70 号寄存器，所有字段来自同一时刻，WiFi 上也只有一次往返。"""
        data, result, error = self._driver.readTxRx(self.id, STATUS_FIRST, STATUS_LENGTH)
        check(self._driver, result, error)
        if len(data) != STATUS_LENGTH:
            raise ServoError(f"舵机 {self.id} 状态回包长度 {len(data)}，应为 {STATUS_LENGTH}")

        def byte(address):
            return data[address - STATUS_FIRST]

        def word(address):
            return _word(self._driver, byte(address), byte(address + 1))

        return (
            _signed(self._driver, word(PRESENT_POSITION)),
            _signed(self._driver, word(PRESENT_SPEED)),
            word(PRESENT_LOAD),
            byte(PRESENT_VOLTAGE),
            byte(PRESENT_TEMPERATURE),
            word(PRESENT_CURRENT),
            byte(MOVING),
            byte(TORQUE_ENABLE),
        )

    def _read_fields(self):
        position, result, error = self._driver.ReadPos(self.id)
        check(self._driver, result, error)
        speed, result, error = self._driver.ReadSpeed(self.id)
        check(self._driver, result, error)
        load, result, error = self._driver.read2ByteTxRx(self.id, PRESENT_LOAD)
        check(self._driver, result, error)
        voltage, result, error = self._driver.read1ByteTxRx(self.id, PRESENT_VOLTAGE)
        check(self._driver, result, error)
        temperature, result, error = self._driver.read1ByteTxRx(self.id, PRESENT_TEMPERATURE)
        check(self._driver, result, error)
        current, result, error = self._driver.read2ByteTxRx(self.id, PRESENT_CURRENT)
        check(self._driver, result, error)
        moving, result, error = self._driver.ReadMoving(self.id)
        check(self._driver, result, error)
        torque, result, error = self._driver.read1ByteTxRx(self.id, TORQUE_ENABLE)
        check(self._driver, result, error)
        return position, speed, load, voltage, temperature, current, moving, torque

    def _check_sane(self, state):
        ranges = (
            ("角度", state.angle_deg, SANE_ANGLE_DEG),
            ("速度", state.speed_dps, SANE_SPEED_DPS),
            ("电压", state.voltage, SANE_VOLTAGE_V),
        )
        for name, value, (low, high) in ranges:
            if not low <= value <= high:
                raise ServoError(f"舵机 {self.id} 回读的{name} {value} 超出合理范围 {low} 到 {high}，回包可能错位或损坏")

    def torque(self, enabled):
        result, error = self._driver.write1ByteTxRx(self.id, TORQUE_ENABLE, 1 if enabled else 0)
        check(self._driver, result, error)

    def move_to(self, angle, speed):
        steps, speed_steps = self._target_steps(angle, speed)
        result, error = self._driver.WritePosEx(self.id, steps, speed_steps, DEFAULT_ACC)
        check(self._driver, result, error)

    def prepare(self, angle, speed):
        steps, speed_steps = self._target_steps(angle, speed)
        result, error = self._driver.RegWritePosEx(self.id, steps, speed_steps, DEFAULT_ACC)
        check(self._driver, result, error)

    def action(self):
        result = self._driver.RegAction()
        check(self._driver, result)
        # 广播 action 没有回包，舵机要几毫秒才开始动。马上查 moving 会读到 0。
        time.sleep(ACTION_SETTLE_S)

    def stop(self):
        position, result, error = self._driver.ReadPos(self.id)
        check(self._driver, result, error)
        result, error = self._driver.WritePosEx(
            self.id, clamp_steps(position), speed_to_steps(30), DEFAULT_ACC
        )
        check(self._driver, result, error)

    def wait_until_stopped(self, timeout=2.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            moving, result, error = self._driver.ReadMoving(self.id)
            check(self._driver, result, error)
            if moving == 0:
                time.sleep(STOP_CONFIRM_S)
                moving, result, error = self._driver.ReadMoving(self.id)
                check(self._driver, result, error)
                if moving == 0:
                    return
            time.sleep(0.05)
        raise TimeoutError(f"舵机 {self.id} 在 {timeout} 秒内没有停住")


def sync_move(driver, targets, speed):
    speed_steps = speed_to_steps(speed)
    for servo_id, angle in targets.items():
        steps = clamp_steps(angle_to_steps(apply_frame(angle)))
        added = driver.SyncWritePosEx(servo_id, steps, speed_steps, DEFAULT_ACC)
        if added is False:
            raise ServoError(f"同步写加入 ID {servo_id} 失败")
    result = driver.groupSyncWrite.txPacket()
    driver.groupSyncWrite.clearParam()
    check(driver, result)
    time.sleep(ACTION_SETTLE_S)


class Waveshare:
    """一个到控制板的连接。多个线程可以共用，每次通信由一把锁串行化。"""

    def __init__(self, driver, port):
        self._driver = LockedDriver(driver)
        self._port = port

    @classmethod
    def open(cls, port=None, mode="serial", host="192.168.4.1", ready_timeout=5.0, probe_id=1):
        if mode == "wifi":
            return cls._open_wifi(host)
        if mode != "serial":
            raise ServoError(f"未知模式 {mode}")
        port_name = port or find_port()
        handler, driver = connect(port_name)
        wait_until_ready(driver, probe_id, ready_timeout)
        return cls(driver, handler)

    @classmethod
    def _open_wifi(cls, host):
        """新固件走 TCP 原始包通道，功能和串口一样；旧固件退回网页点动。"""
        from waveshare_st3215.bridge import board_info, connect_tcp

        try:
            # 只查 IPv4：板子的 mDNS 不回 AAAA，系统解析 st-bridge.local 会白等约 5 秒。
            host = socket.getaddrinfo(host, 80, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
            info = board_info(host)
        except OSError as exc:
            raise ServoError(f"连不上 WiFi 控制板 {host}: {exc}") from exc
        if info is not None:
            handler, driver = connect_tcp(host, int(info["bridge_port"]))
            return cls(driver, handler)

        from waveshare_st3215.wifi import WifiDriver

        return cls(WifiDriver(host), None)

    def servo(self, servo_id, zero_deg=0.0, invert=False):
        return Servo(self._driver, servo_id, zero_deg=zero_deg, invert=invert)

    def action(self):
        result = self._driver.RegAction()
        check(self._driver, result)
        # 广播 action 没有回包，舵机要几毫秒才开始动。马上查 moving 会读到 0。
        time.sleep(ACTION_SETTLE_S)

    def sync_move(self, targets, speed):
        with self._driver.lock:
            sync_move(self._driver, targets, speed)

    def close(self):
        if self._port is not None:
            self._port.closePort()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()
        return False
