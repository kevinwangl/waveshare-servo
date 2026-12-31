// https://randomnerdtutorials.com/esp32-useful-wi-fi-functions-arduino/
#include <esp_now.h>
#include <WiFi.h>
#include <ESPmDNS.h>
#include <WebServer.h>
#include "WEBPAGE.h"


// Create AsyncWebServer object on port 80
WebServer server(80);

// 局域网连接的诊断计数，/api/info 返回，用来排查掉线。
volatile uint32_t STA_DISCONNECTS = 0;
volatile uint8_t  STA_LAST_REASON = 0;
uint32_t lastReconnectMs = 0;
#define RECONNECT_INTERVAL_MS 10000


// select the ID of active servo.
void activeID(int cmdInput){
  activeNumInList += cmdInput;
  if(activeNumInList >= searchNum){
    activeNumInList = 0;
  }
  else if(activeNumInList < 0){
    activeNumInList = searchNum;
  }
}


void activeSpeed(int cmdInput){
  activeServoSpeed += cmdInput;
  if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
    if (activeServoSpeed > ServoMaxSpeed_ST){
      activeServoSpeed = ServoMaxSpeed_ST;
    }
    else if(activeServoSpeed < 0){
      activeServoSpeed = 0;
    }
  }
  else if(ServoType[listID[activeNumInList]] == 5){
    if (activeServoSpeed > ServoMaxSpeed_SC){
      activeServoSpeed = ServoMaxSpeed_SC;
    }
    else if(activeServoSpeed < 0){
      activeServoSpeed = 0;
    }
  }
}


int rangeCtrl(int rawInput, int minInput, int maxInput){
  if(rawInput > maxInput){
    return maxInput;
  }
  else if(rawInput < minInput){
    return minInput;
  }
  else{
    return rawInput;
  }
}


void activeCtrl(int cmdInput){
  DBG_PRINTLN("---   ---   ---");
  DBG_PRINTLN(activeNumInList);
  DBG_PRINTLN(listID[activeNumInList]);
  DBG_PRINTLN(ServoType[listID[activeNumInList]]);
  DBG_PRINTLN(ServoType[1]);
  DBG_PRINTLN("---   ---   ---");
  switch(cmdInput){
    case 1:
      if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
        st.WritePosEx(listID[activeNumInList], ServoDigitalMiddle_ST, activeServoSpeed, ServoInitACC_ST);break;
      }
      else if(ServoType[listID[activeNumInList]] == 5){
        sc.WritePos(listID[activeNumInList], ServoDigitalMiddle_SC, 0, activeServoSpeed);break;
      }


    case 2:
      servoStop(listID[activeNumInList]);
      break;


    case 3:servoTorque(listID[activeNumInList],0);Torque_List[activeNumInList] = false;break;


    case 4:servoTorque(listID[activeNumInList],1);Torque_List[activeNumInList] = true;break;


    case 5:
      if(modeRead[listID[activeNumInList]] == 0){
        if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
          st.WritePosEx(listID[activeNumInList], ServoDigitalRange_ST - 1, activeServoSpeed, ServoInitACC_ST);
        }
        else if(ServoType[listID[activeNumInList]] == 5){
          sc.WritePosEx(listID[activeNumInList], ServoDigitalRange_SC - MAX_MIN_OFFSET, activeServoSpeed, ServoInitACC_SC);
        }
      }

      else if(modeRead[listID[activeNumInList]] == 3){
        if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
          st.WritePosEx(listID[activeNumInList], 30000, activeServoSpeed, ServoInitACC_ST);
        }
        else if(ServoType[listID[activeNumInList]] == 5){
          sc.WritePos(listID[activeNumInList], 30000, 0, activeServoSpeed);
        }
      }
      break;


    case 6:
      if(modeRead[listID[activeNumInList]] == 0){
        if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
          st.WritePosEx(listID[activeNumInList], 0, activeServoSpeed, ServoInitACC_ST);
        }
        else if(ServoType[listID[activeNumInList]] == 5){
          sc.WritePos(listID[activeNumInList], MAX_MIN_OFFSET, 0, activeServoSpeed);
        }
      }
      else if(modeRead[listID[activeNumInList]] == 3){
        if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
          st.WritePosEx(listID[activeNumInList], -30000, activeServoSpeed, ServoInitACC_ST);
        }
        else if(ServoType[listID[activeNumInList]] == 5){
          sc.WritePos(listID[activeNumInList], -30000, 0, activeServoSpeed);
        }
      }
      break;


    case 7:activeSpeed(100);break;
    case 8:activeSpeed(-100);break;
    // 9、10（ID to Set）、11（中位校准）、12、13（工作模式）、16（改 ID）会写 EPROM 或只为它们服务，已删除。
    // 14、15（开关串口转发）不再需要，转发一直开着。

    case 17:DEV_ROLE = 0;break;
    case 18:DEV_ROLE = 1;break;
    case 19:DEV_ROLE = 2;break;

    case 20:RAINBOW_STATUS = 1;break;
    case 21:RAINBOW_STATUS = 0;break;
  }
}


void handleRoot() {
 server.send(200, "text/html", index_html); //Send web page
}


void handleID() {
  if(!searchedStatus && searchFinished){
    String IDmessage = "ID:";
    for(int i = 0; i< searchNum; i++){
      IDmessage += String(listID[i]) + " ";
    }
    server.send(200, "text/plain", IDmessage);
  }
  else if(searchedStatus){
    String IDmessage = "Searching...";
    server.send(200, "text/plain", IDmessage);
  }
}


void handleSTS() {
  String stsValue = "Active ID:" + String(listID[activeNumInList]);
  if(voltageRead[listID[activeNumInList]] != -1){
    stsValue += "  Position:" + String(posRead[listID[activeNumInList]]);
    if(DEV_ROLE == 0){
      stsValue += "<p>Device Mode: Normal";
    }
    else if(DEV_ROLE == 1){
      stsValue += "<p>Device Mode: Leader";
    }
    else if(DEV_ROLE == 2){
      stsValue += "<p>Device Mode: Follower";
    }
    stsValue += "<p>Voltage:" + String(float(voltageRead[listID[activeNumInList]])/10);
    stsValue += "  Load:" + String(loadRead[listID[activeNumInList]]);
    stsValue += "<p>Speed:" + String(speedRead[listID[activeNumInList]]);

    stsValue += "  Temper:" + String(temperRead[listID[activeNumInList]]);
    stsValue += "<p>Speed Set:" + String(activeServoSpeed);
    stsValue += "<p>ID to Set:" + String(servotoSet);
    stsValue += "<p>Mode:";
    if(modeRead[listID[activeNumInList]] == 0){
      stsValue += "Servo Mode";
    }
    else if(modeRead[listID[activeNumInList]] == 3){
      stsValue += "Motor Mode";
    }

    if(Torque_List[activeNumInList]){
      stsValue += "<p>Torque On";
    }
    else{
      stsValue += "<p>Torque Off";
    }
  }
  else{
    stsValue += " FeedBack err";
  }
  server.send(200, "text/plain", stsValue); //Send ADC value only to client ajax request
}


void webCtrlServer(){
    server.on("/", handleRoot);
    server.on("/readID", handleID);
    server.on("/readSTS", handleSTS);

    server.on("/cmd", [](){
    int cmdT = server.arg(0).toInt();
    int cmdI = server.arg(1).toInt();
    int cmdA = server.arg(2).toInt();
    int cmdB = server.arg(3).toInt();

    switch(cmdT){
      case 0:activeID(cmdI);break;
      case 1:
        // 点动、停止、力矩会写总线，先拿锁，避免和转发中的包交错。
        if(busLock(300)){
          activeCtrl(cmdI);
          busUnlock();
        }
        break;
      case 9:searchCmd = true;break;
    }
    server.send(200, "text/plain", "OK");
  });

  // SDK 用它判断固件是否支持 TCP 原始包通道。
  server.on("/api/info", [](){
    String info = "{\"firmware\":\"ServoDriverST\",\"version\":\"" FW_VERSION "\"";
    info += ",\"fw_build\":\"" FW_BUILD "\"";
    info += ",\"bridge_port\":" + String(BRIDGE_TCP_PORT);
    info += ",\"mdns\":\"" MDNS_HOSTNAME ".local\"";
    info += ",\"sta_connected\":" + String(WiFi.status() == WL_CONNECTED ? "true" : "false");
    info += ",\"sta_disconnects\":" + String((uint32_t)STA_DISCONNECTS);
    info += ",\"sta_last_reason\":" + String((uint32_t)STA_LAST_REASON);
    info += ",\"rssi\":" + String(WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0);
    info += ",\"sta_ip\":\"" + WiFi.localIP().toString() + "\"";
    info += ",\"bssid\":\"" + WiFi.BSSIDstr() + "\"";
    info += ",\"channel\":" + String(WiFi.channel());
    info += ",\"sta_11n\":" + String(STA_DISABLE_11N ? "false" : "true");
    info += ",\"gw_fail_rounds\":" + String((uint32_t)ndGwFailRounds);
    info += ",\"stalls\":" + String((uint32_t)ndStalls);
    info += ",\"uptime_s\":" + String((uint32_t)(millis() / 1000));
    info += ",\"free_heap\":" + String((uint32_t)ESP.getFreeHeap());
    info += ",\"min_free_heap\":" + String((uint32_t)ESP.getMinFreeHeap());
    info += ",\"byte_order\":\"little\",\"serial_forwarding\":true}";
    server.send(200, "application/json", info);
  });

  // 单播下行故障的诊断结果，见 NETDIAG.h。?capture=1 立即抓一次基线（约 20 秒后再读）。
  server.on("/api/netdiag", [](){
    if(server.hasArg("capture")){ndCaptureRequest = true;}
    server.send(200, "application/json", netdiagJson());
  });

  // Start server
  server.begin();
  DBG_PRINTLN("Server Starts.");
}


void webServerSetup(){
  webCtrlServer();
}


void getMAC(){
  WiFi.mode(WIFI_AP_STA);
  MAC_ADDRESS = WiFi.macAddress();
  DBG_PRINT("MAC:");
  DBG_PRINTLN(WiFi.macAddress());
}


void getIP(){
  IP_ADDRESS = WiFi.localIP();
}


void setAP(){
  WiFi.softAP(AP_SSID, AP_PWD);
  IPAddress myIP = WiFi.softAPIP();
  IP_ADDRESS = myIP;
  DBG_PRINT("AP IP address: ");
  DBG_PRINTLN(myIP);
  WIFI_MODE = 1;
}


bool STA_ENABLED = false;
bool MDNS_RUNNING = false;


void onStaDisconnected(arduino_event_id_t event, arduino_event_info_t info){
  STA_DISCONNECTS++;
  STA_LAST_REASON = info.wifi_sta_disconnected.reason;
}


void setSTA(){
  STA_ENABLED = (strlen(STA_SSID) > 0);
  if(!STA_ENABLED){return;}
  WIFI_MODE = 3;
  WiFi.setHostname(MDNS_HOSTNAME);
  WiFi.setAutoReconnect(true);
  WiFi.onEvent(onStaDisconnected, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
#if STA_DISABLE_11N
  // 局域网只用 11b/g，不用 11n。公司华为 AP 发给本机的单播全走 11n 的 A-MPDU，
  // 实测每隔几十分钟到十几小时会卡住单播下行，只有重新关联才恢复（见 NETDIAG.h）。
  // 关掉 11n 后 AP 不再用聚合发送，用来验证并规避这个问题。热点不受影响。
  esp_wifi_set_protocol(WIFI_IF_STA, WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G);
#endif
  WiFi.begin(STA_SSID, STA_PWD);
}


void startMDNS(){
  if(MDNS_RUNNING){return;}
  if(MDNS.begin(MDNS_HOSTNAME)){
    MDNS.addService("http", "tcp", 80);
    MDNS.addService("stbridge", "tcp", BRIDGE_TCP_PORT);
    MDNS_RUNNING = true;
  }
}


void getWifiStatus(){
  if(!STA_ENABLED){return;}
  if(WiFi.status() == WL_CONNECTED){
    WIFI_MODE = 2;
    getIP();
    WIFI_RSSI = WiFi.RSSI();
    startMDNS();
  }
  else{
    // 断线后除了 setAutoReconnect，每隔 RECONNECT_INTERVAL_MS 主动重连一次，
    // 因为实测掉线后只靠自动重连恢复不了。屏幕上显示热点地址。
    WIFI_MODE = 3;
    IP_ADDRESS = WiFi.softAPIP();
    if(millis() - lastReconnectMs >= RECONNECT_INTERVAL_MS){
      lastReconnectMs = millis();
      WiFi.disconnect(false);
      WiFi.begin(STA_SSID, STA_PWD);
    }
    if(MDNS_RUNNING){
      MDNS.end();
      MDNS_RUNNING = false;
    }
  }
}


void wifiInit(){
  DEV_ROLE  = DEFAULT_ROLE;
  WIFI_MODE = DEFAULT_WIFI_MODE;
  setAP();
  setSTA();
  // 关闭 WiFi 省电模式。默认的 modem sleep 会让局域网里的回包延迟到 100 到 200 ms。
  WiFi.setSleep(false);
}


void OnDataSent(const uint8_t *mac_addr, esp_now_send_status_t status) {
  DBG_PRINT("\r\nLast Packet Send Status:\t");
  DBG_PRINTLN(status == ESP_NOW_SEND_SUCCESS ? "Delivery Success" : "Delivery Fail");
}


void OnDataRecv(const uint8_t * mac, const uint8_t *incomingData, int len) {
  if(DEV_ROLE == 2){
    memcpy(&myData, incomingData, sizeof(myData));
    myData.Spd_send = abs(myData.Spd_send);
    if(myData.Spd_send>0&&myData.Spd_send < 50){
      myData.Spd_send = 0;
    }
    if(busLock(20)){
      st.WritePosEx(myData.ID_send, myData.POS_send, abs(myData.Spd_send), 0);
      busUnlock();
    }

    DBG_PRINT("Bytes received: ");
    DBG_PRINTLN(len);
    DBG_PRINT("POS: ");
    DBG_PRINTLN(myData.POS_send);
    DBG_PRINT("SPEED: ");
    DBG_PRINTLN(abs(myData.Spd_send));
  }
}


void espNowInit(){
  // Set device as a Wi-Fi Station
  WiFi.mode(WIFI_STA);

  // Init ESP-NOW
  if (esp_now_init() != ESP_OK) {
    DBG_PRINTLN("Error initializing ESP-NOW");
    return;
  }

  // Once ESPNow is successfully Init, we will register for Send CB to
  // get the status of Trasnmitted packet
  esp_now_register_send_cb(OnDataSent);
  esp_now_register_recv_cb(OnDataRecv);

  // Register peer
  esp_now_peer_info_t peerInfo={};
  memcpy(peerInfo.peer_addr, broadcastAddress, 6);
  peerInfo.channel = 0;  
  peerInfo.encrypt = false;
  
  // Add peer        
  if (esp_now_add_peer(&peerInfo) != ESP_OK){
    DBG_PRINTLN("Failed to add peer");
    return;
  }

  MAC_ADDRESS = WiFi.macAddress();
  DBG_PRINT("MAC:");
  DBG_PRINTLN(WiFi.macAddress());
}