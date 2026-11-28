"""角度和转速换算。步数公式按 4096 步一圈，写入舵机前再钳到 0–4095。"""

STEPS_PER_REV = 4096
MAX_STEP = 4095
MAX_SPEED_DPS = 270.0


def clamp_angle(angle):
    if angle < 0:
        return 0.0
    if angle > 360:
        return 360.0
    return float(angle)


def angle_to_steps(angle):
    clamped = clamp_angle(angle)
    return int(round(clamped / 360.0 * STEPS_PER_REV))


def steps_to_angle(steps):
    return float(steps) / STEPS_PER_REV * 360.0


def clamp_steps(steps):
    if steps < 0:
        return 0
    if steps > MAX_STEP:
        return MAX_STEP
    return int(steps)


def speed_to_steps(speed_dps):
    if speed_dps < 0:
        speed_dps = 0.0
    if speed_dps > MAX_SPEED_DPS:
        speed_dps = MAX_SPEED_DPS
    return int(round(float(speed_dps) / 360.0 * STEPS_PER_REV))


def steps_to_speed(steps_per_second):
    return float(steps_per_second) / STEPS_PER_REV * 360.0


def apply_frame(angle, zero_deg=0.0, invert=False):
    angle = clamp_angle(angle)
    signed = -angle if invert else angle
    value = signed + zero_deg
    if value == 360:
        return 360.0
    if value == -360 or value == 0:
        return 0.0
    value = value % 360.0
    if value < 0:
        value += 360.0
    return float(value)
