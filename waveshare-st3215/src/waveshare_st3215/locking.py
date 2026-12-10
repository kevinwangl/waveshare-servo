"""给驱动加一把锁，让多个线程可以共用同一个 Waveshare。

舵机协议的请求和回包要一一对应，两个线程的请求交错发出，回包就会被对方收走。
这里把驱动的每次方法调用都放进同一把锁里，保证一次请求收完回包才轮到下一个。
"""

import threading


class LockedDriver:
    def __init__(self, driver, lock=None):
        self._driver = driver
        self.lock = lock or threading.RLock()

    def __getattr__(self, name):
        value = getattr(self._driver, name)
        if not callable(value):
            return value

        def locked(*args, **kwargs):
            with self.lock:
                return value(*args, **kwargs)

        return locked
