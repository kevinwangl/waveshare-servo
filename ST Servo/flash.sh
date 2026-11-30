#!/usr/bin/env bash
# 方案 1：只刷应用固件到 0x10000，保留板子上现有的 bootloader 和分区表。
# 步骤：检查芯片 -> 核对板上分区表 -> 备份整片 flash -> 确认 -> 写入 -> 校验。
#
# 用法：./flash.sh                     自动找 CP210x 串口
#       ./flash.sh /dev/cu.usbserial-0001
#       DRY_RUN=1 ./flash.sh           只打印命令，不连板子
#       YES=1 ./flash.sh               跳过人工确认
#       BAUD=460800 ./flash.sh         921600 不稳定时降速
#       APP_BIN=/path/app.bin ./flash.sh
#
# 回滚：esptool.py --chip esp32 --port <PORT> write_flash 0 backups/<备份文件>.bin
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

APP_BIN="${APP_BIN:-${SCRIPT_DIR}/build/ServoDriverST.ino.bin}"
APP_OFFSET=0x10000
BAUD="${BAUD:-921600}"
FLASH_SIZE_BYTES=$((4 * 1024 * 1024))
BACKUP_DIR="${SCRIPT_DIR}/backups"
LOG_DIR="${SCRIPT_DIR}/build"
STAMP="$(date +%Y%m%d_%H%M%S)"
DRY_RUN="${DRY_RUN:-0}"

mkdir -p "${LOG_DIR}" "${BACKUP_DIR}"
LOG_FILE="${LOG_DIR}/flash_${STAMP}.log"
exec > >(tee "${LOG_FILE}") 2>&1

run() {
  {
    printf '[%s] (cwd: %s) $' "$(date '+%H:%M:%S')" "${PWD}"
    printf ' %q' "$@"
    printf '\n'
  } >&2
  if [[ "${DRY_RUN}" == "1" ]]; then
    return 0
  fi
  "$@"
}

die() { echo "错误：$*" >&2; exit 1; }

echo "执行目录：${SCRIPT_DIR}"
[[ "${DRY_RUN}" == "1" ]] && echo "DRY_RUN=1：只打印命令，不连接板子"

# --- esptool ---
VENV="${ESPTOOL_VENV:-${HOME}/.cache/esptool-venv}"
ESPTOOL="${VENV}/bin/esptool.py"
if [[ ! -x "${ESPTOOL}" ]]; then
  echo "安装 esptool 4.5.1 到 ${VENV} ..."
  run python3 -m venv "${VENV}"
  run "${VENV}/bin/pip" install -q "esptool==4.5.1"
fi
GEN_PART="${HOME}/Library/Arduino15/packages/esp32/hardware/esp32/2.0.17-cn/tools/gen_esp32part.py"

# --- 固件文件 ---
[[ -f "${APP_BIN}" ]] || die "找不到固件 ${APP_BIN}，先运行 ./build.sh"
APP_SIZE=$(stat -f %z "${APP_BIN}" 2>/dev/null || stat -c %s "${APP_BIN}")
echo "固件：${APP_BIN}（${APP_SIZE} 字节）"
if [[ "${DRY_RUN}" != "1" ]]; then
  run "${ESPTOOL}" --chip esp32 image_info "${APP_BIN}" | grep -q "Validation Hash: .*(valid)" \
    || die "固件镜像校验失败"
fi

# --- 串口 ---
PORT="${1:-${PORT:-}}"
if [[ -z "${PORT}" ]]; then
  CANDIDATES=()
  for dev in /dev/cu.usbserial* /dev/cu.SLAB_USBtoUART*; do
    [[ -e "$dev" ]] && CANDIDATES+=("$dev")
  done
  if [[ ${#CANDIDATES[@]} -eq 1 ]]; then
    PORT="${CANDIDATES[0]}"
  elif [[ ${#CANDIDATES[@]} -eq 0 ]]; then
    [[ "${DRY_RUN}" == "1" ]] && PORT="/dev/cu.usbserial-DRYRUN" \
      || die "没找到 CP210x 串口，请插上板子，或把串口作为参数传入"
  else
    die "找到多个串口：${CANDIDATES[*]}，请把要用的串口作为参数传入"
  fi
fi
echo "串口：${PORT}，波特率：${BAUD}"
if [[ "${DRY_RUN}" != "1" ]] && lsof "${PORT}" >/dev/null 2>&1; then
  die "串口 ${PORT} 正被占用，请关闭 SDK、串口监视器或 Arduino IDE"
fi

ESP=("${ESPTOOL}" --chip esp32 --port "${PORT}" --baud "${BAUD}" --before default_reset --after no_reset)

# --- 1. 芯片和 flash 大小 ---
echo
echo "== 1/5 检查芯片 =="
if [[ "${DRY_RUN}" == "1" ]]; then
  run "${ESP[@]}" flash_id
else
  FLASH_INFO="$(run "${ESP[@]}" flash_id)"
  echo "${FLASH_INFO}"
  grep -q "Detected flash size: 4MB" <<<"${FLASH_INFO}" || die "flash 不是 4MB，停止"
fi

# 分区大小（20K / 1M / 0x1000）换成字节数。
size_bytes() {
  case "$1" in
    *K) echo $(( ${1%K} * 1024 )) ;;
    *M) echo $(( ${1%M} * 1024 * 1024 )) ;;
    *)  echo $(( $1 )) ;;
  esac
}

# --- 2. 核对板上分区表和 otadata ---
# 0x10000 处必须是应用分区且放得下固件；otadata 必须让 bootloader 启动这个分区，
# 否则新固件写进去也不会运行。
echo
echo "== 2/5 核对板上分区表和 otadata =="
PART_BIN="${BACKUP_DIR}/partitions_${STAMP}.bin"
run "${ESP[@]}" read_flash 0x8000 0xC00 "${PART_BIN}"
if [[ "${DRY_RUN}" == "1" ]]; then
  # 演练时不知道板上的 otadata 位置，按 ST 出厂分区表打印命令。
  run "${ESP[@]}" read_flash 0xe000 0x2000 "${BACKUP_DIR}/otadata_${STAMP}.bin"
  run python3 "${SCRIPT_DIR}/check_otadata.py" "${BACKUP_DIR}/otadata_${STAMP}.bin" 2 0
else
  PART_CSV="$(run python3 "${GEN_PART}" "${PART_BIN}")"
  echo "${PART_CSV}"

  # 找起始地址等于 APP_OFFSET 的应用分区。
  APP_LINE=""
  while IFS=, read -r name type subtype offset size _flags; do
    [[ "${type}" == "app" ]] || continue
    if [[ "$((offset))" -eq "$((APP_OFFSET))" ]]; then
      APP_LINE="${name},${type},${subtype},${offset},${size}"
    fi
  done < <(grep -v '^#' <<<"${PART_CSV}")
  [[ -n "${APP_LINE}" ]] || die "${APP_OFFSET} 处没有应用分区，不能用方案 1"
  APP_SUBTYPE="$(cut -d, -f3 <<<"${APP_LINE}")"
  APP_PART_SIZE="$(cut -d, -f5 <<<"${APP_LINE}")"
  APP_PART_BYTES="$(size_bytes "${APP_PART_SIZE}")"
  [[ "${APP_SIZE}" -le "${APP_PART_BYTES}" ]] || die "固件 ${APP_SIZE} 字节，超过应用分区 ${APP_PART_BYTES} 字节"
  echo "应用分区：${APP_OFFSET}，${APP_SUBTYPE}，${APP_PART_SIZE}，放得下固件"

  OTA_COUNT="$(grep -cE '^[^#]*,app,ota_[0-9]+,' <<<"${PART_CSV}" || true)"
  HAS_FACTORY=0
  grep -qE '^[^#]*,app,factory,' <<<"${PART_CSV}" && HAS_FACTORY=1
  OTADATA_LINE="$(grep -E '^[^#]*,data,ota,' <<<"${PART_CSV}" || true)"

  if [[ -z "${OTADATA_LINE}" ]]; then
    # 没有 otadata：bootloader 启动 factory，没有 factory 时启动 ota_0。
    if [[ "${HAS_FACTORY}" == "1" ]]; then BOOT_TARGET=factory; else BOOT_TARGET=ota_0; fi
    echo "分区表里没有 otadata，bootloader 会启动 ${BOOT_TARGET}"
  else
    OTADATA_OFFSET="$(cut -d, -f4 <<<"${OTADATA_LINE}")"
    OTADATA_BYTES="$(size_bytes "$(cut -d, -f5 <<<"${OTADATA_LINE}")")"
    OTADATA_BIN="${BACKUP_DIR}/otadata_${STAMP}.bin"
    run "${ESP[@]}" read_flash "${OTADATA_OFFSET}" "${OTADATA_BYTES}" "${OTADATA_BIN}"
    BOOT_TARGET="$(run python3 "${SCRIPT_DIR}/check_otadata.py" "${OTADATA_BIN}" "${OTA_COUNT}" "${HAS_FACTORY}")" \
      || die "无法解析 otadata"
    echo "otadata（${OTADATA_OFFSET}）指向：${BOOT_TARGET}"
  fi
  [[ "${BOOT_TARGET}" == "${APP_SUBTYPE}" ]] \
    || die "bootloader 会启动 ${BOOT_TARGET}，不是 ${APP_OFFSET} 处的 ${APP_SUBTYPE}，写入后新固件不会运行，停止"
  echo "bootloader 会启动 ${APP_OFFSET} 处的 ${APP_SUBTYPE}"
fi

# --- 3. 备份整片 flash ---
echo
echo "== 3/5 备份整片 flash =="
BACKUP="${BACKUP_DIR}/flash_backup_${STAMP}.bin"
run "${ESP[@]}" read_flash 0 "${FLASH_SIZE_BYTES}" "${BACKUP}"
if [[ "${DRY_RUN}" != "1" ]]; then
  BACKUP_SIZE=$(stat -f %z "${BACKUP}" 2>/dev/null || stat -c %s "${BACKUP}")
  [[ "${BACKUP_SIZE}" -eq "${FLASH_SIZE_BYTES}" ]] || die "备份大小 ${BACKUP_SIZE}，不是 ${FLASH_SIZE_BYTES}"
  run shasum -a 256 "${BACKUP}" | tee "${BACKUP}.sha256"
  echo "备份：${BACKUP}"
fi

# --- 4. 确认 ---
echo
echo "== 4/5 确认 =="
echo "将把 ${APP_BIN} 写入 ${PORT} 的 ${APP_OFFSET}，bootloader 和分区表不动。"
if [[ "${DRY_RUN}" != "1" && "${YES:-0}" != "1" ]]; then
  read -r -p "输入 yes 继续：" answer </dev/tty
  [[ "$answer" == "yes" ]] || die "已取消，未写入"
fi

# --- 5. 写入并校验 ---
echo
echo "== 5/5 写入并校验 =="
run "${ESP[@]}" write_flash -z --flash_mode dio --flash_freq 40m --flash_size 4MB \
  "${APP_OFFSET}" "${APP_BIN}"
run "${ESPTOOL}" --chip esp32 --port "${PORT}" --baud "${BAUD}" --before default_reset --after hard_reset \
  verify_flash --flash_mode dio --flash_freq 40m --flash_size 4MB "${APP_OFFSET}" "${APP_BIN}"

echo
if [[ "${DRY_RUN}" == "1" ]]; then echo "演练结束，未连接板子，未写入任何内容。"; exit 0; fi
echo "完成。板子已复位。"
echo "备份：${BACKUP}"
echo "回滚：${ESPTOOL} --chip esp32 --port ${PORT} write_flash 0 ${BACKUP}"
echo "日志：${LOG_FILE}"
