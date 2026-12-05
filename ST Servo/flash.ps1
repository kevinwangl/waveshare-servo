# 方案 1：刷应用固件到 0x10000，保留板子上现有的 bootloader。Windows 版，步骤和 flash.sh 相同。
# 板上分区表没有 MD5 校验项时（微雪出厂 SC 固件就是这样），新固件开机会断言失败，
# 这时在 nvs、otadata、应用分区位置都不变的前提下，把新分区表一起写到 0x8000。
# 步骤：检查芯片 -> 核对板上分区表和 otadata -> 备份整片 flash -> 确认 -> 写入 -> 校验。
#
# 用法：.\flash.ps1                 自动找 CP210x 串口
#       .\flash.ps1 -Port COM3
#       .\flash.ps1 -DryRun         只打印命令，不连板子
#       .\flash.ps1 -BackupOnly     只做检查和备份，不写入
#       .\flash.ps1 -Yes            跳过人工确认
#       .\flash.ps1 -Baud 460800    921600 不稳定时降速
#
# 回滚：py -3 -m esptool --chip esp32 --port COM3 write-flash 0 backups\<备份文件>.bin
param(
    [string]$Port = "",
    [int]$Baud = 921600,
    [string]$AppBin = "",
    [string]$PartBinNew = "",
    [switch]$DryRun,
    [switch]$BackupOnly,
    [switch]$Yes
)
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $AppBin) { $AppBin = Join-Path $ScriptDir "build\ServoDriverST.ino.bin" }
if (-not $PartBinNew) { $PartBinNew = Join-Path $ScriptDir "build\ServoDriverST.ino.partitions.bin" }
$WritePart = $false
Set-Location $ScriptDir

$AppOffset = 0x10000
$FlashSize = 4MB
$BackupDir = Join-Path $ScriptDir "backups"
$LogDir = Join-Path $ScriptDir "build"
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$GenPart = Join-Path $env:LOCALAPPDATA "Arduino15\packages\esp32\hardware\esp32\2.0.17\tools\gen_esp32part.py"
New-Item -ItemType Directory -Force $BackupDir, $LogDir | Out-Null
$LogFile = Join-Path $LogDir "flash_$Stamp.log"
Start-Transcript -Path $LogFile -Force | Out-Null

function Die([string]$Message) { throw "错误：$Message" }

# 打印并执行命令，返回输出。esptool 把进度写到 stderr，这里一起收集。
function Run {
    param([string[]]$Arguments)
    Write-Host ("[{0}] (cwd: {1}) > py -3 {2}" -f (Get-Date -Format HH:mm:ss), (Get-Location), ($Arguments -join " "))
    if ($DryRun) { return "" }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $output = & py -3 @Arguments 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $previous
    $text = ($output -join "`n")
    Write-Host $text
    if ($code -ne 0) { Die "命令失败（退出码 $code）：py -3 $($Arguments -join ' ')" }
    return $text
}

function SizeBytes([string]$Value) {
    $v = $Value.Trim()
    if ($v.EndsWith("K")) { return [int64]$v.TrimEnd("K") * 1KB }
    if ($v.EndsWith("M")) { return [int64]$v.TrimEnd("M") * 1MB }
    return [Convert]::ToInt64($v, $(if ($v.StartsWith("0x")) { 16 } else { 10 }))
}

function ToInt([string]$Value) {
    $v = $Value.Trim()
    if ($v.StartsWith("0x")) { return [Convert]::ToInt64($v.Substring(2), 16) }
    return [int64]$v
}

try {
    Write-Host "执行目录：$ScriptDir"
    if ($DryRun) { Write-Host "DryRun：只打印命令，不连接板子" }

    # --- esptool ---
    & py -3 -m esptool version *> $null
    if ($LASTEXITCODE -ne 0) {
        if ($DryRun) { Write-Host "未安装 esptool，演练时跳过" } else { Die "未安装 esptool，先执行 py -3 -m pip install esptool" }
    }

    # --- 固件文件 ---
    if (-not $BackupOnly) {
        if (-not (Test-Path $AppBin)) { Die "找不到固件 $AppBin，先运行 .\build.ps1" }
        if (-not (Test-Path $PartBinNew)) { Die "找不到分区表 $PartBinNew，先运行 .\build.ps1" }
        Write-Host "分区表：$PartBinNew"
        $AppSize = (Get-Item $AppBin).Length
        Write-Host "固件：$AppBin（$AppSize 字节）"
        if (-not $DryRun) {
            $info = Run @("-m", "esptool", "--chip", "esp32", "image-info", $AppBin)
            if ($info -notmatch "(?i)validation hash: .*\(valid\)") { Die "固件镜像校验失败" }
        }
    }

    # --- 串口 ---
    if (-not $Port) {
        $candidates = @(Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match "CP210x.*\((COM\d+)\)" } |
            ForEach-Object { [regex]::Match($_.Name, "\((COM\d+)\)").Groups[1].Value })
        if ($candidates.Count -eq 1) { $Port = $candidates[0] }
        elseif ($candidates.Count -eq 0) {
            if ($DryRun) { $Port = "COM_DRYRUN" } else { Die "没找到 CP210x 串口，请插上板子，或用 -Port 指定" }
        }
        else { Die "找到多个串口：$($candidates -join ', ')，请用 -Port 指定" }
    }
    Write-Host "串口：$Port，波特率：$Baud"
    if (-not $DryRun) {
        try {
            $probe = New-Object System.IO.Ports.SerialPort $Port
            $probe.DtrEnable = $false
            $probe.RtsEnable = $false
            $probe.Open()
            $probe.Close()
        }
        catch { Die "串口 $Port 打不开或正被占用，请关闭 SDK、串口监视器或 Arduino IDE：$($_.Exception.Message)" }
    }

    $Esp = @("-m", "esptool", "--chip", "esp32", "--port", $Port, "--baud", "$Baud", "--before", "default-reset", "--after", "no-reset")

    # --- 1. 芯片和 flash 大小 ---
    Write-Host "`n== 1/5 检查芯片 =="
    $flashInfo = Run ($Esp + @("flash-id"))
    if (-not $DryRun -and $flashInfo -notmatch "Detected flash size: 4MB") { Die "flash 不是 4MB，停止" }

    # --- 2. 核对板上分区表和 otadata ---
    Write-Host "`n== 2/5 核对板上分区表和 otadata =="
    $PartBin = Join-Path $BackupDir "partitions_$Stamp.bin"
    Run ($Esp + @("read-flash", "0x8000", "0xC00", $PartBin)) | Out-Null
    if (-not $DryRun) {
        if (-not (Test-Path $GenPart)) { Die "找不到 $GenPart，先运行 .\build.ps1 安装 ESP32 核心" }
        $csv = Run @($GenPart, $PartBin)
        $rows = @($csv -split "`n" | Where-Object { $_ -and -not $_.StartsWith("#") } | ForEach-Object {
            $f = $_.Split(",")
            if ($f.Count -ge 5) { [pscustomobject]@{ Name = $f[0].Trim(); Type = $f[1].Trim(); SubType = $f[2].Trim(); Offset = $f[3].Trim(); Size = $f[4].Trim() } }
        })
        $app = $rows | Where-Object { $_.Type -eq "app" -and (ToInt $_.Offset) -eq $AppOffset } | Select-Object -First 1
        if (-not $app) { Die "0x10000 处没有应用分区，不能用方案 1" }
        $appBytes = SizeBytes $app.Size
        if (-not $BackupOnly -and $AppSize -gt $appBytes) { Die "固件 $AppSize 字节，超过应用分区 $appBytes 字节" }
        Write-Host "应用分区：0x10000，$($app.SubType)，$($app.Size)"

        $otaCount = @($rows | Where-Object { $_.Type -eq "app" -and $_.SubType -match "^ota_\d+$" }).Count
        $hasFactory = [int][bool]($rows | Where-Object { $_.Type -eq "app" -and $_.SubType -eq "factory" })
        $otadata = $rows | Where-Object { $_.Type -eq "data" -and $_.SubType -eq "ota" } | Select-Object -First 1
        if (-not $otadata) {
            $bootTarget = $(if ($hasFactory) { "factory" } else { "ota_0" })
            Write-Host "分区表里没有 otadata，bootloader 会启动 $bootTarget"
        }
        else {
            $OtaBin = Join-Path $BackupDir "otadata_$Stamp.bin"
            Run ($Esp + @("read-flash", $otadata.Offset, ("0x{0:X}" -f (SizeBytes $otadata.Size)), $OtaBin)) | Out-Null
            $bootTarget = (Run @((Join-Path $ScriptDir "check_otadata.py"), $OtaBin, "$otaCount", "$hasFactory")).Trim().Split("`n")[-1].Trim()
            Write-Host "otadata（$($otadata.Offset)）指向：$bootTarget"
        }
        if ($bootTarget -ne $app.SubType) {
            Die "bootloader 会启动 $bootTarget，不是 0x10000 处的 $($app.SubType)，写入后新固件不会运行，停止"
        }
        Write-Host "bootloader 会启动 0x10000 处的 $($app.SubType)"

        # 板上分区表没有 MD5 时，新固件开机会断言失败，要连新分区表一起写。
        if (-not $BackupOnly) {
            $partCheck = Run @((Join-Path $ScriptDir "check_partitions.py"), $PartBin, $PartBinNew)
            if ($partCheck -match "board_md5=0") {
                if ($partCheck -notmatch "layout_match=1") {
                    Die "板上分区表没有 MD5，而且 nvs、otadata 或应用分区的位置和新分区表不同，不能自动处理，停止"
                }
                $WritePart = $true
                Write-Host "板上分区表没有 MD5，会把新分区表一起写到 0x8000（nvs、otadata、应用分区位置不变）"
            }
            else { Write-Host "板上分区表带 MD5，不改分区表" }
        }
    }

    # --- 3. 备份整片 flash ---
    Write-Host "`n== 3/5 备份整片 flash =="
    $Backup = Join-Path $BackupDir "flash_backup_$Stamp.bin"
    Run ($Esp + @("read-flash", "0", "$FlashSize", $Backup)) | Out-Null
    if (-not $DryRun) {
        $backupSize = (Get-Item $Backup).Length
        if ($backupSize -ne $FlashSize) { Die "备份大小 $backupSize，不是 $FlashSize" }
        $hash = (Get-FileHash $Backup -Algorithm SHA256).Hash.ToLower()
        "$hash  $(Split-Path $Backup -Leaf)" | Set-Content "$Backup.sha256" -Encoding ascii
        Write-Host "备份：$Backup"
        Write-Host "SHA256：$hash"
    }
    if ($BackupOnly) {
        Write-Host "`n只备份，未写入。"
        return
    }

    # --- 4. 确认 ---
    Write-Host "`n== 4/5 确认 =="
    $writeItems = @("0x10000", $AppBin)
    if ($DryRun) { $WritePart = $true }  # 演练时按出厂 SC 分区表（没有 MD5）打印命令
    if ($WritePart) {
        $writeItems = @("0x8000", $PartBinNew, "0x10000", $AppBin)
        Write-Host "将把 $PartBinNew 写入 $Port 的 0x8000，$AppBin 写入 0x10000，bootloader 不动。"
    }
    else { Write-Host "将把 $AppBin 写入 $Port 的 0x10000，bootloader 和分区表不动。" }
    if (-not $DryRun -and -not $Yes) {
        $answer = Read-Host "输入 yes 继续"
        if ($answer -ne "yes") { Die "已取消，未写入" }
    }

    # --- 5. 写入并校验 ---
    Write-Host "`n== 5/5 写入并校验 =="
    Run ($Esp + @("write-flash", "-z", "--flash-mode", "dio", "--flash-freq", "40m", "--flash-size", "4MB") + $writeItems) | Out-Null
    $Verify = @("-m", "esptool", "--chip", "esp32", "--port", $Port, "--baud", "$Baud", "--before", "default-reset", "--after", "hard-reset")
    Run ($Verify + @("verify-flash", "--flash-mode", "dio", "--flash-freq", "40m", "--flash-size", "4MB") + $writeItems) | Out-Null

    if ($DryRun) { Write-Host "`n演练结束，未连接板子，未写入任何内容。"; return }
    Write-Host "`n完成。板子已复位。"
    Write-Host "备份：$Backup"
    Write-Host "回滚：py -3 -m esptool --chip esp32 --port $Port write-flash 0 `"$Backup`""
    Write-Host "日志：$LogFile"
}
finally {
    Stop-Transcript | Out-Null
}
