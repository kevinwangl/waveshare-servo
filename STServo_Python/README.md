# stservo-sdk

飞特 ST/SC 总线舵机协议库，导入名是 `scservo_sdk`。应用层不要直接调用它，用上一级的 `waveshare-st3215`。

```powershell
py -3 -m pip install -e .
```

示例在 `examples/sms_sts`（ST3215 用的协议）。其中 `change_id.py` 会写舵机 EPROM，要加 `--force` 才会运行。`examples/waveshare_board` 是两个只读脚本，分别通过微雪控制板的串口转发和网页读取舵机状态。安装本包后运行，不要再改 `sys.path`。
