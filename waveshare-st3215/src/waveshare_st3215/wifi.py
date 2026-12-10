"""微雪控制板的 WiFi 接口。固件没有单条定位指令，移动靠点动后停止。"""

import http.client
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from waveshare_st3215.protocol import PRESENT_LOAD, PRESENT_TEMPERATURE, PRESENT_VOLTAGE, TORQUE_ENABLE, ServoError

HOST = "192.168.4.1"


@dataclass
class BoardStatus:
    active_id: int
    position: int
    voltage: float
    load: int
    speed: int
    temperature: int
    speed_set: int
    torque: bool


def _from_board_word(value):
    """控制板若按 SC 大端显示 ST 舵机，16 位值会超过 4095，这里换回小端。"""
    if 0 <= value <= 4095:
        return value
    return ((value & 0xFF) << 8) | ((value >> 8) & 0xFF)


def parse_ids(text):
    if "Searching" in text:
        return []
    if "ID:" not in text:
        raise ServoError(f"无法解析舵机列表: {text}")
    body = text.split("ID:", 1)[1]
    return [int(part) for part in re.findall(r"\d+", body)]


def parse_status(text):
    plain = text.replace("<p>", "\n").replace("<br>", "\n")
    matches = list(re.finditer(r"([A-Za-z][A-Za-z ]*):", plain))
    pairs = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(plain)
        pairs.append((match.group(1).strip(), plain[start:end].strip()))

    def field(name, cast):
        for key, value in pairs:
            if key.strip() == name:
                return cast(value.split()[0])
        raise ServoError(f"状态里没有 {name}: {plain}")

    try:
        return BoardStatus(
            active_id=field("Active ID", int),
            position=_from_board_word(field("Position", int)),
            voltage=field("Voltage", float),
            load=_from_board_word(field("Load", int)),
            speed=field("Speed", int),
            temperature=field("Temper", int),
            speed_set=field("Speed Set", int),
            torque="Torque On" in plain,
        )
    except ValueError as exc:
        raise ServoError(f"无法解析舵机状态: {plain}") from exc


def http_get(host, path, timeout=2):
    request = urllib.request.Request(f"http://{host}/{path}")
    # 控制板在局域网里，不能经过环境变量里的 HTTP_PROXY，否则会得到 502。
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


class WifiDriver:
    def __init__(self, host=HOST, get=None):
        self.host = host
        self._get = get or (lambda path: http_get(host, path))
        self._cache = None
        self._cache_at = 0.0
        self.words_swapped = False

    def _status(self, force=False):
        now = time.monotonic()
        if not force and self._cache is not None and now - self._cache_at < 0.2:
            return self._cache
        text = self._get("readSTS")
        parsed = parse_status(text)
        raw_position = re.search(r"Position:\s*(-?\d+)", text.replace("<p>", "\n"))
        if raw_position:
            self.words_swapped = int(raw_position.group(1)) != parsed.position
        self._cache = parsed
        self._cache_at = now
        return self._cache

    def command(self, command_type, command_id=0):
        path = f"cmd?inputT={command_type}&inputI={command_id}&inputA=0&inputB=0"
        try:
            self._get(path)
        except (http.client.RemoteDisconnected, urllib.error.URLError) as exc:
            if "Remote end closed" not in str(exc):
                raise
        self._cache = None

    def _ensure_id(self, servo_id):
        if self._status(force=True).active_id == servo_id:
            return
        for _ in range(8):
            self.command(0, 1)
            if self._status(force=True).active_id == servo_id:
                return
        raise ServoError(f"WiFi 未能选中 ID {servo_id}")

    def _set_speed(self, speed_steps):
        target = max(0, min(1500, int(round(speed_steps / 100.0) * 100)))
        for _ in range(40):
            current = self._status(force=True).speed_set
            if current == target:
                return
            self.command(1, 7 if target > current else 8)
        raise ServoError(f"WiFi 速度没有调到 {target}")

    def ping(self, servo_id):
        if servo_id in parse_ids(self._get("readID")):
            return servo_id, 0, 0
        return 0, -6, 0

    def ReadPos(self, servo_id):
        self._ensure_id(servo_id)
        return self._status().position, 0, 0

    def ReadSpeed(self, servo_id):
        self._ensure_id(servo_id)
        return self._status().speed, 0, 0

    def ReadMoving(self, servo_id):
        return (1 if self._status().speed else 0), 0, 0

    def read1ByteTxRx(self, servo_id, address):
        status = self._status()
        self._ensure_id(servo_id)
        status = self._status(force=True)
        if address == PRESENT_VOLTAGE:
            return int(round(status.voltage * 10)), 0, 0
        if address == PRESENT_TEMPERATURE:
            return status.temperature, 0, 0
        if address == TORQUE_ENABLE:
            return int(status.torque), 0, 0
        raise ServoError("WiFi 模式没有这个寄存器")

    def read2ByteTxRx(self, servo_id, address):
        self._ensure_id(servo_id)
        status = self._status(force=True)
        if address == PRESENT_LOAD:
            return status.load, 0, 0
        return 0, 0, 0

    def write1ByteTxRx(self, servo_id, address, data):
        if address != TORQUE_ENABLE:
            raise ServoError("WiFi 模式只支持力矩开关")
        self._ensure_id(servo_id)
        self.command(1, 4 if data else 3)
        return 0, 0

    def WritePosEx(self, servo_id, position, speed, acc):
        self._status(force=True)
        if self.words_swapped:
            raise ServoError("控制板固件按 SC 字节序写位置，ST3215 的 WiFi 点动会转到错误角度")
        self._ensure_id(servo_id)
        self._set_speed(speed)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            current = self._status(force=True).position
            remaining = position - current
            if abs(remaining) <= 40:
                self.command(1, 2)
                return 0, 0
            speed_set = max(100, self._status().speed_set)
            ahead = max(40, int(speed_set * 0.65))
            if abs(remaining) <= ahead:
                self._set_speed(100)
                ahead = 40
            direction = 5 if remaining > 0 else 6
            self.command(1, direction)
            while time.monotonic() < deadline:
                time.sleep(0.2)
                current = self._status(force=True).position
                remaining = position - current
                arrived = remaining <= ahead if direction == 5 else remaining >= -ahead
                if arrived:
                    self.command(1, 2)
                    return 0, 0
            self.command(1, 2)
        raise ServoError("WiFi 点动没有到位")

    def RegWritePosEx(self, servo_id, position, speed, acc):
        raise ServoError("WiFi 模式不支持 prepare")

    def RegAction(self):
        raise ServoError("WiFi 模式不支持 action")

    def SyncWritePosEx(self, servo_id, position, speed, acc):
        raise ServoError("WiFi 模式不支持 sync_move")
