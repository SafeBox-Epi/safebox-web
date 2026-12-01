#include <Arduino.h>
#include <Arduino_GFX_Library.h>
#include <esp_system.h>
#include <soc/spi_reg.h>
#include "WireProfiles.h"

enum Transport { OPTIMIZED, GENERIC, SOFTWARE, WIRE_TFT, WIRE_VENDOR };
struct Profile {
  const char *name;
  Transport transport;
  int32_t speed;
  int8_t mode;
  bool invert;
  bool longReset;
  bool holdCs;
  bool softwareReset;
};
const Profile profiles[] = {
  {"ESP32SPI 1MHz MODE3", OPTIMIZED, 1000000, SPI_MODE3, false, false, false, false},
  {"ESP32SPI 100kHz MODE3", OPTIMIZED, 100000, SPI_MODE3, false, false, false, false},
  {"ESP32SPI 30614Hz MODE3", OPTIMIZED, 30614, SPI_MODE3, false, false, false, false},
  {"ESP32SPI 10kHz MODE3", OPTIMIZED, 10000, SPI_MODE3, false, false, false, false},
  {"ESP32SPI 30614Hz MODE0", OPTIMIZED, 30614, SPI_MODE0, false, false, false, false},
  {"ESP32SPI 30614Hz MODE1", OPTIMIZED, 30614, SPI_MODE1, false, false, false, false},
  {"ESP32SPI 30614Hz MODE2", OPTIMIZED, 30614, SPI_MODE2, false, false, false, false},
  {"HWSPI 30614Hz MODE0", GENERIC, 30614, SPI_MODE0, false, false, false, false},
  {"SWSPI MODE0 unmeasured clock", SOFTWARE, -1, SPI_MODE0, false, false, false, false},
  {"ESP32SPI inverted 30614Hz MODE3", OPTIMIZED, 30614, SPI_MODE3, true, false, false, false},
  {"ESP32SPI reset500ms 30614Hz MODE3", OPTIMIZED, 30614, SPI_MODE3, false, true, false, false},
  {"GPIO slow TFT_eSPI init MODE0", WIRE_TFT, -1, SPI_MODE0, false, false, false, false},
  {"GPIO slow LCDWIKI init MODE0", WIRE_VENDOR, -1, SPI_MODE0, false, false, false, false},
  {"ESP32SPI CS held low 30614Hz MODE3", OPTIMIZED, 30614, SPI_MODE3, false, false, true, false},
  {"ESP32SPI software reset 30614Hz MODE3", OPTIMIZED, 30614, SPI_MODE3, false, false, false, true}
};
constexpr size_t kCount = sizeof(profiles) / sizeof(profiles[0]);
constexpr uint32_t kMagic = 0x54465432;
// RTC_DATA_ATTR is initialized again on a software reset in this core.
// Validate uninitialized RTC storage before using it in setup().
RTC_NOINIT_ATTR uint32_t magic;
RTC_NOINIT_ATTR uint8_t currentProfile;
RTC_NOINIT_ATTR bool active;
RTC_NOINIT_ATTR bool automatic;
uint32_t completedAt = 0;
uint32_t heartbeatAt = 0;
bool complete = false;
bool failed = false;

class LongResetDisplay : public Arduino_ST7796 {
public:
  explicit LongResetDisplay(Arduino_DataBus *bus) : Arduino_ST7796(bus,42,1,false) {}
protected:
  void tftInit() override {
    pinMode(42,OUTPUT); digitalWrite(42,HIGH); delay(100);
    digitalWrite(42,LOW); delay(500); digitalWrite(42,HIGH); delay(500);
    _bus->batchOperation(st7796_init_operations,sizeof(st7796_init_operations));
    invertDisplay(false);
  }
};

void rebootProfile() {
  Serial.flush();
  delay(30);
  ESP.restart();
}

void runProfile() {
  const Profile &p = profiles[currentProfile];
  Serial.printf("[MATRIX] START T%02u/%u %s\n", currentProfile+1, unsigned(kCount), p.name);
  Serial.println("[MATRIX] SCK14 MOSI21 CS47 DC41 RESET42; MISO absent; no LCD acknowledgement.");
  Serial.flush();
  const uint16_t colors[] = {0xF800,0x07E0,0x001F};
  if (p.transport == WIRE_TFT || p.transport == WIRE_VENDOR) {
    WireProfiles::prepare();
    if(p.transport == WIRE_TFT) WireProfiles::initLcd();
    else WireProfiles::initVendorLcd();
    for(uint8_t i=0;i<3;++i) WireProfiles::rectangle(12+i*44,64,colors[i]);
  } else {
    Arduino_DataBus *bus = nullptr;
    if(p.holdCs) {pinMode(47,OUTPUT);digitalWrite(47,LOW);}
    const int8_t cs = p.holdCs ? GFX_NOT_DEFINED : 47;
    if(p.transport == OPTIMIZED)
      bus = new Arduino_ESP32SPI(41,cs,14,21,GFX_NOT_DEFINED,FSPI);
    else if(p.transport == GENERIC)
      bus = new Arduino_HWSPI(41,cs,14,21,GFX_NOT_DEFINED,new SPIClass(FSPI));
    else
      bus = new Arduino_SWSPI(41,cs,14,21,GFX_NOT_DEFINED);
    if(p.softwareReset) {pinMode(42,OUTPUT);digitalWrite(42,HIGH);delay(200);}
    Arduino_ST7796 *display = p.longReset
      ? static_cast<Arduino_ST7796 *>(new LongResetDisplay(bus))
      : new Arduino_ST7796(bus,p.softwareReset ? GFX_NOT_DEFINED : 42,1,false);
    Serial.println("[MATRIX] begin enter"); Serial.flush();
    if(!display->begin(p.speed,p.mode)) {
      Serial.println("[MATRIX] BEGIN FAILED; sequence paused");
      automatic=false; failed=true; return;
    }
    Serial.println("[MATRIX] begin returned");
    if(p.transport != SOFTWARE)
      Serial.printf("[MATRIX] SPI2 clock register=0x%08lX (requested speed=%ld Hz; not measured on wire)\n",
                    REG_READ(SPI_CLOCK_REG(2)),p.speed);
    if(p.invert) display->invertDisplay(true);
    for(uint8_t i=0;i<3;++i) display->fillRect(12+i*44,64,32,32,colors[i]);
    display->setTextColor(0xFFFF,0x0000);
    display->setTextSize(2);display->setCursor(12,12);
    display->printf("T%02u",currentProfile+1);
    // Objects live until the deliberate reboot between profiles. No bus reuse.
  }
  Serial.printf("[MATRIX] DRAW_DONE T%02u. Observe 3 small RGB squares; this is not LCD ACK.\n", currentProfile+1);
  Serial.flush();
  complete=true;completedAt=millis();
  if(currentProfile+1 == kCount) {
    automatic=false;
    Serial.println("[MATRIX] MATRIX_DONE. Last profile retained; visual result still required.");
  }
}

void setup() {
  Serial.begin(115200);delay(500);
  const esp_reset_reason_t reason=esp_reset_reason();
  if(magic!=kMagic || reason!=ESP_RST_SW || currentProfile>=kCount) {
    magic=kMagic;currentProfile=0;active=false;automatic=false;
  }
  Serial.printf("[MATRIX] boot reset_reason=%d selected=T%02u active=%d auto=%d\n",
                reason,currentProfile+1,active,automatic);
  Serial.println("[MATRIX] a=start all; p=pause progression; c=continue; n=next; r=repeat selected; s=status");
  if(active) runProfile();
  else Serial.println("[MATRIX] READY. Waiting for a; no display outputs configured yet.");
}

void loop() {
  if(Serial.available()) {
    const char c=Serial.read();
    if(c=='a') {currentProfile=0;active=true;automatic=true;rebootProfile();}
    if(c=='p') {automatic=false;Serial.println("[MATRIX] PAUSED; current profile retained.");}
    if(c=='c' && !failed) {automatic=true;completedAt=millis();}
    if(c=='r') {active=true;automatic=false;rebootProfile();}
    if(c=='n' && currentProfile+1<kCount) {++currentProfile;active=true;rebootProfile();}
    if(c=='s') Serial.printf("[MATRIX] selected=T%02u complete=%d failed=%d auto=%d\n",currentProfile+1,complete,failed,automatic);
  }
  if(active && complete && automatic && millis()-completedAt>=8000 && currentProfile+1<kCount) {
    ++currentProfile;rebootProfile();
  }
  if(millis()-heartbeatAt>=5000) {
    heartbeatAt=millis();
    Serial.printf("[MATRIX] alive T%02u complete=%d auto=%d uptime=%lu\n",currentProfile+1,complete,automatic,millis());
  }
  delay(10);
}
