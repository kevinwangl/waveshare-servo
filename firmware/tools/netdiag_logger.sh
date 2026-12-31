#!/bin/bash
# 定时读板子的 /api/netdiag，追加到 JSON Lines 日志。板子重启后内存里的记录会丢，这里留底。
# 事件数或故障次数变化时立即记一行，否则每小时记一行心跳。读不到也记一行。
# 用法：nohup ./netdiag_logger.sh st-bridge.local > /dev/null 2>&1 &
# 日志默认写到 waveshare-st3215/reports/（git 忽略），可用 LOG_DIR 改。停止：pkill -f netdiag_logger.sh
NAME="${1:-st-bridge.local}"
# 板子的 IP 会变（重新 DHCP 后换过地址），每轮用组播 mDNS 重新解析。组播查询在单播故障时也能回应。
resolve() {
  local ip
  ip=$(dig +short +time=2 +tries=1 @224.0.0.251 -p 5353 "$NAME" A 2>/dev/null | grep -E "^[0-9]+(\.[0-9]+){3}$" | head -1)
  echo "${ip:-$NAME}"
}
LOG_DIR="${LOG_DIR:-$(cd "$(dirname "$0")/../.." && pwd)/waveshare-st3215/reports}"
mkdir -p "$LOG_DIR"
LOG="${LOG_DIR}/netdiag_$(date +%Y%m%d_%H%M%S).jsonl"
last_key=""
last_write=0
while true; do
  HOST=$(resolve)
  now=$(date +%s)
  ts=$(date '+%F %T')
  j=$(curl -s -m 5 --noproxy '*' "http://${HOST}/api/netdiag")
  if [ -z "$j" ]; then
    echo "{\"ts\":\"${ts}\",\"host\":\"${HOST}\",\"error\":\"unreachable\"}" >> "$LOG"
  else
    key=$(echo "$j" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(len(d["events"]),d["events"][-1] if d["events"] else "",d["stalls"])' 2>/dev/null)
    if [ "$key" != "$last_key" ] || [ $((now - last_write)) -ge 3600 ]; then
      echo "{\"ts\":\"${ts}\",\"host\":\"${HOST}\",\"data\":${j}}" >> "$LOG"
      last_key="$key"
      last_write=$now
    fi
  fi
  sleep 120
done
