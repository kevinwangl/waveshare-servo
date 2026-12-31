// 局域网单播下行故障的诊断和自愈。
//
// 已观察到的故障：板子仍关联在 AP 上（sta_connected=true，RSSI 正常），能往外发包、能收组播，
// 但收不到任何单播（ping、TCP、单播 mDNS 全不通），不会自己恢复，重新关联才恢复。
//
// 这里做三件事：
// 1. 每 NETDIAG_PERIOD_MS 向网关 ping 3 次。网关的回包是单播，收不到就说明单播下行断了。
// 2. 连续 NETDIAG_FAIL_LIMIT 轮都收不到，先用混杂模式抓 NETDIAG_CAPTURE_MS 的空口帧再重连：
//    - AP 有没有往本机发单播帧，这些帧是不是 A-MPDU、是不是重传、序号有没有回退；
//    - AP 信标的 TIM 里本机 AID 的位是否置位（置位说明 AP 认为本机在省电，把单播缓存了）；
//    - 有没有发给本机的 Block Ack 管理帧、解除认证帧。
//    联网 NETDIAG_BASELINE_DELAY_MS 后自动抓一次正常时的基线，供对比。
// 3. 抓完后断开并重新关联 AP，记录恢复用时。每次故障的抓包和结果存进 ndStallLog（最近 ND_STALLS 次）。
//    NETDIAG_TRY_DHCP 为 1 时，重新关联前先只重跑 DHCP（不断开 WiFi），用来区分 IP 层和无线链路层。
//    2026-12-30 实测重跑 DHCP 拿到新 IP 也修不好，只有重新关联能修好，所以稳定版默认关掉这一步。
//
// 排查经过和结论见 docs/局域网单播故障排查.md。
//
// 结果从 /api/netdiag 读取（局域网或热点都能读）。不写 flash，重启后清空。
#include <WiFi.h>
#include <esp_wifi.h>
#include "ping/ping_sock.h"
#include "esp_netif.h"

#define NETDIAG_PERIOD_MS          30000
#define NETDIAG_FAIL_LIMIT         3
#define NETDIAG_CAPTURE_MS         20000
#define NETDIAG_BASELINE_DELAY_MS  60000
#define NETDIAG_DHCP_WAIT_MS       20000
#ifndef NETDIAG_TRY_DHCP
#define NETDIAG_TRY_DHCP           0
#endif
#define ND_STALLS                  4

struct NdCapture {
  bool     valid;
  uint32_t atUptime;
  uint32_t durationMs;
  uint8_t  bssid[6];
  uint8_t  channel;
  uint16_t aid;
  int8_t   rssi;
  uint8_t  phy;            // bit0 11b，bit1 11g，bit2 11n
  int32_t  pingSent;
  int32_t  pingRecv;
  uint32_t uniToUs;        // AP 发给本机的单播数据帧
  uint32_t uniRetry;       // 其中带重传标志的
  uint32_t uniAmpdu;       // 其中属于 A-MPDU 的
  uint32_t uniQos;         // 其中是 QoS 数据帧的
  uint32_t uniProtected;   // 其中加密的
  uint32_t uniRxErr;       // 其中硬件报接收错误的
  uint16_t seqFirst;
  uint16_t seqLast;
  uint32_t seqBack;        // 序号回退次数（不含重传）
  uint8_t  uniMcsMax;      // 发给本机的单播帧最高 MCS（HT 帧）
  uint32_t uniHt40;        // 发给本机的单播帧中 40MHz 的
  uint32_t uniToOthers;    // AP 发给其他客户端的单播数据帧（看本机能不能解出 AP 的 HT 单播）
  uint32_t uniToOthersHt;  // 其中 HT（11n）帧
  uint32_t uniToOthersAmpdu;
  uint32_t uniToOthersHt40;
  uint32_t groupFromAp;    // AP 发出的组播/广播数据帧
  uint32_t beacons;        // 本 AP 的信标
  uint32_t beaconsTimUs;   // 其中 TIM 里本机 AID 置位的
  uint32_t beaconsMcast;   // 其中 DTIM 且有组播缓存的
  uint32_t mgmtToUs;       // 发给本机的管理帧
  uint32_t deauthToUs;     // 其中解除认证/解除关联
  uint32_t baActionToUs;   // 其中 Block Ack 动作帧（ADDBA/DELBA）
  uint32_t otherActionToUs;
  uint32_t barToUs;        // AP 发给本机的 Block Ack Request
  uint32_t baToUs;         // 发给本机的 Block Ack
  uint32_t rtsToUs;        // 发给本机的 RTS
  uint32_t ctrlFromAp;     // AP 发出的全部控制帧
};

struct NdEvent {
  uint32_t t;
  uint8_t  kind;
  uint16_t val;
};

enum NdEventKind : uint8_t {
  ND_EV_DISCONNECTED = 1,  // val = 原因码
  ND_EV_GOT_IP       = 2,
  ND_EV_LOST_IP      = 3,
  ND_EV_GW_FAIL      = 4,  // 网关 ping 首次全丢
  ND_EV_STALL        = 5,  // 判定单播下行断了，val = 连续失败轮数
  ND_EV_RECONNECT    = 6,  // 主动重连
  ND_EV_RECOVERED    = 7,  // 重连后网关 ping 恢复，val = 用时（秒）
  ND_EV_GW_OK_AGAIN  = 8,  // 没到判定次数就自己恢复，val = 失败轮数
  ND_EV_DHCP_RESTART = 9,  // 第一步：重新 DHCP，不断开 WiFi
  ND_EV_DHCP_RESULT  = 10, // val = 1 拿到 IP，0 超时
  ND_EV_FIXED_DHCP   = 11, // 第一步修好，val = 用时（秒）
};

// 一次故障的完整记录。fixedBy：0 还没恢复，1 重新 DHCP 修好，2 重新关联修好。
struct NdStallRec {
  uint32_t   detectAt;
  uint32_t   ipBefore;
  uint32_t   ipAfterDhcp;
  bool       dhcpGotIp;
  uint16_t   dhcpSecs;
  int32_t    pingAfterDhcp;
  uint8_t    fixedBy;
  uint16_t   reassocSecs;
  NdCapture  cap;
};
NdStallRec ndStallLog[ND_STALLS];
volatile uint32_t ndGotIpCount = 0;

#define ND_EVENTS 16
NdEvent ndEvents[ND_EVENTS];
volatile uint32_t ndEventTotal = 0;

NdCapture ndBaseline;
NdCapture ndStall;
volatile uint32_t ndGwRounds = 0;
volatile uint32_t ndGwFailRounds = 0;
volatile uint32_t ndConsecFail = 0;
volatile uint32_t ndStalls = 0;
volatile bool     ndCaptureRequest = false;

static uint8_t  ndMyMac[6];
static uint8_t  ndBssid[6];
static uint16_t ndAid = 0;
static NdCapture *ndCur = NULL;
static volatile bool ndCapturing = false;
static bool     ndHaveSeq = false;
static SemaphoreHandle_t ndPingDone = NULL;
static volatile int32_t ndPingOk = 0;
static volatile int32_t ndPingSent = 0;


void netdiagEvent(uint8_t kind, uint16_t val){
  uint32_t i = ndEventTotal % ND_EVENTS;
  ndEvents[i].t = millis() / 1000;
  ndEvents[i].kind = kind;
  ndEvents[i].val = val;
  ndEventTotal++;
}


static void ndParseBeacon(const uint8_t *f, int len, NdCapture *s){
  s->beacons++;
  int i = 36;  // 24 字节帧头 + 8 时间戳 + 2 间隔 + 2 能力
  while(i + 2 <= len){
    uint8_t id = f[i];
    uint8_t l = f[i + 1];
    if(i + 2 + l > len){break;}
    if(id == 5 && l >= 4){
      uint8_t dtimCount = f[i + 2];
      uint8_t bmc = f[i + 4];
      const uint8_t *pvb = f + i + 5;
      int pvbLen = l - 3;
      if((bmc & 1) && dtimCount == 0){s->beaconsMcast++;}
      int n1 = bmc & 0xFE;
      int byteIdx = ndAid / 8;
      if(ndAid > 0 && byteIdx >= n1 && byteIdx < n1 + pvbLen){
        if(pvb[byteIdx - n1] & (1 << (ndAid % 8))){s->beaconsTimUs++;}
      }
      return;
    }
    i += 2 + l;
  }
}


static void ndPromiscCb(void *buf, wifi_promiscuous_pkt_type_t type){
  if(!ndCapturing || ndCur == NULL){return;}
  const wifi_promiscuous_pkt_t *p = (const wifi_promiscuous_pkt_t *)buf;
  const uint8_t *f = p->payload;
  int len = p->rx_ctrl.sig_len;
  if(len < 24){return;}
  uint8_t fc0 = f[0];
  uint8_t fc1 = f[1];
  uint8_t sub = (fc0 >> 4) & 0x0F;
  const uint8_t *a1 = f + 4;
  const uint8_t *a2 = f + 10;
  const uint8_t *a3 = f + 16;
  NdCapture *s = ndCur;

  if(type == WIFI_PKT_CTRL){
    if(len < 16){return;}
    if(memcmp(a2, ndBssid, 6) == 0){s->ctrlFromAp++;}
    if(memcmp(a1, ndMyMac, 6) != 0){return;}
    if(sub == 8){s->barToUs++;}
    else if(sub == 9){s->baToUs++;}
    else if(sub == 11){s->rtsToUs++;}
    return;
  }

  if(type == WIFI_PKT_MGMT){
    if(sub == 8){
      if(memcmp(a3, ndBssid, 6) == 0){ndParseBeacon(f, len, s);}
      return;
    }
    if(memcmp(a1, ndMyMac, 6) != 0){return;}
    s->mgmtToUs++;
    if(sub == 10 || sub == 12){s->deauthToUs++;}
    else if(sub == 13 && len > 24){
      if(f[24] == 3){s->baActionToUs++;}
      else{s->otherActionToUs++;}
    }
    return;
  }

  if(type == WIFI_PKT_DATA){
    if((fc1 & 0x03) != 0x02){return;}       // 只看 FromDS=1、ToDS=0：AP 发给客户端
    if(memcmp(a2, ndBssid, 6) != 0){return;}
    if(a1[0] & 0x01){s->groupFromAp++; return;}
    if(memcmp(a1, ndMyMac, 6) != 0){
      s->uniToOthers++;
      if(p->rx_ctrl.sig_mode == 1){s->uniToOthersHt++;}
      if(p->rx_ctrl.aggregation){s->uniToOthersAmpdu++;}
      if(p->rx_ctrl.cwb){s->uniToOthersHt40++;}
      return;
    }
    s->uniToUs++;
    if(p->rx_ctrl.sig_mode == 1 && p->rx_ctrl.mcs > s->uniMcsMax){s->uniMcsMax = p->rx_ctrl.mcs;}
    if(p->rx_ctrl.cwb){s->uniHt40++;}
    bool retry = fc1 & 0x08;
    if(retry){s->uniRetry++;}
    if(fc1 & 0x40){s->uniProtected++;}
    if(sub & 0x08){s->uniQos++;}
    if(p->rx_ctrl.aggregation){s->uniAmpdu++;}
    if(p->rx_ctrl.rx_state){s->uniRxErr++;}
    uint16_t seq = (uint16_t)(f[22] | (f[23] << 8)) >> 4;
    if(!ndHaveSeq){
      s->seqFirst = seq;
      ndHaveSeq = true;
    }
    else if(!retry){
      uint16_t back = (s->seqLast - seq) & 0x0FFF;
      if(back > 0 && back < 2048){s->seqBack++;}
    }
    s->seqLast = seq;
  }
}


static void ndOnPingOk(esp_ping_handle_t h, void *a){ndPingOk++; ndPingSent++;}
static void ndOnPingTimeout(esp_ping_handle_t h, void *a){ndPingSent++;}
static void ndOnPingEnd(esp_ping_handle_t h, void *a){xSemaphoreGive(ndPingDone);}


// 向网关 ping count 次，返回收到回包的次数；没有网关或建会话失败返回 -1。
static int32_t ndPingGateway(uint32_t count){
  IPAddress gw = WiFi.gatewayIP();
  if(gw == IPAddress(0, 0, 0, 0)){return -1;}
  esp_ping_config_t cfg = ESP_PING_DEFAULT_CONFIG();
  IP_ADDR4(&cfg.target_addr, gw[0], gw[1], gw[2], gw[3]);
  cfg.count = count;
  cfg.interval_ms = 1000;
  cfg.timeout_ms = 1000;
  esp_ping_callbacks_t cbs = {};
  cbs.on_ping_success = ndOnPingOk;
  cbs.on_ping_timeout = ndOnPingTimeout;
  cbs.on_ping_end = ndOnPingEnd;
  esp_ping_handle_t h;
  ndPingOk = 0;
  ndPingSent = 0;
  if(esp_ping_new_session(&cfg, &cbs, &h) != ESP_OK){return -1;}
  xSemaphoreTake(ndPingDone, 0);
  esp_ping_start(h);
  xSemaphoreTake(ndPingDone, pdMS_TO_TICKS(count * 2000 + 3000));
  esp_ping_stop(h);
  esp_ping_delete_session(h);
  return ndPingOk;
}


static void ndCaptureNow(NdCapture *s){
  memset(s, 0, sizeof(*s));
  wifi_ap_record_t ap;
  if(esp_wifi_sta_get_ap_info(&ap) == ESP_OK){
    memcpy(s->bssid, ap.bssid, 6);
    s->channel = ap.primary;
    s->rssi = ap.rssi;
    s->phy = (ap.phy_11b ? 1 : 0) | (ap.phy_11g ? 2 : 0) | (ap.phy_11n ? 4 : 0);
  }
  esp_wifi_sta_get_aid(&s->aid);
  esp_wifi_get_mac(WIFI_IF_STA, ndMyMac);
  memcpy(ndBssid, s->bssid, 6);
  ndAid = s->aid;
  ndHaveSeq = false;
  s->atUptime = millis() / 1000;
  ndCur = s;

  wifi_promiscuous_filter_t flt = {};
  flt.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT | WIFI_PROMIS_FILTER_MASK_DATA | WIFI_PROMIS_FILTER_MASK_CTRL;
  esp_wifi_set_promiscuous_filter(&flt);
  wifi_promiscuous_filter_t cflt = {};
  cflt.filter_mask = WIFI_PROMIS_CTRL_FILTER_MASK_ALL;
  esp_wifi_set_promiscuous_ctrl_filter(&cflt);
  esp_wifi_set_promiscuous_rx_cb(ndPromiscCb);
  uint32_t t0 = millis();
  ndCapturing = true;
  esp_wifi_set_promiscuous(true);

  // 抓包期间每秒 ping 一次网关，网关的回包就是要观察的单播下行。
  int32_t got = ndPingGateway(NETDIAG_CAPTURE_MS / 1000);

  esp_wifi_set_promiscuous(false);
  ndCapturing = false;
  s->durationMs = millis() - t0;
  s->pingSent = ndPingSent;
  s->pingRecv = got;
  s->valid = true;
}


static void ndOnStaDisconnected(arduino_event_id_t e, arduino_event_info_t info){
  netdiagEvent(ND_EV_DISCONNECTED, info.wifi_sta_disconnected.reason);
}
static void ndOnGotIp(arduino_event_id_t e, arduino_event_info_t info){
  ndGotIpCount++;
  netdiagEvent(ND_EV_GOT_IP, info.got_ip.ip_changed ? 1 : 0);
}
static void ndOnLostIp(arduino_event_id_t e, arduino_event_info_t info){
  netdiagEvent(ND_EV_LOST_IP, 0);
}


void netdiagTask(void *pv){
  uint32_t connectedSince = 0;
  uint32_t lastCheck = 0;
  uint32_t reconnectAt = 0;
  NdStallRec *pending = NULL;
  bool baselineDone = false;
  while(1){
    if(WiFi.status() != WL_CONNECTED || WiFi.localIP() == IPAddress(0, 0, 0, 0)){
      connectedSince = 0;
      vTaskDelay(pdMS_TO_TICKS(1000));
      continue;
    }
    if(connectedSince == 0){
      connectedSince = millis();
      lastCheck = millis();
    }

    if(ndCaptureRequest){
      ndCaptureRequest = false;
      ndCaptureNow(&ndBaseline);
      baselineDone = true;
    }
    else if(!baselineDone && millis() - connectedSince >= NETDIAG_BASELINE_DELAY_MS){
      ndCaptureNow(&ndBaseline);
      baselineDone = true;
    }

    if(millis() - lastCheck >= NETDIAG_PERIOD_MS){
      lastCheck = millis();
      int32_t ok = ndPingGateway(3);
      if(ok > 0){
        ndGwRounds++;
        if(reconnectAt){
          uint16_t secs = (millis() - reconnectAt) / 1000;
          netdiagEvent(ND_EV_RECOVERED, secs);
          if(pending){
            pending->fixedBy = 2;
            pending->reassocSecs = secs;
            pending = NULL;
          }
          reconnectAt = 0;
        }
        else if(ndConsecFail > 0){
          netdiagEvent(ND_EV_GW_OK_AGAIN, ndConsecFail);
        }
        ndConsecFail = 0;
      }
      else if(ok == 0){
        ndGwRounds++;
        ndGwFailRounds++;
        ndConsecFail++;
        if(ndConsecFail == 1){netdiagEvent(ND_EV_GW_FAIL, 0);}
        if(ndConsecFail >= NETDIAG_FAIL_LIMIT){
          netdiagEvent(ND_EV_STALL, ndConsecFail);
          ndCaptureNow(&ndStall);
          NdStallRec *rec = &ndStallLog[ndStalls % ND_STALLS];
          memset(rec, 0, sizeof(*rec));
          rec->detectAt = millis() / 1000;
          rec->ipBefore = (uint32_t)WiFi.localIP();
          rec->cap = ndStall;
          ndStalls++;

#if NETDIAG_TRY_DHCP
          // 第一步：只重新 DHCP，不断开 WiFi。
          netdiagEvent(ND_EV_DHCP_RESTART, 0);
          uint32_t got0 = ndGotIpCount;
          uint32_t t0 = millis();
          esp_netif_t *nif = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
          if(nif){
            esp_netif_dhcpc_stop(nif);
            esp_netif_dhcpc_start(nif);
          }
          while(ndGotIpCount == got0 && millis() - t0 < NETDIAG_DHCP_WAIT_MS){
            vTaskDelay(pdMS_TO_TICKS(200));
          }
          rec->dhcpGotIp = ndGotIpCount != got0;
          rec->dhcpSecs = (millis() - t0) / 1000;
          rec->ipAfterDhcp = (uint32_t)WiFi.localIP();
          netdiagEvent(ND_EV_DHCP_RESULT, rec->dhcpGotIp ? 1 : 0);
          vTaskDelay(pdMS_TO_TICKS(2000));
          rec->pingAfterDhcp = ndPingGateway(3);
          if(rec->pingAfterDhcp > 0){
            rec->fixedBy = 1;
            netdiagEvent(ND_EV_FIXED_DHCP, (millis() - t0) / 1000);
            ndConsecFail = 0;
            lastCheck = millis();
            continue;
          }
#endif

          // 断开并重新关联 AP。
          pending = rec;
          netdiagEvent(ND_EV_RECONNECT, 0);
          ndConsecFail = 0;
          reconnectAt = millis();
          connectedSince = 0;
          WiFi.disconnect(false);
          WiFi.begin(STA_SSID, STA_PWD);
          vTaskDelay(pdMS_TO_TICKS(5000));
          continue;
        }
      }
    }
    vTaskDelay(pdMS_TO_TICKS(500));
  }
}


void netdiagBegin(){
  if(strlen(STA_SSID) == 0){return;}
  ndPingDone = xSemaphoreCreateBinary();
  WiFi.onEvent(ndOnStaDisconnected, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.onEvent(ndOnGotIp, ARDUINO_EVENT_WIFI_STA_GOT_IP);
  WiFi.onEvent(ndOnLostIp, ARDUINO_EVENT_WIFI_STA_LOST_IP);
  xTaskCreatePinnedToCore(&netdiagTask, "NetDiag", 4096, NULL, 3, NULL, ARDUINO_RUNNING_CORE);
}


static String ndMac(const uint8_t *m){
  char b[18];
  snprintf(b, sizeof(b), "%02x:%02x:%02x:%02x:%02x:%02x", m[0], m[1], m[2], m[3], m[4], m[5]);
  return String(b);
}


static String ndCaptureJson(const NdCapture &s){
  if(!s.valid){return "null";}
  String j = "{";
  j += "\"at_uptime_s\":" + String(s.atUptime);
  j += ",\"duration_ms\":" + String(s.durationMs);
  j += ",\"bssid\":\"" + ndMac(s.bssid) + "\"";
  j += ",\"channel\":" + String(s.channel);
  j += ",\"aid\":" + String(s.aid);
  j += ",\"rssi\":" + String(s.rssi);
  j += ",\"phy\":" + String(s.phy);
  j += ",\"ping_sent\":" + String(s.pingSent);
  j += ",\"ping_recv\":" + String(s.pingRecv);
  j += ",\"uni_to_us\":" + String(s.uniToUs);
  j += ",\"uni_retry\":" + String(s.uniRetry);
  j += ",\"uni_ampdu\":" + String(s.uniAmpdu);
  j += ",\"uni_qos\":" + String(s.uniQos);
  j += ",\"uni_protected\":" + String(s.uniProtected);
  j += ",\"uni_rx_err\":" + String(s.uniRxErr);
  j += ",\"seq_first\":" + String(s.seqFirst);
  j += ",\"seq_last\":" + String(s.seqLast);
  j += ",\"seq_back\":" + String(s.seqBack);
  j += ",\"uni_mcs_max\":" + String(s.uniMcsMax);
  j += ",\"uni_ht40\":" + String(s.uniHt40);
  j += ",\"uni_to_others\":" + String(s.uniToOthers);
  j += ",\"uni_to_others_ht\":" + String(s.uniToOthersHt);
  j += ",\"uni_to_others_ampdu\":" + String(s.uniToOthersAmpdu);
  j += ",\"uni_to_others_ht40\":" + String(s.uniToOthersHt40);
  j += ",\"group_from_ap\":" + String(s.groupFromAp);
  j += ",\"beacons\":" + String(s.beacons);
  j += ",\"beacons_tim_us\":" + String(s.beaconsTimUs);
  j += ",\"beacons_mcast\":" + String(s.beaconsMcast);
  j += ",\"mgmt_to_us\":" + String(s.mgmtToUs);
  j += ",\"deauth_to_us\":" + String(s.deauthToUs);
  j += ",\"ba_action_to_us\":" + String(s.baActionToUs);
  j += ",\"other_action_to_us\":" + String(s.otherActionToUs);
  j += ",\"bar_to_us\":" + String(s.barToUs);
  j += ",\"ba_to_us\":" + String(s.baToUs);
  j += ",\"rts_to_us\":" + String(s.rtsToUs);
  j += ",\"ctrl_from_ap\":" + String(s.ctrlFromAp);
  j += "}";
  return j;
}


String netdiagJson(){
  String j = "{\"uptime_s\":" + String((uint32_t)(millis() / 1000));
  j += ",\"sta_ip\":\"" + WiFi.localIP().toString() + "\"";
  j += ",\"gateway\":\"" + WiFi.gatewayIP().toString() + "\"";
  j += ",\"gw_rounds\":" + String((uint32_t)ndGwRounds);
  j += ",\"gw_fail_rounds\":" + String((uint32_t)ndGwFailRounds);
  j += ",\"gw_consec_fail\":" + String((uint32_t)ndConsecFail);
  j += ",\"stalls\":" + String((uint32_t)ndStalls);
  j += ",\"events\":[";
  uint32_t total = ndEventTotal;
  uint32_t start = total > ND_EVENTS ? total - ND_EVENTS : 0;
  for(uint32_t n = start; n < total; n++){
    const NdEvent &e = ndEvents[n % ND_EVENTS];
    if(n > start){j += ",";}
    j += "[" + String(e.t) + "," + String(e.kind) + "," + String(e.val) + "]";
  }
  j += "],\"stall_log\":[";
  uint32_t ns = ndStalls;
  uint32_t s0 = ns > ND_STALLS ? ns - ND_STALLS : 0;
  for(uint32_t n = s0; n < ns; n++){
    const NdStallRec &r = ndStallLog[n % ND_STALLS];
    if(n > s0){j += ",";}
    j += "{\"detect_at\":" + String(r.detectAt);
    j += ",\"ip_before\":\"" + IPAddress(r.ipBefore).toString() + "\"";
    j += ",\"ip_after_dhcp\":\"" + IPAddress(r.ipAfterDhcp).toString() + "\"";
    j += ",\"dhcp_got_ip\":" + String(r.dhcpGotIp ? "true" : "false");
    j += ",\"dhcp_secs\":" + String(r.dhcpSecs);
    j += ",\"ping_after_dhcp\":" + String(r.pingAfterDhcp);
    j += ",\"fixed_by\":" + String(r.fixedBy);
    j += ",\"reassoc_secs\":" + String(r.reassocSecs);
    j += ",\"capture\":" + ndCaptureJson(r.cap);
    j += "}";
  }
  j += "],\"baseline\":" + ndCaptureJson(ndBaseline);
  j += ",\"stall\":" + ndCaptureJson(ndStall);
  j += "}";
  return j;
}
