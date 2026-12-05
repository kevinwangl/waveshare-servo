#!/usr/bin/env bash
# 编译 ServoDriverST 固件，只编译，不刷写。
# 用法：./build.sh            产物输出到 ./build/，完整日志在 ./build/build.log
#       OUT_DIR=/path ./build.sh
#       VERBOSE=1 ./build.sh  同时打印 arduino-cli 内部的每条 gcc/esptool 命令
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

BUILD_DIR="${BUILD_DIR:-/tmp/sds-build}"
OUT_DIR="${OUT_DIR:-$SCRIPT_DIR/build}"
mkdir -p "$OUT_DIR"
LOG_FILE="$OUT_DIR/build.log"

# 终端和日志文件同时输出。
exec > >(tee "$LOG_FILE") 2>&1

# 打印并执行命令。参数按 shell 规则转义，可直接复制重跑。
# 命令行写到 stderr，避免混进被管道或 $(...) 读取的输出。
run() {
  {
    printf '[%s] (cwd: %s) $' "$(date '+%H:%M:%S')" "$PWD"
    printf ' %q' "$@"
    printf '\n'
  } >&2
  "$@"
}

# arduino-cli：优先用 PATH 里的，否则用 Arduino IDE 自带的。
CLI="${ARDUINO_CLI:-$(command -v arduino-cli || true)}"
if [[ -z "$CLI" ]]; then
  CLI="/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli"
fi
if [[ ! -x "$CLI" ]]; then
  echo "找不到 arduino-cli，可用 ARDUINO_CLI=/path/to/arduino-cli 指定" >&2
  exit 1
fi

CONFIG="${ARDUINO_CONFIG:-$HOME/.arduinoIDE/arduino-cli.yaml}"
CONFIG_ARGS=()
[[ -f "$CONFIG" ]] && CONFIG_ARGS=(--config-file "$CONFIG")

CORE_CN="esp32:esp32@2.0.17-cn"   # 国内镜像版，需要 arduino-cli.yaml 里配好镜像索引
CORE_OFFICIAL="esp32:esp32@2.0.17" # 官方版，索引是下面的 INDEX_URL
INDEX_URL="https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json"
# 3.x 的 ESP-NOW 回调签名不兼容，固定 2.0.17。
FQBN="esp32:esp32:esp32:FlashMode=dio,FlashFreq=40,PartitionScheme=default"

# 空数组展开写法兼容 macOS 自带的 bash 3.2（set -u 下 "${arr[@]}" 为空会报错）。
cli() { run "$CLI" ${CONFIG_ARGS[@]+"${CONFIG_ARGS[@]}"} "$@"; }

echo "执行目录：$SCRIPT_DIR"
echo "arduino-cli：$CLI"
echo "配置文件：${CONFIG_ARGS[1]:-（未使用）}"
echo "产物目录：$OUT_DIR"
echo

# 依赖检查：缺什么装什么。已装 2.0.17-cn 或 2.0.17 任一个就直接用。
CORES_INSTALLED="$(cli core list)"
if grep -qE "^esp32:esp32 +2\.0\.17-cn " <<<"${CORES_INSTALLED}"; then
  echo "esp32 核心：2.0.17-cn（已安装）"
elif grep -qE "^esp32:esp32 +2\.0\.17 " <<<"${CORES_INSTALLED}"; then
  echo "esp32 核心：2.0.17（已安装）"
elif [[ ${#CONFIG_ARGS[@]} -gt 0 ]]; then
  echo "安装 ${CORE_CN}（使用 ${CONFIG} 里的镜像索引）..."
  cli core update-index
  cli core install "${CORE_CN}"
else
  echo "安装 ${CORE_OFFICIAL}（官方索引）..."
  cli core update-index --additional-urls "${INDEX_URL}"
  cli core install "${CORE_OFFICIAL}" --additional-urls "${INDEX_URL}"
fi
LIBS_INSTALLED="$(cli lib list)"
for lib in "Adafruit SSD1306" "Adafruit NeoPixel"; do
  name="${lib%@*}"
  if ! grep -qF "$name " <<<"$LIBS_INSTALLED"; then
    echo "安装库 $lib ..."
    cli lib install "$lib"
  fi
done

# 核心自带的 esptool 是 x86_64，Apple Silicon 无 Rosetta 时跑不起来，改用 Python 版。
EXTRA_PROPS=()
if [[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]]; then
  VENV="${ESPTOOL_VENV:-$HOME/.cache/esptool-venv}"
  if [[ ! -x "$VENV/bin/esptool.py" ]]; then
    echo "安装 esptool 4.5.1 到 $VENV ..."
    run python3 -m venv "$VENV"
    run "$VENV/bin/pip" install -q "esptool==4.5.1"
  fi
  EXTRA_PROPS=(
    --build-property "tools.esptool_py.path=$VENV/bin"
    --build-property "tools.esptool_py.cmd=esptool.py"
  )
fi

VERBOSE_ARGS=()
[[ "${VERBOSE:-0}" == "1" ]] && VERBOSE_ARGS=(--verbose)

echo
echo "开始编译 ..."
cli compile \
  --fqbn "$FQBN" \
  --library "$SCRIPT_DIR/SCServo" \
  --build-path "$BUILD_DIR" \
  --output-dir "$OUT_DIR" \
  ${EXTRA_PROPS[@]+"${EXTRA_PROPS[@]}"} \
  ${VERBOSE_ARGS[@]+"${VERBOSE_ARGS[@]}"} \
  "$SCRIPT_DIR/ServoDriverST"

echo
echo "产物目录：$OUT_DIR"
ls -l "$OUT_DIR"
echo "完整日志：$LOG_FILE"
