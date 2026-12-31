// WIFI_AP settings.
const char* AP_SSID = "ESP32_DEV";
const char* AP_PWD  = "12345678";

// WIFI_STA settings.
// 局域网 WiFi 账号密码放在 wifi_config.h（被 git 忽略），模板见 wifi_config.example.h。
// 没有这个文件，或 STA_SSID 为空，就只开热点。
#if __has_include("wifi_config.h")
#include "wifi_config.h"
#endif
#ifndef STA_SSID
#define STA_SSID ""
#endif
#ifndef STA_PWD
#define STA_PWD ""
#endif
// 局域网是否关闭 11n（1 = 只用 11b/g）。原因见 CONNECT.h 的 setSTA()。
#ifndef STA_DISABLE_11N
#define STA_DISABLE_11N 1
#endif
// 局域网里的 mDNS 名字，电脑用 st-bridge.local 访问。
#ifndef MDNS_HOSTNAME
#define MDNS_HOSTNAME "st-bridge"
#endif

// the MAC address of the device you want to ctrl.
uint8_t broadcastAddress[] = {0x94, 0xB5, 0x55, 0x21, 0x3E, 0xBC};
// uint8_t broadcastAddress[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};


typedef struct struct_message {
  int ID_send;
  int POS_send;
  int Spd_send;
} struct_message;

// Create a struct_message called myData
struct_message myData;


// set the default role here.
// 0 as normal mode.
// 1 as leader, ctrl other device via ESP-NOW.
// 2 as follower, can be controled via ESP-NOW.
#define DEFAULT_ROLE 0


// 热点一直开着。wifi_config.h 里配了 STA_SSID 时，同时连局域网 WiFi（AP+STA）。
// WIFI_MODE：1 只有热点，2 已连上局域网，3 正在连接局域网。
#define DEFAULT_WIFI_MODE 1

// the uart used to control servos.
// GPIO 18 - S_RXD, GPIO 19 - S_TXD, as default.
#define S_RXD 18
#define S_TXD 19

// the IIC used to control OLED screen.
// GPIO 21 - S_SDA, GPIO 22 - S_SCL, as default.
#define S_SCL 22
#define S_SDA 21

#define RSBL_SERVOTYPE 8

#define ST3025_SERVOTYPE 10

// the GPIO used to control RGB LEDs.
// GPIO 23, as default.
#define RGB_LED   23
#define NUMPIXELS 10

// off: {"T":210,"cmd":0}
//  on: {"T":210,"cmd":1}
#define CMD_TORQUE_CTRL 210
// {"T":502,"id":1}
#define CMD_SET_MIDDLE   502
// {"T":121,"id":1,"pos":90,"spd":100,"acc":10}
#define CMD_JOINT 121

// set the max ID.
int MAX_ID = 20;

// 串口转发开机即打开，并且一直开着。USB 和 TCP 8888 端口都转发原始舵机包，见 BUS.h。
bool SERIAL_FORWARDING = true;

// 固件版本，网页 /api/info 返回，SDK 用它判断能否走 TCP 原始包通道。
#define FW_VERSION "st-bridge-1"
// 构建标识，/api/info 的 fw_build 返回。st-bridge-1 是协议版本，SDK 不看这个字段。
#define FW_BUILD "2026-12-31-stable"
#define BRIDGE_TCP_PORT 8888

// USB 串口专门给应用收发舵机包，调试文字默认不输出。改成 1 才打印。
#define DEBUG_SERIAL 0
#if DEBUG_SERIAL
#define DBG_PRINT(...)   Serial.print(__VA_ARGS__)
#define DBG_PRINTLN(...) Serial.println(__VA_ARGS__)
#else
#define DBG_PRINT(...)   do {} while (0)
#define DBG_PRINTLN(...) do {} while (0)
#endif

// OLED Screen Dispaly.
// Row1: MAC address.
// Row2: VCC --- IP address.
// Row3: MODE:Leader/Follower  [AP]/[STA][RSSI]
//       DEFAULT_ROLE: 1-Leader(L)/ 2-Follower(F).
//       DEFAULT_WIFI_MODE: 1-[AP]/ 2-[STA][RSSI] / 3-[TRY:SSID].
//       (no matter what wifi mode you select, you can always ctrl it via ESP-NOW.)
// Row4: the position of servo 1, 2 and 3.
String MAC_ADDRESS;
IPAddress IP_ADDRESS;
byte   SERVO_NUMBER;
byte   DEV_ROLE;
byte   WIFI_MODE;
int    WIFI_RSSI;

// set the interval of the threading.
#define threadingInterval 600
#define clientInterval    10

#if CONFIG_FREERTOS_UNICORE
#define ARDUINO_RUNNING_CORE 0
#else
#define ARDUINO_RUNNING_CORE 1
#endif
#include "RGB_CTRL.h"
#include "STSCTRL.h"
#include "BUS.h"
#include "NETDIAG.h"
#include "CONNECT.h"
#include "BOARD_DEV.h"


void setup() {
  Serial.setRxBufferSize(1024);
  Serial.begin(115200);
  while(!Serial) {}

  busInit();

  InitRGB();

  espNowInit();

  getMAC();
  
  boardDevInit();

  RGBcolor(0, 64, 255);

  servoInit();

  wifiInit();

  webServerSetup();

  RGBoff();

  delay(1000);
  // 开机扫描在转发任务启动前完成，不会和应用的请求冲突。
  pingAll(true);

  // 扫描期间 USB 收到的字节不是完整请求，丢掉。
  while(Serial.available()) { Serial.read(); }
  bridgeBegin();

  threadInit();

  netdiagBegin();
}


void loop() {
  delay(300000);
}


// > > > > > > > > > DOC < < < < < < < < <
// === Develop Board Ctrl ===
// get the MAC address and save it in MAC_ADDRESS;
// getMAC();

// Init GPIO.
// pinMode(PIN_NUM, OUTPUT);
// pinMode(PIN_NUM, INPUT_PULLUP);

// set the level of GPIO.
// digitalWrite(PIN_NUM, LOW);
// digitalWrite(PIN_NUM, HIGH);

// PWM output(GPIO).
// int freq = 50;
// resolution = 12;
// ledcSetup(PWM_NUM, frep, resolution);
// ledcAttachPin(PIN_NUM, PWM_NUM);
// ledcWrite(PWM_NUM, PWM);


// === Servo Ctrl ===
// GPIO 18 as RX, GPIO 19 as TX, init the serial and the servos.
// servoInit();

// set the position as middle pos.
// setMiddle(servoID);
// st.WritePosEx(ID, position, speed, acc);



// === Devices Ctrl ===
// ctrl the RGB.
// 0 < (R, G, B) <= 255
// setSingleLED(LED_ID, matrix.Color(R, G, B));

// init the OLED screen, RGB_LED.
// boardDevInit();

// dispaly the newest information on the screen.
// screenUpdate();