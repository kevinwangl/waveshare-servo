# 编译 ServoDriverST 固件，只编译，不刷写。Windows 版，步骤和 build.sh 相同。
# 用法：.\build.ps1             产物输出到 .\build\，完整日志在 .\build\build.log
#       .\build.ps1 -Verbose    同时打印 arduino-cli 内部的每条 gcc/esptool 命令
[CmdletBinding()]
param(
    [string]$OutDir = "",
    [string]$BuildDir = ""
)
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $OutDir) { $OutDir = Join-Path $ScriptDir "build" }
if (-not $BuildDir) { $BuildDir = Join-Path $env:TEMP "sds-build" }
Set-Location $ScriptDir

$Core = "esp32:esp32@2.0.17"   # 3.x 的 ESP-NOW 回调签名不兼容，固定 2.0.17
$Fqbn = "esp32:esp32:esp32:FlashMode=dio,FlashFreq=40,PartitionScheme=default"
$IndexUrl = "https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json"
$Libs = @("Adafruit SSD1306", "Adafruit NeoPixel")

New-Item -ItemType Directory -Force $OutDir | Out-Null
$LogFile = Join-Path $OutDir "build.log"
Start-Transcript -Path $LogFile -Force | Out-Null

function Run {
    param([string]$Exe, [string[]]$Arguments)
    Write-Host ("[{0}] (cwd: {1}) > {2} {3}" -f (Get-Date -Format HH:mm:ss), (Get-Location), $Exe, ($Arguments -join " "))
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "命令失败（退出码 $LASTEXITCODE）：$Exe $($Arguments -join ' ')" }
}

try {
    $Cli = (Get-Command arduino-cli -ErrorAction SilentlyContinue).Source
    if (-not $Cli) { $Cli = "C:\Program Files\Arduino CLI\arduino-cli.exe" }
    if (-not (Test-Path $Cli)) { throw "找不到 arduino-cli，先执行 winget install ArduinoSA.CLI" }
    Write-Host "执行目录：$ScriptDir"
    Write-Host "arduino-cli：$Cli"
    Write-Host "产物目录：$OutDir"

    $urls = & $Cli config get board_manager.additional_urls 2>$null
    if (-not ($urls -match [regex]::Escape($IndexUrl))) {
        Run $Cli @("config", "add", "board_manager.additional_urls", $IndexUrl)
    }
    if (-not ((& $Cli core list) -match "^esp32:esp32\s+2\.0\.17\s")) {
        Write-Host "安装 $Core ..."
        Run $Cli @("core", "update-index")
        Run $Cli @("core", "install", $Core)
    }
    $installed = (& $Cli lib list) -join "`n"
    foreach ($lib in $Libs) {
        if ($installed -notmatch [regex]::Escape("$lib ")) {
            Write-Host "安装库 $lib ..."
            Run $Cli @("lib", "install", $lib)
        }
    }

    $compileArgs = @(
        "compile", "--fqbn", $Fqbn,
        "--library", (Join-Path $ScriptDir "SCServo"),
        "--build-path", $BuildDir,
        "--output-dir", $OutDir
    )
    if ($VerbosePreference -eq "Continue") { $compileArgs += "--verbose" }
    $compileArgs += (Join-Path $ScriptDir "ServoDriverST")
    Write-Host "`n开始编译 ..."
    Run $Cli $compileArgs

    Write-Host "`n产物目录：$OutDir"
    Get-ChildItem $OutDir -Filter "ServoDriverST.ino.*" | Format-Table Name, Length -AutoSize | Out-String | Write-Host
    Write-Host "完整日志：$LogFile"
}
finally {
    Stop-Transcript | Out-Null
}
