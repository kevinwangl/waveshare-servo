"""可编程的假控制板：在本机 TCP 端口上按舵机协议回包，并能注入各种异常。

behavior(index, reply) 返回要发送的片段列表 [(延迟秒, 字节), ...]。
默认原样立即发送。index 是第几个请求（从 0 开始，只数有回包的请求）。
"""

import socket
import threading
import time

INST_PING = 1
INST_READ = 2
INST_WRITE = 3


def checksum(body):
    return (~sum(body)) & 0xFF


def packet(servo_id, params=b"", error=0):
    body = bytes([servo_id, len(params) + 2, error]) + params
    return b"\xff\xff" + body + bytes([checksum(body)])


class FakeBoard:
    def __init__(self, servo_id=1, behavior=None):
        self.servo_id = servo_id
        self.memory = bytearray(256)
        self.memory[3:5] = (777).to_bytes(2, "little")
        self.memory[56:58] = (1043).to_bytes(2, "little")  # 当前位置
        self.memory[62] = 122  # 电压 12.2 V
        self.memory[63] = 35  # 温度
        self.behavior = behavior or (lambda index, reply: [(0, reply)])
        self.requests = 0
        self.connections = 0
        self.closed = False
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(4)
        self.port = self.server.getsockname()[1]
        self.conns = []
        threading.Thread(target=self._accept, daemon=True).start()

    def set_position(self, steps):
        self.memory[56:58] = steps.to_bytes(2, "little")

    def drop_connection(self):
        for conn in list(self.conns):
            try:
                conn.shutdown(socket.SHUT_RDWR)
                conn.close()
            except OSError:
                pass

    def _accept(self):
        while not self.closed:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            self.connections += 1
            self.conns.append(conn)
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _send_later(self, conn, chunks):
        for delay, data in chunks:
            if delay:
                time.sleep(delay)
            try:
                conn.sendall(data)
            except OSError:
                return

    def _serve(self, conn):
        buffer = b""
        while True:
            try:
                data = conn.recv(256)
            except OSError:
                return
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
                req, buffer = buffer[: length + 4], buffer[length + 4 :]
                servo_id, instruction, params = req[2], req[4], req[5:-1]
                if servo_id != self.servo_id:
                    continue
                if instruction == INST_PING:
                    reply = packet(self.servo_id)
                elif instruction == INST_READ:
                    address, count = params[0], params[1]
                    reply = packet(self.servo_id, bytes(self.memory[address : address + count]))
                elif instruction == INST_WRITE:
                    address = params[0]
                    self.memory[address : address + len(params) - 1] = params[1:]
                    reply = packet(self.servo_id)
                else:
                    continue
                index = self.requests
                self.requests += 1
                chunks = self.behavior(index, reply)
                threading.Thread(target=self._send_later, args=(conn, chunks), daemon=True).start()

    def close(self):
        self.closed = True
        self.drop_connection()
        self.server.close()
