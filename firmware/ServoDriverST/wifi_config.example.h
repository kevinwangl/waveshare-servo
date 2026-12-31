// 复制为 wifi_config.h 并填入局域网 WiFi（只支持 2.4GHz）。wifi_config.h 被 git 忽略，不会提交。
#define STA_SSID "YOUR_WIFI_SSID"
#define STA_PWD  "YOUR_WIFI_PASSWORD"
// 可选：mDNS 名字，默认 st-bridge，访问地址 st-bridge.local
// #define MDNS_HOSTNAME "st-bridge"
// 可选：局域网是否关 11n，默认 1（只用 11b/g）。排查时改成 0，见 docs/局域网单播故障排查.md
// #define STA_DISABLE_11N 0
// 可选：单播故障后先只重跑 DHCP 再重新关联，默认 0
// #define NETDIAG_TRY_DHCP 1
