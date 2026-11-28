#!/usr/bin/env python
"""微雪 Servo Driver with ESP32 的只读测试。

电脑需先连上控制板热点:
    SSID: ESP32_DEV
    密码: 12345678
然后访问控制板网页接口 http://192.168.4.1 ，不会让舵机转动。

用法:
    py -3 test_waveshare.py
    py -3 test_waveshare.py 192.168.4.1
"""

import sys
import urllib.error
import urllib.request

DEFAULT_HOST = "192.168.4.1"


def get(host, path):
    url = f"http://{host}/{path}"
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.read().decode("utf-8", "replace").strip()


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_HOST
    print(f"控制板: http://{host}")
    try:
        servo_ids = get(host, "readID")
        status = get(host, "readSTS")
    except urllib.error.URLError as exc:
        print(f"连不上控制板: {exc}")
        print("请确认电脑已连接热点 ESP32_DEV，密码 12345678。")
        return 1
    print(servo_ids.replace("<p>", "\n"))
    print(status.replace("<p>", "\n"))
    print("通信正常。这次只读取了状态，没有发送转动指令。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
