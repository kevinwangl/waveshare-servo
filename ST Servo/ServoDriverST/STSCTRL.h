#include <SCServo.h>
#include <math.h>


// === SC Servo === TypeNum:5
SCSCL sc;
float ServoDigitalRange_SC  = 1023.0;
float ServoAngleRange_SC    = 210.0;
float ServoDigitalMiddle_SC = 511.0;
#define ServoInitACC_SC      0
#define ServoMaxSpeed_SC     1500
#define MaxSpeed_X_SC        1500
#define ServoInitSpeed_SC    800
int MAX_MIN_OFFSET = 30;


// === ST Servo === TypeNum:9
SMS_STS st;
float ServoDigitalRange_ST  = 4095.0;
float ServoAngleRange_ST    = 360.0;
float ServoDigitalMiddle_ST = 2047.0;
#define ServoInitACC_ST      100
#define ServoMaxSpeed_ST     4000
#define MaxSpeed_X_ST        4000
#define ServoInitSpeed_ST    2000


// set serial feedback.
bool serialFeedback = true;

// set the servo ID list.
byte ID_List[253];
bool Torque_List[253];
int  ServoType[253];

// []: the ID of the servo.
// the buffer of the information read from the active servo.
s16  loadRead[253];
s16  speedRead[253];
byte voltageRead[253];
int  currentRead[253];
s16  posRead[253];
s16  modeRead[253];
s16  temperRead[253];

// []: the num of the active servo.
// use listID[activeNumInList] to get the ID of the active servo.
byte listID[253];
byte searchNum = 0;
bool searchedStatus = false;
bool searchFinished = false;
bool searchCmd      = false;
byte activeNumInList = 0;
s16 activeServoSpeed = 100;
byte servotoSet = 0;

// linkageBuffer to save the angle.
float linkageBuffer[50];

// the buffer of the bytes read from USB-C and servos. 
int usbRead;
int stsRead;


void getFeedBack(byte servoID){
  if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
    if(st.FeedBack(servoID)!=-1){
      posRead[servoID] = st.ReadPos(-1);
      speedRead[servoID] = st.ReadSpeed(-1);
      loadRead[servoID] = st.ReadLoad(-1);
      voltageRead[servoID] = st.ReadVoltage(-1);
      currentRead[servoID] = st.ReadCurrent(-1);
      temperRead[servoID] = st.ReadTemper(-1);
      modeRead[servoID] = st.ReadMode(servoID);
    }else{
      if(serialFeedback){DBG_PRINTLN("FeedBack err");}
    }
  }

}


void servoInit(){
  Serial1.begin(1000000, SERIAL_8N1, S_RXD, S_TXD);
  sc.pSerial = &Serial1;
  st.pSerial = &Serial1;
  // 1M 波特率下舵机 1 ms 内就会回包。默认 100 ms 会让找不到舵机时长时间占住总线。
  sc.IOTimeOut = 10;
  st.IOTimeOut = 10;
  while(!Serial1) {}

  for (int i = 0; i < MAX_ID; i++){
    Torque_List[i] = true;
    ServoType[i]   = -1;
  }
}


// 原固件的 setMiddle、setMode、setID 会写舵机 EPROM（中位校准、工作模式、角度限位、ID），已删除。


void servoStop(byte servoID){
  if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
    st.EnableTorque(servoID, 0);
    delay(10);
    st.EnableTorque(servoID, 1);
  }
  else if(ServoType[servoID] == 5){
    sc.EnableTorque(servoID, 0);
    delay(10);
    sc.EnableTorque(servoID, 1);
  }
  
}


void servoTorque(byte servoID, u8 enableCMD){
  if((ServoType[listID[activeNumInList]] == 9)||(ServoType[listID[activeNumInList]] == RSBL_SERVOTYPE)||(ServoType[listID[activeNumInList]] == ST3025_SERVOTYPE)){
    st.EnableTorque(servoID, enableCMD);
  }
  else if(ServoType[servoID] == 5){
    sc.EnableTorque(servoID, enableCMD);
  }
}
