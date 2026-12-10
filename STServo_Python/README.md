# waveshare-st3215-protocol

飞特 ST/SC 总线舵机协议库，导入名是 `waveshare_st3215_protocol`（0.1.0 版本曾是 `scservo_sdk`，0.2.0 起改成和发布名一致，避免与飞特官方 `ftservo-python-sdk` 冲突）。源码来自飞特官方的 [FTServo_Python](https://github.com/ftservo/FTServo_Python)（MIT，Copyright (c) 2024 ftservo），本仓库的版本经过整理和修改，可能与官方版本不完全相同，沿用 MIT 许可证。应用层不要直接调用它，用上一级的 `waveshare-st3215`。

```powershell
pip install waveshare-st3215-protocol
# 或本地开发：pip install -e .
```

示例在 `examples/sms_sts`（ST3215 用的协议）。其中 `change_id.py` 会写舵机 EPROM，要加 `--force` 才会运行。`examples/waveshare_board` 是两个只读脚本，分别通过微雪控制板的串口转发和网页读取舵机状态。安装本包后运行，不要再改 `sys.path`。
