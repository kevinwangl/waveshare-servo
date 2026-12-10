"""WiFi 原始包通道。新固件在 TCP 端口上原样转发舵机包，收发格式和 USB 串口一样。"""

import json
import select
import socket
import time
import urllib.error

from waveshare_st3215_protocol import COMM_RX_TIMEOUT, PortHandler, sms_sts

from waveshare_st3215.protocol import ServoError
from waveshare_st3215.wifi import http_get

# WiFi 往返比串口慢，回包超时在 waveshare_st3215_protocol 默认的 50 ms 上再加这么多。
# 局域网实测单次往返中位数约 15 ms，但办公室网络里会成片出现 200 到 300 ms 的尾部延迟
# （TCP 重传），所以留 400 ms。
EXTRA_TIMEOUT_MS = 400

# 请求超时后，回包可能只是晚到。舵机协议的回包没有序号，晚到的回包和下一个请求的回包
# 长得一样，会被当成下一个请求的结果（读到上一次的角度，或者乱码）。所以超时后的这段时间
# 里收到的数据一律丢掉，过了这段时间再发下一个请求。
# 实测局域网 WiFi 单次往返最大约 200 ms，取两倍多一点。
QUIET_AFTER_TIMEOUT_S = 0.6


def board_info(host, timeout=1.5):
    """读新固件的 /api/info。旧固件没有这个地址，返回 None。"""
    try:
        text = http_get(host, "api/info", timeout=timeout)
    except urllib.error.HTTPError:
        return None
    try:
        info = json.loads(text)
    except ValueError:
        return None
    if not isinstance(info, dict) or "bridge_port" not in info:
        return None
    return info


class TcpPortHandler(PortHandler):
    """把 waveshare_st3215_protocol 的串口读写换成 TCP socket。"""

    def __init__(self, host, port, connect_timeout=3.0, sock=None):
        super().__init__(f"tcp://{host}:{port}")
        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout
        self.baudrate = 1_000_000
        self.tx_time_per_byte = (1000.0 / self.baudrate) * 10.0
        self.ser = sock
        self._quiet_until = 0.0

    def isPacketTimeout(self):
        timed_out = super().isPacketTimeout()
        if timed_out:
            self._quiet_until = time.monotonic() + QUIET_AFTER_TIMEOUT_S
        return timed_out

    def openPort(self):
        if self.ser is None:
            try:
                self.ser = socket.create_connection((self.host, self.port), timeout=self.connect_timeout)
            except OSError as exc:
                raise ServoError(f"连不上 WiFi 原始包通道 {self.host}:{self.port}: {exc}") from exc
            self.ser.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.ser.setblocking(False)
        self.is_open = True
        return True

    def closePort(self):
        if self.ser is not None:
            self.ser.close()
            self.ser = None
        self.is_open = False

    def clearPort(self):
        # 丢掉上一个请求超时后才到的回包，避免和这次的回包混在一起。
        # 刚超时过的话，要把静默期等完，期间到的数据都丢掉。
        while True:
            while self._ready():
                if not self._recv(4096):
                    break
            if time.monotonic() >= self._quiet_until:
                return
            time.sleep(0.005)

    def setBaudRate(self, baudrate):
        return True

    def getBytesAvailable(self):
        return 0

    def _ready(self):
        readable, _, _ = select.select([self.ser], [], [], 0)
        return bool(readable)

    def _recv(self, length):
        try:
            data = self.ser.recv(length)
        except BlockingIOError:
            return b""
        except OSError as exc:
            raise ServoError(f"WiFi 原始包通道断开: {exc}") from exc
        if data == b"":
            raise ServoError("WiFi 原始包通道被控制板关闭")
        return data

    def readPort(self, length):
        if length <= 0 or not self._ready():
            return b""
        return self._recv(length)

    def writePort(self, packet):
        self.ser.setblocking(True)
        try:
            self.ser.sendall(bytes(packet))
        except OSError as exc:
            raise ServoError(f"WiFi 原始包通道断开: {exc}") from exc
        finally:
            self.ser.setblocking(False)
        return len(packet)

    def setPacketTimeout(self, packet_length):
        super().setPacketTimeout(packet_length)
        self.packet_timeout += EXTRA_TIMEOUT_MS

    def setPacketTimeoutMillis(self, msec):
        super().setPacketTimeoutMillis(msec + EXTRA_TIMEOUT_MS)


class BridgeDriver(sms_sts):
    """WiFi 上的请求超时后重发一次。

    重发的都是读、ping 和写同一个目标值，重复执行结果相同。重发前 clearPort 会先等完
    静默期，把晚到的旧回包丢掉。广播包没有回包，不会走到这里。
    """

    RETRIES = 1

    def txRxPacket(self, txpacket):
        for attempt in range(self.RETRIES + 1):
            rxpacket, result, error = super().txRxPacket(txpacket)
            if result != COMM_RX_TIMEOUT:
                break
        return rxpacket, result, error


def connect_tcp(host, port):
    handler = TcpPortHandler(host, port)
    handler.openPort()
    return handler, BridgeDriver(handler)
