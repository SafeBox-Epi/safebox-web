#include <Arduino.h>

// LCD signal wires must be removed from LCD before this test.
// One loose far end returns to GPIO1. No LCD library or SPI peripheral.
constexpr int receiver=1;
const int sources[]={14,21,47,41,42};
const char *names[]={"SCK","MOSI","CS","DC","RESET"};
const uint8_t pattern[]={0,1,0,1,1,0,0,1,0,0,1,1,1,0,1,0};

void runLoopback() {
  pinMode(receiver,INPUT_PULLDOWN);
  for(int source:sources) pinMode(source,INPUT_PULLDOWN);
  Serial.println("[LOOPBACK] START; receiver=GPIO1; LCD signals must be disconnected.");
  unsigned matches=0;
  for(unsigned index=0;index<5;++index) {
    const int source=sources[index];
    digitalWrite(source,LOW);pinMode(source,OUTPUT);
    unsigned correct=0;
    Serial.printf("[LOOPBACK] source=GPIO%d name=%s expected=0101100100111010 received=",source,names[index]);
    for(auto level:pattern) {
      digitalWrite(source,level);delay(10);
      unsigned high=0;
      for(int sample=0;sample<10;++sample) {
        high+=digitalRead(receiver);delay(1);
      }
      bool stable=high==0||high==10;
      if(stable && (high==10)==bool(level)) ++correct;
      Serial.print(stable ? (high==10?'1':'0') : '?');
    }
    digitalWrite(source,LOW);pinMode(source,INPUT_PULLDOWN);
    if(correct==16) ++matches;
    Serial.printf(" matched=%u/16 %s\n",correct,correct==16?"PATH_MATCH":"NO_PATH_MATCH");
    Serial.flush();delay(20);
  }
  Serial.printf("[LOOPBACK] DONE matching_sources=%u. One intended source should match.\n",matches);
  Serial.println("[LOOPBACK] A match checks the tested jumper path at this moment, not TFT power or solder beyond it.");
}
void setup() {
  Serial.begin(115200);delay(500);
  Serial.println("[LOOPBACK] READY. Send g only after LCD signals are disconnected and jumper end is on GPIO1.");
}
void loop() {
  if(Serial.available() && Serial.read()=='g') runLoopback();
  delay(10);
}
