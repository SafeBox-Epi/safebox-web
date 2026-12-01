#include <Arduino.h>

// Isolated map B plus the user-confirmed SDO -> GPIO1 wire.
constexpr int PIN_SCK=14, PIN_MOSI=21, PIN_MISO=1, PIN_CS=47, PIN_DC=41, PIN_RST=42;
constexpr unsigned HALF_US=50; // <=10 kHz, actual rate includes GPIO overhead.

void tickWrite(uint8_t value) {
  for(int bit=7;bit>=0;--bit) {
    digitalWrite(PIN_MOSI,(value>>bit)&1);
    delayMicroseconds(HALF_US);
    digitalWrite(PIN_SCK,HIGH); delayMicroseconds(HALF_US);
    digitalWrite(PIN_SCK,LOW);
  }
}
uint8_t tickRead() {
  delayMicroseconds(HALF_US);
  digitalWrite(PIN_SCK,HIGH); delayMicroseconds(HALF_US);
  const uint8_t bit=digitalRead(PIN_MISO);
  digitalWrite(PIN_SCK,LOW);
  return bit;
}
void startRead(uint8_t command,bool selected=true) {
  digitalWrite(PIN_CS,HIGH); digitalWrite(PIN_SCK,LOW); digitalWrite(PIN_DC,LOW);
  if(selected) digitalWrite(PIN_CS,LOW);
  tickWrite(command); digitalWrite(PIN_DC,HIGH); digitalWrite(PIN_MOSI,LOW);
}
uint8_t readOne(uint8_t command,bool selected=true) {
  startRead(command,selected);
  uint8_t value=0;
  for(int i=0;i<8;++i) value=(value<<1)|tickRead();
  digitalWrite(PIN_CS,HIGH);
  return value;
}
void writeOne(uint8_t command,uint8_t value) {
  digitalWrite(PIN_CS,LOW);digitalWrite(PIN_DC,LOW);tickWrite(command);
  digitalWrite(PIN_DC,HIGH);tickWrite(value);digitalWrite(PIN_CS,HIGH);
  delay(2);
}
void resetPanel() {
  digitalWrite(PIN_CS,HIGH);digitalWrite(PIN_RST,HIGH);delay(20);
  digitalWrite(PIN_RST,LOW);delay(120);digitalWrite(PIN_RST,HIGH);delay(150);
}
void rawRead(uint8_t command) {
  startRead(command);
  uint8_t bits[40];
  for(int i=0;i<40;++i) bits[i]=tickRead();
  digitalWrite(PIN_CS,HIGH);
  Serial.printf("[READBACK] RAW cmd=%02X bits=",command);
  for(auto b:bits) Serial.print(b);
  Serial.println();
  // Preserve dummy-bit/byte ambiguity for inspection; not automatic ID proof.
  for(int offset: {0,1,8}) {
    Serial.printf("[READBACK] offset=%d bytes=",offset);
    for(int j=0;j<4;++j) {
      uint8_t value=0;
      for(int k=0;k<8;++k) value=(value<<1)|bits[offset+j*8+k];
      Serial.printf("%02X ",value);
    }
    Serial.println();
  }
}
void runDiagnostic() {
  Serial.println("[READBACK] START. Bitbang mode0; SDO GPIO1 is input ONLY.");
  pinMode(PIN_MISO,INPUT);
  for(int pin: {PIN_CS,PIN_DC,PIN_RST,PIN_MOSI,PIN_SCK}) pinMode(pin,OUTPUT);
  digitalWrite(PIN_SCK,LOW);digitalWrite(PIN_MOSI,LOW);digitalWrite(PIN_DC,HIGH);
  resetPanel();
  const uint8_t values[]={0x08,0x48,0x88,0xC8};
  unsigned matched=0;
  for(int pass=0;pass<2;++pass) {
    pinMode(PIN_MISO,pass==0 ? INPUT_PULLDOWN : INPUT_PULLUP);
    delay(5);
    Serial.printf("[READBACK] pull=%s CS_HIGH idle=%d\n",pass==0?"DOWN":"UP",digitalRead(PIN_MISO));
    rawRead(0xD3); // ST7796S device code: 77 96, after dummy/zero fields.
    rawRead(0x04); // RDDID has one dummy clock in serial interface.
    Serial.printf("[READBACK] status_0A=%02X pixel_format_0C=%02X\n",readOne(0x0A),readOne(0x0C));
    for(auto expected:values) {
      writeOne(0x36,expected);
      const uint8_t first=readOne(0x0B);
      const uint8_t second=readOne(0x0B);
      const bool ok=first==expected && second==expected;
      if(ok) ++matched;
      Serial.printf("[READBACK] MADCTL write=%02X read=%02X repeat=%02X %s\n",expected,first,second,ok?"MATCH":"MISMATCH");
    }
    Serial.printf("[READBACK] CS_HIGH control_read=%02X (LCD should not drive SDO)\n",readOne(0x0B,false));
  }
  pinMode(PIN_MISO,INPUT);
  resetPanel(); // Restore orientation/defaults; image intentionally not tested.
  Serial.printf("[READBACK] DONE challenges_matched=%u/8. Inspect raw ID and controls.\n",matched);
  Serial.println("[READBACK] No matches is inconclusive: wiring, power, read path or timing may fail.");
  Serial.println("[READBACK] LCD left reset/default; white screen is not this test's verdict.");
}
void setup() {
  Serial.begin(115200);delay(500);
  Serial.println("[READBACK] READY. Send r to test after SDO/PIN_MISO -> GPIO1 is connected.");
}
void loop() {
  if(Serial.available() && Serial.read()=='r') runDiagnostic();
  delay(10);
}
