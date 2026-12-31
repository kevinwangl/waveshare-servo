#!/bin/bash
# 记录板子状态，用来定位"开机一段时间后访问不了"的时间点和前兆。
# 正常时每 INTERVAL 秒探测一次（默认 600，让板子长时间空闲）；探测失败后改为每 30 秒一次，
# 直到恢复，便于看清故障持续多久、恢复后断线计数和 uptime 有没有变化。
# 用法：INTERVAL=600 nohup ./monitor_board.sh st-bridge.local > /dev/null 2>&1 &
# 日志默认写到 waveshare-st3215/reports/（git 忽略），可用 LOG_DIR 改。停止：pkill -f monitor_board.sh
NAME="${1:-st-bridge.local}"
# 板子的 IP 会变（重新 DHCP 后换过地址），每轮用组播 mDNS 重新解析。组播查询在单播故障时也能回应。
resolve() {
  local ip
  ip=$(dig +short +time=2 +tries=1 @224.0.0.251 -p 5353 "$NAME" A 2>/dev/null | grep -E "^[0-9]+(\.[0-9]+){3}$" | head -1)
  echo "${ip:-$NAME}"
}
INTERVAL="${INTERVAL:-600}"
LOG_DIR="${LOG_DIR:-$(cd "$(dirname "$0")/../.." && pwd)/waveshare-st3215/reports}"
mkdir -p "$LOG_DIR"
LOG="${LOG_DIR}/monitor_$(date +%Y%m%d_%H%M%S).log"
while true; do
  HOST=$(resolve)
  ts=$(date '+%F %T')
  # macOS 的 ping -t 超时也返回 0，所以按收到的包数判断。
  if ping -c 1 -t 2 "$HOST" 2>/dev/null | grep -q ' 1 packets received'; then p=ok; else p=FAIL; fi
  info=$(curl -s -m 5 --noproxy '*' "http://${HOST}/api/info" || echo "HTTP_FAIL")
  mac=$(arp -n "$HOST" 2>/dev/null | awk '{print $4}')
  myip=$(ipconfig getifaddr en0 2>/dev/null)
  echo "${ts} host=${HOST} ping=${p} arp=${mac} me=${myip} ${info}" >> "$LOG"
  if [ "$p" = ok ] && [ "$info" != HTTP_FAIL ]; then sleep "$INTERVAL"; else sleep 30; fi
done
