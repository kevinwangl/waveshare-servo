import os

import pytest

from metrics import Recorder


def pytest_addoption(parser):
    parser.addoption(
        "--confirm-motion",
        action="store_true",
        help="确认舵机周围没有障碍物，允许稳定性测试让舵机运动",
    )


@pytest.fixture
def motion_allowed(request):
    if not request.config.getoption("--confirm-motion"):
        pytest.skip("会让舵机运动，确认安全后加 --confirm-motion 运行")


@pytest.fixture
def recorder(request):
    """每个测试一个记录器，结束时把指标打印出来并存成 CSV。"""
    rec = Recorder(request.node.name)
    yield rec
    if rec.total:
        print("\n" + rec.describe())
        print("报告：", rec.save())


def stability_modes():
    """要测的连接方式。默认串口和 WiFi 都测，环境变量 WAVESHARE_MODES=serial 可只测一种。"""
    return [m for m in os.environ.get("WAVESHARE_MODES", "serial,wifi").split(",") if m]
