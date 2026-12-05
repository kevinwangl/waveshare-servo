// 舵机总线调度和原始包转发。
//
// USB 串口和 TCP 8888 端口都把收到的字节原样转发到舵机总线（Serial1），
// 舵机的回包发回给最后一次发数据的那一路。两路都能连，但同一时间只应有一路在用。
//
// busMutex 保护 Serial1。转发任务每轮只在拿到锁时搬运数据；
// 固件自己的读写（网页命令、后台轮询、ESP-NOW 跟随）也必须先拿锁。
// 后台轮询只在转发空闲 BUS_IDLE_POLL_MS 以上时才进行，避免插进应用的请求和回包之间。
#include <WiFi.h>

#define BUS_IDLE_POLL_MS 500

enum BridgeSource : uint8_t { SRC_NONE = 0, SRC_USB = 1, SRC_TCP = 2 };

SemaphoreHandle_t busMutex = NULL;
volatile uint32_t lastBridgeMs = 0;
volatile uint8_t replySource = SRC_NONE;

WiFiServer bridgeServer(BRIDGE_TCP_PORT);
WiFiClient bridgeClient;
TaskHandle_t bridgeTaskHandle = NULL;


void busInit(){
  busMutex = xSemaphoreCreateMutex();
}


bool busLock(uint32_t waitMs){
  return xSemaphoreTake(busMutex, pdMS_TO_TICKS(waitMs)) == pdTRUE;
}


void busUnlock(){
  xSemaphoreGive(busMutex);
}


bool busIdleFor(uint32_t ms){
  return millis() - lastBridgeMs >= ms;
}


void bridgeBegin(){
  bridgeServer.begin();
  bridgeServer.setNoDelay(true);
}


// 只保留一个 TCP 连接，新连接替换旧连接。
void bridgeAcceptClient(){
  WiFiClient incoming = bridgeServer.available();
  if(incoming){
    if(bridgeClient && bridgeClient.connected()){
      bridgeClient.stop();
    }
    bridgeClient = incoming;
    bridgeClient.setNoDelay(true);
    if(replySource == SRC_TCP){
      replySource = SRC_NONE;
    }
  }
}


void bridgeTask(void *pvParameter){
  uint8_t buf[256];
  while(1){
    bridgeAcceptClient();
    bool moved = false;

    if(xSemaphoreTake(busMutex, 0) == pdTRUE){
      int n = Serial.available();
      if(n > 0){
        n = Serial.read(buf, min(n, (int)sizeof(buf)));
        if(n > 0){
          Serial1.write(buf, n);
          replySource = SRC_USB;
          moved = true;
        }
      }

      if(bridgeClient && bridgeClient.connected()){
        n = bridgeClient.available();
        if(n > 0){
          n = bridgeClient.read(buf, min(n, (int)sizeof(buf)));
          if(n > 0){
            Serial1.write(buf, n);
            replySource = SRC_TCP;
            moved = true;
          }
        }
      }

      n = Serial1.available();
      if(n > 0){
        n = Serial1.read(buf, min(n, (int)sizeof(buf)));
        if(n > 0){
          if(replySource == SRC_USB){
            Serial.write(buf, n);
          }
          else if(replySource == SRC_TCP && bridgeClient && bridgeClient.connected()){
            bridgeClient.write(buf, n);
          }
          moved = true;
        }
      }

      xSemaphoreGive(busMutex);
    }

    if(moved){
      lastBridgeMs = millis();
    }
    // 每轮至少让出 1 个 tick，空闲任务才能喂看门狗。
    vTaskDelay(1);
  }
}
