# stservo-sdk

飞特 ST/SC 总线舵机协议库，导入名是 `scservo_sdk`。应用层不要直接调用它，用上一级的 `waveshare-st3215`。

```powershell
py -3 -m pip install -e .
```

示例在 `examples/sms_sts` 和 `examples/scscl`。安装本包后运行，不要再改 `sys.path`。
