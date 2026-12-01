#include <Arduino.h>
#include <Arduino_GFX_Library.h>

// Same map B, write-only SPI and 1 MHz as DisplayPinDiagnostic.
// GPIO input checks were run separately before this library comparison.
Arduino_ESP32SPI bus(41 /* DC */, 47 /* CS */, 14 /* SCK */,
                     21 /* MOSI */, GFX_NOT_DEFINED /* MISO */, FSPI);
Arduino_ST7796 display(&bus, 42 /* RESET */, 1 /* landscape */, false);
bool ready = false;
uint32_t lastHeartbeat = 0;

void drawTest() {
  if (!ready) return;
  const uint16_t colors[] = {0xF800, 0x07E0, 0x001F};
  const char *names[] = {"RED", "GREEN", "BLUE"};
  for (uint8_t i = 0; i < 3; ++i) {
    Serial.printf("[GFX-DIAG] fill %s start\n", names[i]);
    Serial.flush();
    display.fillScreen(colors[i]);
    Serial.println("[GFX-DIAG] fill returned");
    delay(700);
  }
  const int16_t width = display.width() / 3;
  for (uint8_t i = 0; i < 3; ++i)
    display.fillRect(i * width, 0, width, display.height(), colors[i]);
  display.setTextColor(0xFFFF, 0x0000);
  display.setTextSize(2);
  display.setCursor(8, 12);
  display.println("Arduino_GFX / ST7796S");
  display.println("SPI 1 MHz / mapa B");
  Serial.println("[GFX-DIAG] DRAW COMPLETE. No LCD ACK; confirm visible image.");
  Serial.flush();
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("[GFX-DIAG] GFX Library for Arduino 1.6.9 / ESP32-S3");
  Serial.println("[GFX-DIAG] SCK=14 MOSI=21 CS=47 DC=41 RESET=42 MISO=disabled");
  Serial.println("[GFX-DIAG] begin(1000000) enter");
  Serial.flush();
  ready = display.begin(1000000);
  Serial.printf("[GFX-DIAG] begin returned %s\n", ready ? "true" : "false");
  Serial.println("[GFX-DIAG] Commands: d=redraw; r=reboot");
  drawTest();
}

void loop() {
  if (Serial.available()) {
    const char cmd = Serial.read();
    if (cmd == 'd') drawTest();
    if (cmd == 'r') { Serial.flush(); ESP.restart(); }
  }
  if (millis() - lastHeartbeat >= 5000) {
    lastHeartbeat = millis();
    Serial.printf("[GFX-DIAG] alive uptime=%lu ms ready=%d\n", millis(), ready);
  }
  delay(10);
}
