# 项目记忆

路径：Windows 上是 `C:\Users\wangl\Downloads\waveshare-servo`，macOS 上是 `/Users/sm4299/Downloads/bryan/waveshare-servo`。原来的 `C:\Users\wangl\Downloads\STServo_Python` 已空，当时被工作区占用删不掉。

GitHub：`https://github.com/kevinwangl/waveshare-servo`，**公开仓库**。不要提交密码、热点账号、flash 备份。

## 目录

- `STServo_Python`：协议库，PyPI 名和导入名都是 `waveshare-st3215-protocol` / `waveshare_st3215_protocol`（0.1.0 的导入名是 `scservo_sdk`，0.2.0 起改成一致）。源码已移出失效的 `stservo-env`，该虚拟环境已删除。`STservo_sdk` 不打包。
- `waveshare-st3215`：应用 SDK，导入名 `waveshare_st3215`。Windows 本机已 `pip install -e`。已上传 PyPI，见下。
- `docs/使用说明.md`：连接、刷固件、局域网配置、Python 用法、常见问题。
- `waveshare-st3215/docs/集成指南.md`：SDK 集成说明（安装、接口、单位、并发、错误、限制）。`waveshare-st3215/examples/` 有 4 个示例。2026-12-10 已上传 PyPI：`waveshare-st3215` 0.1.0 和协议库 `waveshare-st3215-protocol` 0.1.0；0.2.0 也已上传（导入名改为一致，修复打开串口复位）（原名 `stservo-sdk` 已改名，因为容易被当成飞特官方包），MIT，作者 kevinwangl。`pip install waveshare-st3215` 会带上协议库。协议库源自飞特官方 FTServo_Python（MIT，Copyright 2024 ftservo），LICENSE 保留了原版权行。0.2.0 起导入名不再和官方 `ftservo-python-sdk` 的 `scservo_sdk` 冲突，可共存。重发要改版本号，同一版本不能重传。PyPI token 已换新，用户要求放在 macOS 本机 `~/.pypirc`（权限 600，仓库外），上传用 `../.venv/bin/python -m twine upload dist/*`。不要把 token 写进仓库里的文件，也不要在对话里显示。仓库根目录没有 LICENSE（固件和 3D 模型的许可不明），只有两个包各自带 LICENSE。
- `docs/ST3215_SDK方案.md`：应用 SDK 方案（设计记录，现状以使用说明为准）。应用入口用全名 `Waveshare`，不用 `WS`。
- `docs/固件改造方案.md`：`st-bridge-1` 固件改造方案、刷写记录、验证结果和待办。
- `hardware/3d/`：`ST3215.step`、`Servo_Driver_with_ESP32.step`，从下载目录的 `ST3215-3D`、`Servo_Driver_with_ESP32_STEP` 复制，内容未改。
- `STServo_Python/examples/`：只留 `sms_sts`（ST3215 用的协议）和 `waveshare_board`。`scscl` 示例和 `requirements.txt` 已删（2026-12-10）。`sms_sts/change_id.py` 要加 `--force` 才运行，因为会写 EPROM。
- `STServo_Python/examples/waveshare_board/`：只读诊断脚本 `serial_read.py`、`wifi_read.py`（原 `test_servo.py`、`test_waveshare.py`）。
- 2026-12-05 整理：`ST Servo/` 改名为 `firmware/`（目录名带空格，shell 里容易出错）。
- `firmware`：控制板固件。`ServoDriverST/` 原是微雪 ST 出厂固件源码，已改成 `st-bridge-1`。`SCServo/` 是飞特 Arduino 库。macOS 用 `build.sh`、`flash.sh`，Windows 用 `build.ps1`、`flash.ps1`，`check_otadata.py` 判断启动分区，用法见 `firmware/README.md`。产物在 `firmware/build/`，备份在 `firmware/backups/`，都被 git 忽略。
- 局域网 WiFi 账号密码放在 `firmware/ServoDriverST/wifi_config.h`，被 git 忽略，模板是 `wifi_config.example.h`。源码里不留真实账号密码。
- 2026-12-10 清理：删了旧的 `ST Servo/` 目录和空壳 `PreferencesConfig.h`。macOS 上虚拟环境在项目根目录 `.venv`（git 忽略），不要放到 `~/.cache`。

## 硬件

- 微雪 Servo Driver with ESP32。芯片 ESP32-D0WD-V3（rev 3.1），4MB flash，MAC `48:9d:31:e8:7d:d0`。USB 是 CP210x，Windows 上为 COM3，macOS 上为 `/dev/cu.usbserial-*` 或 `/dev/cu.SLAB_USBtoUART`。热点 `ESP32_DEV`，密码 `12345678`，地址 `http://192.168.4.1`。
- 舵机 ST3215，ID 1，型号 777，协议 `sms_sts`，小端。0–4095 步对应 0°–360°。
- 串口转发：电脑到板子 115200，板子到舵机 1000000。打开串口要把 DTR、RTS 置低，否则 ESP32 复位。
- 角度限位曾被 SC 大端写坏，已恢复为 0 和 4095。
- 2026-12-05 已在 Windows 上刷 `st-bridge-1`：写了 `0x10000` 应用和 `0x8000` 分区表，bootloader 未动。刷写前整片备份在 `firmware/backups/flash_backup_20261205_162530.bin`（原 SC 固件，SHA256 `37a6d628…a4c904`）。回滚：`py -3 -m esptool --chip esp32 --port COM3 write-flash 0 <备份>`。
- 字节序已修好：串口读 2053 步，网页 `/readSTS` 也显示 2053。

## 固件 st-bridge-1

- 开机扫描舵机后自动打开 USB 转发并一直开着，热点照开。TCP 8888 原样转发舵机包。`/api/info` 返回 `{"version":"st-bridge-1","bridge_port":8888,...}`。
- 局域网：热点一直开着（AP+STA）。`wifi_config.h` 里有 `STA_SSID` 时同时连局域网，注册 mDNS `st-bridge.local`（HTTP 80、TCP 8888），断线自动重连。只支持 2.4GHz。没有配置文件就只开热点。`/api/info` 多了 `mdns`、`sta_connected`。版本号仍是 `st-bridge-1`。2026-12-10 已刷入并在 Mac 上验证：板子加入公司局域网，IP 由路由器分配，`st-bridge.local` 解析正常，SDK 走 TCP 通道 ping 返回 777。热点在加局域网后没有重新实测，断线重连也没测。
- `BUS.h`：互斥锁管 `Serial1`，回包发给最后发数据的一路。用户要求：两路都能连，不需要同时控制。
- 后台轮询只在转发空闲 500ms 以上时读舵机。网页 `/cmd` 先拿锁。舵机 `IOTimeOut` 改为 10ms。
- USB 不输出调试文字（`DEBUG_SERIAL 0`），USB JSON 命令已删。
- 已删写 EPROM 的功能：网页 cmd 1/9–1/16（设中位、改模式、改 ID、转发开关）。不要加回来。
- esp32 核心 2.0.17 要求分区表带 MD5。出厂 SC 分区表没有，只写 `0x10000` 会开机断言失败并循环重启（灯一直亮，看不出来），要再写 `0x8000` 分区表。`flash.sh` 和 `flash.ps1` 用 `check_partitions.py` 自动判断，没有 MD5 且布局一致时连分区表一起写。
- macOS 脚本 2026-12-10 已在 Mac 上真机刷过两次（`YES=1 ./flash.sh`，写入后摘要校验通过）。`build.sh`、`flash.sh` 已设可执行位。`.gitattributes` 让 `.sh` 保持 LF。
- 编译环境（Windows）：arduino-cli 1.6.0（winget `ArduinoSA.CLI`），核心 `esp32:esp32@2.0.17`（官方索引），esptool 5.7.0（pip，命令用连字符如 `write-flash`）。应用约 820KB，占 62%。核心下载约 900MB，GitHub 下载常断，要重试。
- 编译环境（macOS arm64）：arduino-cli 1.6.0 用 Arduino IDE 自带的，核心 `esp32:esp32@2.0.17-cn`，esptool 用 `~/.cache/esptool-venv` 里的 4.5.1。加了局域网功能后应用约 848KB，占 64%。
- macOS 自带 bash 3.2：`set -u` 下空数组要写 `${arr[@]+"${arr[@]}"}`；变量后紧跟中文标点要写 `${VAR}`。
- PowerShell 把脚本经管道送给 `py -3 -` 会把中文变成 `?`，含中文的 Python 脚本要先写成文件再运行。

## API

- 串口：`Waveshare.open()` 或 `Waveshare.open("COM3")`。
- WiFi：`Waveshare.open(mode="wifi")` 连热点（host 默认 `192.168.4.1`）；局域网用 `Waveshare.open(mode="wifi", host="st-bridge.local")`。SDK 先用 `getaddrinfo(AF_INET)` 把名字解析成 IPv4（macOS 解析 `.local` 会为 AAAA 白等约 5 秒），网页请求不走 `HTTP_PROXY`（本机设了 `127.0.0.1:7890`，会返回 502）。新固件走 TCP 原始包通道（`bridge.py` 的 `TcpPortHandler`），所有操作和串口相同，`ping()` 返回 777。旧固件没有 `/api/info`，退回网页点动 `WifiDriver`。
- `action()` 和 `sync_move()` 是广播，发完等 20ms 再返回，否则马上查 moving 会读到 0。
- `zero_deg`、`invert` 只在软件里生效，不写 EPROM。不要改 ID、波特率、中位校准、轮模式、步进模式。
- `Waveshare` 支持 `with`，退出自动 `close()`。SDK 不是线程安全的（没有锁），已写进集成指南。`read().angle_deg` 返回实际角度，不反向应用 `zero_deg`/`invert`。加速度固定 50。
- 串口 `open()` 会等板子开机扫描结束：反复 ping 舵机 1，最多 5 秒（`ready_timeout`、`probe_id`），超时不报错。根因（2026-12-10 串口抓开机输出确认）：板子自动复位电路 RTS→EN、DTR→GPIO0。macOS/Linux 打开串口时驱动把 DTR、RTS 都置高，pyserial 的 open() 再先清 DTR、后清 RTS，中间一瞬间 DTR 低、RTS 高 = 复位波形，ESP32 打印 `rst:0x1 (POWERON_RESET),boot:0x13`。一次 ioctl（TIOCMBIC）同时清两根线就不复位，已在 `transport.open_serial` 修复，打开后首次 ping 约 14ms（之前要 2.2s）。其他串口工具（screen、miniterm、Arduino 串口监视器）仍会复位板子。没接舵机 1 时每次打开多等 5 秒。
- 待处理：`sync_move` 忽略每个舵机的 `zero_deg`、`invert`；缺状态字节（0x41）解析、RESET（0x0A）、SYNC READ（0x82）。
- 待决定：`.kiro/steering` 是否继续公开；`firmware/SCServo/examples/` 是否保留；固件里没用的 ESP-NOW 主从功能；旧固件兼容代码（`wifi.py` 的 `WifiDriver`、`test_hardware_wifi.py`）；WiFi 硬件测试写死 `192.168.4.1`，局域网下跑不了。

## 稳定性测试（2026-12-10）

- 方案在 `docs/测试方案.md`。`pytest -m stability` 才运行稳定性用例（默认不跑），让舵机运动的要加 `--confirm-motion`。WiFi 地址用 `WAVESHARE_HOST=st-bridge.local`，只测一种连接用 `WAVESHARE_MODES=serial|wifi`。报告存 `waveshare-st3215/reports/`（git 忽略）。
- 根因和修复：WiFi 省电模式让局域网延迟高（固件 `WiFi.setSleep(false)`）；回包没有序号，超时后晚到的回包会被下一个请求当成自己的，读到垃圾角度（SDK 超时后进入 0.6 s 静默期丢弃数据，WiFi 超时重发一次，`read()` 检查数值范围）；板子掉线后不重连（固件每 10 s 主动重连）。`Waveshare` 加了线程锁。
- `servo.ping()` 是两次总线往返；WiFi 单次往返中位数约 15 ms。macOS 上 `curl` 访问 `st-bridge.local` 会因 AAAA 查询等 5 秒，要用 `-m 10` 或直接用 IP。
- `/api/info` 新增 `sta_disconnects`、`sta_last_reason`、`rssi`、`uptime_s`、`free_heap`、`min_free_heap`，可用来发现掉线、意外重启和内存泄漏。
- 固件 TCP 8888 只保留一个客户端，新连接顶替旧连接。
- 2026-12-10 稳定性测试已跑：故障注入、运动类、恢复、2 小时长稳（WiFi 只读 1 小时 29855 次读取 0 失败，串口运动 1 小时 2876 次 0 失败，温度 ≤ 39 ℃）。未做：L-3（24 小时）、F-2 断网重连（用户决定先不测）、F-3 到 F-5、F-8、S-12。报告在 `docs/测试报告.md`。
- 舵机转动时温度寄存器（63）单次读数会跳变（串口抓包确认回包完整、校验正确，转动 30 秒约 3200 次读取有 9 次跳到 42–60 ℃，测试中见过 102/140/150；静止不出现），曾导致串口和 WiFi 硬件测试约每 5–12 遍偶发失败。2026-12-10 修复（0.2.3）：`read()` 不再检查温度范围；改为一次读 40–70 号寄存器（`readTxRx`，旧固件 `WifiDriver` 仍逐项读）；测试 `Safety` 连续 3 次超温才中止，`test_soak` 用 `sustained_max`。负载改按 BIT10 取符号（真机确认，和飞特官方 Arduino 库一致），电流仍按 BIT15。集成指南的线程安全说明已改为实际情况（单次请求加锁，`stop`/`wait_until_stopped` 多次请求不是原子的）。
- SDK 已发布到 0.2.3（PyPI，2026-12-14 上传）。`wait_until_stopped` 读到不动后隔 40 ms 再确认一次，因为 WiFi 上 action 后第一次读到 moving=0 不可信。
- `sta_disconnects=2`、`sta_last_reason=208` 是每次开机连局域网时就产生的（2026-12-29 复位后 99 秒即为 2，之后不再增加），不是运动测试期间掉线，之前的结论错误。208 = `WIFI_REASON_ASSOC_COMEBACK_TIME_TOO_LONG`（AP 启用 PMF，要求稍后再关联）。
- 2026-12-29：板子早上开机能用，下午 ping、80、8888 全不通，电源灯正常，复位后恢复。现场状态因复位丢失。12-30 复现（开机约 19.7 小时后，12:46–12:56 之间，之前 16 小时 30 秒探测和 3.5 小时 10 分钟探测都正常）：固件活着，手机连热点读 `/api/info` 显示 `sta_connected:true`、断线计数仍 2、rssi -54；局域网单播（ping、TCP 80/8888、单播 mDNS 查询）全不通，但组播 mDNS 查询（`dig @224.0.0.251 -p 5353 st-bridge.local`）板子仍会回应；单播 mDNS 查询（`dig @10.23.10.243 -p 5353`）超时，复位后同一命令 3/3 正常回应（对照已做）。即板子发送正常、收组播正常、收单播失败，AP 到板子的单播下行卡住（推测 AP 侧省电缓存状态错乱或 Block Ack 窗口错乱，广播不走这两者）。不会自己恢复，重新关联（复位）才恢复。DHCP 租期 10 天，排除。对策方向：固件定时单播探测网关，连续失败就重新关联。2026-12-30 14:29 已刷诊断固件（`firmware/ServoDriverST/NETDIAG.h`，版本号仍 `st-bridge-1`，备份 `firmware/backups/flash_backup_20261230_142208.bin`）：每 30 秒 ping 网关 3 次，连续 3 轮全丢就用混杂模式抓 20 秒空口帧（AP 发给本机的单播帧数、A-MPDU、重传、序号回退、信标 TIM 本机 AID 位、Block Ack/解除认证帧），然后重新关联；结果在 `/api/netdiag`，`/api/info` 新增 `sta_ip`、`bssid`、`channel`、`gw_fail_rounds`、`stalls`。正常基线：BSSID AP-A（`24:46:E4:…`）、信道 5、AID 1，20 秒 ping 20/20，AP 发给本机单播 550 帧全是 A-MPDU（QoS、加密），重传 17%，序号无回退，TIM 未置位。网络是 WPA2/WPA3 PSK，无门户认证。Mac 在 5GHz 157 信道。刷写时 921600、460800 都报串口噪声，115200 才成功。AP 是华为（OUI 24:46:E4），该 AP 的 2.4GHz 上只有板子一个客户端。
- 12-30 15:08 第一次抓到故障（开机 39 分钟，数据存 `waveshare-st3215/reports/netdiag_stall1_20261230.json`）：同一 BSSID/AID，RSSI -47，ping 0/20，AP 发给本机单播帧 0（连重传都没有），组播 164、信标 184 正常，TIM 未置位，无解除认证/Block Ack 管理帧。排除 BA 窗口错乱、密钥不同步、AP 省电缓存；剩"AP 不发"或"板子解不出 HT 帧"。重新关联 38 秒后恢复。
- 12-30 16:08 刷第三版：故障后先只重跑 DHCP（`esp_netif_dhcpc_stop/start`，不断 WiFi），不行再重新关联；结果在 `/api/netdiag` 的 `stall_log`（`fixed_by` 1=DHCP 修好，2=重新关联修好）。还统计 `ba_to_us` 等控制帧。Mac 端 `reports/netdiag_logger.sh`（nohup）每 2 分钟读一次，有变化就追加到 `reports/netdiag_*.jsonl`。
- 12-30 16:40 第二次故障（开机 33 分钟，数据 `reports/netdiag_stall2_20261230.json`）：同样 AP 发给本机单播 0、ping 0/20；`ba_to_us` 27（AP 仍在收、确认板子上行）。重跑 DHCP 1 秒拿到**新 IP 10.23.10.138**，但 ping 仍 0/3（排除 IP 层绑定表），重新关联 38 秒修好（`fixed_by`=2）。结论：华为 AP 对本机这个关联的单播下行卡住（上行、组播、控制帧正常），重新关联才清掉；板子 PHY 解不了 HT 的可能性低，因为重新关联不会重置 PHY。下一步验证：STA 只开 11b/g（关 HT 即无 A-MPDU/BA），看故障是否消失。
- 板子 IP 会变（重新 DHCP、重启 AP 后都换过：.243→.138→…→.19）。监控脚本已改为每轮用组播 mDNS 解析 `st-bridge.local`，日志带 `host=`。12-30 18:51 用户重启公司 WiFi，板子断线（原因 1/202/2/6/8/208）约 48 秒后自己重连，F-2 实际通过。
- 12-30 19:10 刷 11b/g 固件（`STA_DISABLE_11N` 默认 1，`/api/info` 的 `sta_11n:false`）。基线确认 `uni_ampdu`=0、`uni_mcs_max`=0、`ba_to_us`=0，ping 20/20，Mac ping 平均 7 ms。注意变量混杂：重启 WiFi 后板子换到另一台华为 AP AP-B（`28:80:8A:…`）、信道 13（之前是 AP-A（`24:46:E4:…`） 信道 5），这台 AP 上 11n 开着跑了约 18 分钟没出故障，时间太短不能下结论。要分清是"关 11n"还是"换 AP"起作用，需要在同一台 AP 上做 11n 开/关对照。
- 12-30 19:10 到 12-31 08:50 关 11n 跑了 13.7 小时：板子网关 ping 1638 轮 0 失败、`stalls` 0、断线 0、没重启，一直在 AP-B（`28:80:8A:…`）。Mac 监控 3 条失败都是脚本把 dig 的 "ID mismatch" 警告当成了 IP（已修，只取 IPv4 行）。对照实验用户决定先不做。
- 2026-12-31 08:56 刷稳定版 `fw_build`=`2026-12-31-stable`（`version` 仍 `st-bridge-1`，SDK 只看 `bridge_port`）：关 11n；网关探测 + 抓包 + 重新关联保留；`NETDIAG_TRY_DHCP` 默认 0（实测无效）。两个宏可在 `wifi_config.h` 覆盖。验证：`sta_11n:false`、基线 A-MPDU 0、SDK 局域网 ping 777。备份 `firmware/backups/flash_backup_20261231_085552.bin`。排查记录 `docs/局域网单播故障排查.md`（对外文档里不写公司 SSID，AP 只写 OUI）；监控脚本入库到 `firmware/tools/`。改动未提交。macOS `ping -t` 超时也返回 0，脚本要按收到的包数判断。Mac 上在跑 `waveshare-st3215/reports/monitor_board.sh`（nohup，每 30 秒记一次 ping 和 `/api/info`，日志同目录 `monitor_*.log`）。下次出问题先别复位：连热点 `ESP32_DEV` 读 `http://192.168.4.1/api/info`，区分固件卡死还是只有局域网断开。

## 测试

Windows 在 `waveshare-servo` 下执行 `py -3 -m pytest waveshare-st3215`，macOS 用 `.venv/bin/python -m pytest waveshare-st3215`（系统 Python 没有 pytest 和 pyserial）。Windows 最近一次完整跑（电脑连着 `ESP32_DEV`）：54 项通过，3 项跳过（旧固件网页点动测试）。macOS 2026-12-10：46 项通过，13 项跳过（WiFi 硬件测试，Mac 没连热点），串口硬件测试 10 项全过。`test_hardware.py` 串口和 WiFi 各跑一遍，结束时舵机回到本轮开始的角度。舵机停放位置用 180°。
