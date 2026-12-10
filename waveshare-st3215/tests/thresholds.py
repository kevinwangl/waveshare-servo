"""稳定性测试的通过标准，见 docs/测试方案.md。调整门槛只改这里。"""

# 成功率用 0 到 1 的小数，延迟单位毫秒。
SERIAL = {
    "success_rate": 1.0,
    "ping_p99_ms": 50,
    "first_ping_after_open_ms": 250,  # 复位后要 2000 ms 以上，所以 250 ms 能抓到复位
}

# servo.ping() 要两次总线往返（PING 加读型号），所以 WiFi 的 ping 延迟是单次往返的两倍。
# 局域网单次往返实测中位数约 15 ms、p99 约 85 ms。办公室网络里会成片出现 200 到 300 ms 的
# 重传延迟，同一份代码不同时间的 p99 能差三倍，所以中位数和 p99 只记录、不作通过条件
# （2026-12-10 评审决定），通过条件只有成功率和最大值。
# 最大值包含一次超时重发的最坏情况：超时 450 ms 加静默期 600 ms 再加一次往返。
WIFI = {
    "success_rate": 0.999,
    "ping_median_ms": 40,
    "ping_p99_ms": 150,
    "ping_max_ms": 1500,
    "first_ping_after_open_ms": 3000,
}

LIMITS = {
    "serial": SERIAL,
    "wifi": WIFI,
}

# 回读值的合理范围，超出就不是真实数据。
SANE = {
    "angle_deg": (0.0, 360.0),
    "voltage": (5.0, 15.0),
    "temperature": (-20, 100),
}
