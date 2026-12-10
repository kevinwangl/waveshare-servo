"""把 sms_sts 的返回值收成异常，并集中寄存器地址。"""

from waveshare_st3215_protocol import (
    COMM_SUCCESS,
    SMS_STS_PRESENT_CURRENT_L,
    SMS_STS_PRESENT_LOAD_L,
    SMS_STS_PRESENT_TEMPERATURE,
    SMS_STS_PRESENT_VOLTAGE,
    SMS_STS_TORQUE_ENABLE,
)

TORQUE_ENABLE = SMS_STS_TORQUE_ENABLE
PRESENT_VOLTAGE = SMS_STS_PRESENT_VOLTAGE
PRESENT_TEMPERATURE = SMS_STS_PRESENT_TEMPERATURE
PRESENT_LOAD = SMS_STS_PRESENT_LOAD_L
PRESENT_CURRENT = SMS_STS_PRESENT_CURRENT_L


class ServoError(Exception):
    pass


def check(driver, result, error=0):
    if result != COMM_SUCCESS:
        if hasattr(driver, "getTxRxResult"):
            raise ServoError(driver.getTxRxResult(result))
        raise ServoError(f"通信失败 {result}")
    if error:
        if hasattr(driver, "getRxPacketError"):
            raise ServoError(driver.getRxPacketError(error))
        raise ServoError(f"舵机错误 {error}")
