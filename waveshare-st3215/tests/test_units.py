from waveshare_st3215.units import (
    angle_to_steps,
    apply_frame,
    clamp_steps,
    speed_to_steps,
    steps_to_angle,
    steps_to_speed,
)


def test_angle_boundaries():
    assert angle_to_steps(0) == 0
    assert angle_to_steps(180) == 2048
    assert angle_to_steps(360) == 4096


def test_angle_is_clamped_before_conversion():
    assert angle_to_steps(-10) == 0
    assert angle_to_steps(400) == 4096


def test_steps_written_to_the_servo_stay_in_range():
    assert clamp_steps(angle_to_steps(360)) == 4095
    assert clamp_steps(-1) == 0


def test_steps_convert_back_to_degrees():
    assert steps_to_angle(0) == 0
    assert steps_to_angle(2048) == 180


def test_speed_conversion():
    assert speed_to_steps(90) == 1024
    assert steps_to_speed(1024) == 90


def test_speed_is_clamped():
    assert speed_to_steps(-5) == 0
    assert speed_to_steps(1000) == speed_to_steps(270)


def test_zero_and_invert_are_software_only():
    assert apply_frame(20, zero_deg=10) == 30
    assert apply_frame(90, invert=True) == 270
    assert apply_frame(10, zero_deg=20, invert=True) == 10
