"""把 sms_sts 的返回值收成异常，并集中寄存器地址。"""

from waveshare_st3215_protocol import (
    COMM_SUCCESS,
    SMS_STS_MOVING,
    SMS_STS_PRESENT_CURRENT_L,
    SMS_STS_PRESENT_LOAD_L,
    SMS_STS_PRESENT_POSITION_L,
    SMS_STS_PRESENT_SPEED_L,
    SMS_STS_PRESENT_TEMPERATURE,
    SMS_STS_PRESENT_VOLTAGE,
    SMS_STS_TORQUE_ENABLE,
)

TORQUE_ENABLE = SMS_STS_TORQUE_ENABLE
PRESENT_VOLTAGE = SMS_STS_PRESENT_VOLTAGE
PRESENT_TEMPERATURE = SMS_STS_PRESENT_TEMPERATURE
PRESENT_LOAD = SMS_STS_PRESENT_LOAD_L
PRESENT_CURRENT = SMS_STS_PRESENT_CURRENT_L
PRESENT_POSITION = SMS_STS_PRESENT_POSITION_L
PRESENT_SPEED = SMS_STS_PRESENT_SPEED_L
MOVING = SMS_STS_MOVING

# read() 一次读完的寄存器段：从扭矩开关（40）到当前电流高字节（70）。
STATUS_FIRST = TORQUE_ENABLE
STATUS_LENGTH = PRESENT_CURRENT + 2 - STATUS_FIRST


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
