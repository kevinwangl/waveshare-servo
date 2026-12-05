# 硬件模型

本项目用到的舵机和控制板的 3D 模型，格式是 STEP（ISO 10303-21），FreeCAD、Fusion 360、SolidWorks 等都能打开。用于设计支架、外壳和安装孔位。

| 文件 | 内容 | 来源 |
|---|---|---|
| `3d/ST3215.step` | 飞特 ST3215 总线舵机 | 下载目录 `ST3215-3D.zip` 里的 `ST3215.step` |
| `3d/Servo_Driver_with_ESP32.step` | 微雪 Servo Driver with ESP32 控制板 | 下载目录 `Servo_Driver_with_ESP32_STEP.zip` 里的 `Servo Driver with ESP32.step`，复制时把文件名里的空格换成下划线 |

两个文件内容和原文件一致，没有修改，SHA256：

| 文件 | SHA256 |
|---|---|
| `ST3215.step` | `58e38e4dc49f97df738c5f229f9aa8a7dce64a0a1d01335486a52d53e6017e8a` |
| `Servo_Driver_with_ESP32.step` | `4dfb5283ec875b89816f8dba272b28d9585345e1b19b92fbde9986ea9aa06d5a` |

`.gitattributes` 把 `*.step` 标成二进制，git 不改换行符，哈希保持不变。

以后加其他模型（支架、外壳）时放在 `3d/` 下，并在上表补一行来源。
