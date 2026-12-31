# ServoDriverST 固件：编译与刷写

微雪 Servo Driver with ESP32 的 ST 舵机固件源码，版本 `st-bridge-1`。和微雪原版相比：

- 开机扫描完舵机就打开 USB 串口转发，一直开着；热点 `ESP32_DEV` 照常打开。
- 热点一直开着。`ServoDriverST/wifi_config.h`（git 忽略，模板见 `wifi_config.example.h`）里配了 `STA_SSID` 时，同时连局域网 WiFi，并注册 mDNS 名字 `st-bridge.local`（只支持 2.4GHz）。没有这个文件就只开热点。
- TCP 8888 端口也原样转发舵机包，SDK 的 WiFi 模式用它。网页 `/api/info` 返回版本和端口。
- `BUS.h` 用一把锁管舵机总线。回包发回最后发数据的那一路。两路都能连，但同一时间只用一路。
- 网页命令先拿锁；后台读舵机只在转发空闲 500 ms 以上时进行。
- USB 串口不再输出调试文字（`DEBUG_SERIAL` 默认 0），也去掉了 USB 上的 JSON 命令。
- 删除了写 EPROM 的功能：中位校准、舵机模式、电机模式、改 ID，以及网页上的转发开关。
- 舵机回包超时从 100 ms 改为 10 ms。
- 局域网默认只用 11b/g（`STA_DISABLE_11N`），并定时 ping 网关，单播下行断了就记录现场后重新连接 AP（`NETDIAG.h`，结果在 `/api/netdiag`）。原因见 `docs/局域网单播故障排查.md`。`/api/info` 的 `fw_build` 是构建标识。

Windows 上用 `build.ps1` 和 `flash.ps1`（见第 8 节），macOS 上用下面两个脚本：

- `build.sh`：编译固件，只编译，不碰板子。
- `flash.sh`：按方案 1 刷写，把应用固件写到 `0x10000`，保留板子上现有的 bootloader。板上分区表没有 MD5 时，连新分区表一起写到 `0x8000`，见第 7 节。

```
firmware/
├── ServoDriverST/   固件源码（Arduino sketch）
├── SCServo/         飞特舵机 Arduino 库，编译时以本地库方式引入
├── build.sh         编译脚本
├── flash.sh         刷写脚本
├── check_otadata.py flash.sh 用来判断 bootloader 会启动哪个应用分区
├── check_partitions.py flash.sh 用来判断板上分区表有没有 MD5、布局是否一致
├── tools/           局域网监控脚本 monitor_board.sh、netdiag_logger.sh（用法见脚本开头）
├── build/           编译产物和日志（git 忽略）
└── backups/         刷写前的 flash 备份（git 忽略）
```

两个脚本都在 macOS（Apple Silicon，自带 bash 3.2）上验证过。可以在任何目录下调用，脚本会先切到自己所在的目录。每条实际执行的命令都会带时间戳和执行目录打印出来，可以整行复制重跑。

## 1. 环境准备

| 依赖 | 说明 |
|---|---|
| Arduino IDE 或 arduino-cli | 脚本先找 PATH 里的 `arduino-cli`，找不到就用 `/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli` |
| arduino-cli 配置 | 默认读 `~/.arduinoIDE/arduino-cli.yaml`，里面有 ESP32 国内镜像源和代理设置 |
| python3 | 用来创建 esptool 虚拟环境 |

下面这些首次运行时会自动安装，已经装好的会跳过：

- ESP32 核心 2.0.17。已装 `2.0.17-cn` 或 `2.0.17` 任一个就直接用；都没装时，有 `arduino-cli.yaml` 就装国内镜像的 `2.0.17-cn`，没有就从官方索引装 `2.0.17`。必须用 2.x，因为源码里的 ESP-NOW 回调写法在 3.x 下编不过。
- 依赖库：Adafruit SSD1306、Adafruit NeoPixel。安装 SSD1306 时会顺带装上 Adafruit GFX 和 BusIO。
- esptool 4.5.1，装在 `~/.cache/esptool-venv`。核心自带的 esptool 是 x86_64 程序，没有 Rosetta 的 Apple Silicon 机器运行不了，所以改用 Python 版。

## 2. 编译：build.sh

```sh
cd /Users/sm4299/Downloads/bryan/waveshare-servo/firmware
./build.sh
```

成功时，最后会打印程序和内存占用、产物列表，以及日志路径：

```
Sketch uses 829105 bytes (63%) of program storage space. Maximum is 1310720 bytes.
...
完整日志：.../firmware/build/build.log
```

### 可选环境变量

| 变量 | 默认值 | 作用 |
|---|---|---|
| `VERBOSE=1` | 关 | 打印 arduino-cli 内部的每条 gcc 和 esptool 命令 |
| `OUT_DIR` | `./build` | 产物输出目录 |
| `BUILD_DIR` | `/tmp/sds-build` | 中间文件目录。保留它可以做增量编译 |
| `ARDUINO_CLI` | 自动查找 | 指定 arduino-cli 路径 |
| `ARDUINO_CONFIG` | `~/.arduinoIDE/arduino-cli.yaml` | 指定 arduino-cli 配置文件 |
| `ESPTOOL_VENV` | `~/.cache/esptool-venv` | 指定 esptool 虚拟环境 |

例：`VERBOSE=1 OUT_DIR=/tmp/out ./build.sh`

### 产物

| 文件 | 作用 | 刷写地址 |
|---|---|---|
| `ServoDriverST.ino.bin` | 应用固件 | `0x10000` |
| `ServoDriverST.ino.bootloader.bin` | 二级引导程序 | `0x1000`（方案 1 不刷） |
| `ServoDriverST.ino.partitions.bin` | 分区表 | `0x8000`（板上分区表没有 MD5 时才刷） |
| `ServoDriverST.ino.elf` | 带调试符号的程序，用来解析崩溃调用栈 | 不刷 |
| `ServoDriverST.ino.map` | 链接映射 | 不刷 |
| `build.log` | 本次编译的完整日志 | — |

## 3. 刷写：flash.sh

### 刷写前

1. 先运行 `./build.sh`，确认 `build/ServoDriverST.ino.bin` 存在。
2. 用 USB 连上板子。`ls /dev/cu.*` 里应该能看到 `cu.usbserial-*` 或 `cu.SLAB_USBtoUART`。
3. 关掉所有占用串口的程序，包括 SDK 测试、串口监视器和 Arduino IDE。
4. 先演练一遍，确认串口识别和命令都对：

```sh
DRY_RUN=1 ./flash.sh
```

### 正式刷写

```sh
./flash.sh                          # 自动找 CP210x 串口，只有一个时直接用
./flash.sh /dev/cu.usbserial-0001   # 有多个串口时手动指定
```

脚本执行到确认步骤时，要输入 `yes` 才会写入。

### 执行步骤

任何一步失败都会立即退出，退出时还没有写入任何内容。

| 步骤 | 内容 | 失败条件 |
|---|---|---|
| 前置检查 | 固件存在，`image_info` 校验镜像有效；串口唯一且未被占用 | 找不到固件、镜像无效、没有串口、有多个串口、串口被占用 |
| 1/5 检查芯片 | `flash_id` | flash 不是 4MB |
| 2/5 核对分区表和 otadata | 读出板上 `0x8000` 处的分区表，找到 `0x10000` 处的应用分区；再读出 otadata，用 `check_otadata.py` 算出 bootloader 下次会启动哪个分区 | `0x10000` 处没有应用分区；固件放不下；bootloader 启动的不是 `0x10000` 处的分区，这种情况下写进去的新固件不会运行 |
| 3/5 备份 | 读出整片 4MB flash，存到 `backups/flash_backup_<时间>.bin`，同时生成 `.sha256` | 备份大小不对 |
| 4/5 确认 | 等待输入 `yes` | 输入的不是 `yes` |
| 5/5 写入并校验 | `write_flash 0x10000`，再 `verify_flash`，完成后复位板子 | 写入或校验失败 |

第 2 步必须在线读板子。板上现在是 SC 固件，它的分区表和 otadata 不一定和 ST 出厂一致，不能直接假设。

otadata 是 `0xe000` 处的 8KB 分区，出厂时由 `boot_app0.bin` 写入，作用是告诉 bootloader 启动 `app0`（ota_0）还是 `app1`（ota_1）。方案 1 不改 otadata。如果它指向 `app1`，脚本会停下，不会写入。`check_otadata.py` 的判断规则和 ESP-IDF bootloader 一致：
- 两条记录都无效（比如全是 `0xFF`）时，启动 ota_0；有 factory 分区时启动 factory。
- 否则取序号较大的有效记录，启动 `ota_((序号 - 1) % OTA 分区数)`。

### 可选环境变量

| 变量 | 默认值 | 作用 |
|---|---|---|
| `DRY_RUN=1` | 关 | 只打印命令，不连板子。演练按出厂分区表（没有 MD5）打印写入命令 |
| `BACKUP_ONLY=1` | 关 | 只做检查和备份，不写入 |
| `PART_BIN_NEW` | `./build/ServoDriverST.ino.partitions.bin` | 指定新分区表 |
| `YES=1` | 关 | 跳过 `yes` 确认 |
| `BAUD` | `921600` | 串口波特率。不稳定时改成 `460800` 或 `115200` |
| `PORT` | 自动查找 | 指定串口，作用和第一个参数相同 |
| `APP_BIN` | `./build/ServoDriverST.ino.bin` | 指定要刷的固件 |
| `ESPTOOL_VENV` | `~/.cache/esptool-venv` | 指定 esptool 虚拟环境 |

### 输出文件

- `backups/flash_backup_<时间>.bin` 和对应的 `.sha256`：整片 flash 备份。
- `backups/partitions_<时间>.bin`：刷写前板上的分区表。
- `backups/otadata_<时间>.bin`：刷写前板上的 otadata。
- `build/flash_<时间>.log`：本次刷写的完整日志。

`backups/` 不要提交。备份里有 NVS 区，可能存着 WiFi 配置。

## 4. 回滚

把备份原样写回地址 0，板子就会恢复到刷写前的状态，包括 bootloader、分区表和原来的 SC 固件：

```sh
~/.cache/esptool-venv/bin/esptool.py --chip esp32 --port /dev/cu.usbserial-XXXX \
  write_flash 0 "backups/flash_backup_<时间>.bin"
```

刷写成功后，脚本最后会打印一条已经填好串口和备份路径的回滚命令，直接复制执行即可。

## 5. 刷写后验证

1. 板子重启后，热点 `ESP32_DEV` 和网页 `http://192.168.4.1` 应该能恢复访问。
2. 字节序是否修好：先用 USB 串口转发读一次位置，再看网页上的 Position。两边读数应该一致，例如都是 1043。如果网页还显示字节对调后的值（例如 4868），说明刷写没有生效。
3. 回到仓库根目录跑 SDK 测试：`python3 -m pytest waveshare-st3215`。

## 6. 常见问题

| 现象 | 原因和处理 |
|---|---|
| `zsh: permission denied:`（冒号后面为空） | 手动复制命令时，`$CLI` 这类变量没有定义。直接运行脚本，或者复制日志里已经展开的命令 |
| `Bad CPU type in executable` | 用到了核心自带的 x86_64 esptool。用 `build.sh` 编译就不会出现 |
| `unbound variable` | 用 bash 3.2 跑了自己改过的脚本，变量后面紧跟着中文标点。把变量写成 `${VAR}` |
| 卡在 `Connecting...` | 自动复位没有成功。按住板上的 BOOT 键，再按一下 EN 键，然后重新运行 |
| 写入中途报错 | 降低波特率，例如 `BAUD=115200 ./flash.sh`。写入失败时板子可能起不来，用备份回滚 |
| `串口 ... 正被占用` | 关掉 SDK、串口监视器或 Arduino IDE 后重试 |
| `找到多个串口` | 把要用的串口作为第一个参数传入 |

## 7. 分区表必须带 MD5

esp32 核心 2.0.17 编出的固件要求分区表里有 MD5 校验项。微雪出厂的 SC 固件分区表没有，只写 `0x10000` 后固件会在开机时报 `No MD5 found in partition table`，然后在 `esp_ota_get_running_partition` 断言失败并不停重启。

`flash.sh` 和 `flash.ps1` 在第 2 步用 `check_partitions.py` 比较板上分区表和新分区表：

- 板上有 MD5：只写 `0x10000`。
- 板上没有 MD5，且 nvs、otadata、所有应用分区的位置和大小都一致：把新分区表一起写到 `0x8000`，确认提示里会写明。
- 板上没有 MD5，且布局不一致：停止，不写入。

手动处理时，把编译产物里的分区表写到 `0x8000`。新旧分区表的 nvs、otadata、app0、app1 位置相同，只有 `0x290000` 之后不同（旧的是 eeprom + spiffs，新的是 spiffs + coredump），固件用不到这两块。

```powershell
py -3 -m esptool --chip esp32 --port COM3 write-flash 0x8000 "build\ServoDriverST.ino.partitions.bin"
```

## 8. Windows：build.ps1 和 flash.ps1

依赖：`winget install ArduinoSA.CLI`，`py -3 -m pip install esptool`。`build.ps1` 首次运行会装 esp32 核心 2.0.17 和依赖库，下载约 900 MB，中途断开就重新运行。

```powershell
.\build.ps1                       # 编译，产物在 .\build\
.\flash.ps1 -DryRun               # 只打印命令
.\flash.ps1 -BackupOnly           # 只检查和备份整片 flash
.\flash.ps1 -Port COM3            # 检查、备份、确认后写 0x10000 并校验
```

步骤和 `flash.sh` 相同，也会在板上分区表没有 MD5 时自动连分区表一起写。

## 9. 注意

- 原始源码在 `ServoDriverST.ino` 里写死了一个手机热点的 STA 账号和密码，入库前已换成占位符 `YOUR_WIFI_SSID` / `YOUR_WIFI_PASSWORD`。默认是 AP 模式（`DEFAULT_WIFI_MODE 1`），用不到这两项。要用 STA 模式时，只在本地改，不要提交真实密码。
- 网页上的 Set Middle Position、Set Servo Mode、Set ID 会写舵机的 EPROM，不要随手点。
- 方案 1 不改 bootloader，只在必要时改分区表。要完整刷 bootloader（方案 2）需要另外评估，本脚本不支持。
