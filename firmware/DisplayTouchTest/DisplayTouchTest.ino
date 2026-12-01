#include <Arduino.h>

#ifndef SAFEBOX_DISPLAY_TEST_SETUP
#error "Compile com scripts/display-test.sh para aplicar a pinagem correta."
#endif

#include <TFT_eSPI.h>

// TFT_eSPI 2.5.43 mixes Arduino bus numbers with hardware register numbers
// on newer ESP32-S3 cores. Catch the invalid register base before flashing.
#if defined(CONFIG_IDF_TARGET_ESP32S3)
static_assert(REG_SPI_BASE(SPI_PORT) == DR_REG_SPI2_BASE,
              "Endereco SPI invalido: configure USE_FSPI_PORT em TftSetup.h.");
#endif

TFT_eSPI tft;
#if !SAFEBOX_LCD_ONLY
bool touchCalibrated = false;
unsigned long sampleAt = 0;
unsigned long logAt = 0;

void printLcdDiagnostics() {
  // Read directly: TFT_eSPI::readcommand8 uses an indexed ILI9341 protocol.
  // D3 on ST7796S returns a dummy byte, 00, 77, 96 (datasheet section 9.3.17).
  SPIClass &bus = tft.getSPIinstance();
  const uint8_t commands[] = {0xD3, 0x04, 0x0A};
  Serial.println("[DEBUG-LCD] Leitura SPI direta a 1 MHz; retornos brutos:");
  for (uint8_t command : commands) {
    uint8_t response[4];
    digitalWrite(TOUCH_CS, HIGH);
    digitalWrite(TFT_CS, HIGH);
    bus.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
    digitalWrite(TFT_CS, LOW);
    digitalWrite(TFT_DC, LOW);
    bus.transfer(command);
    digitalWrite(TFT_DC, HIGH);
    for (int i = 0; i < 4; i++) response[i] = bus.transfer(0);
    digitalWrite(TFT_CS, HIGH);
    bus.endTransaction();
    Serial.printf("[DEBUG-LCD] reg 0x%02X: %02X %02X %02X %02X\n", command,
                  response[0], response[1], response[2], response[3]);
  }
  Serial.println("[DEBUG-LCD] FF/00 repetidos nao confirmam comunicacao com o LCD.");
  Serial.printf("[DEBUG-LCD] Touch Z=%u; SCK=%d MOSI=%d MISO=%d CS=%d DC=%d RST=%d T_CS=%d\n",
                tft.getTouchRawZ(), TFT_SCLK, TFT_MOSI, TFT_MISO, TFT_CS,
                TFT_DC, TFT_RST, TOUCH_CS);
}
#endif

void showTestScreen() {
  tft.fillScreen(TFT_BLACK);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setTextSize(3);
  tft.setCursor(12, 12);
  tft.println("SafeBox - teste da tela");
  tft.setTextSize(2);
  tft.setCursor(12, 52);
#if SAFEBOX_LCD_ONLY
  tft.println("ST7796S / LCD isolado / SPI 1 MHz");
#else
  tft.println("ST7796S + XPT2046 / 480x320");
#endif

  const uint16_t colors[] = {TFT_RED, TFT_GREEN, TFT_BLUE};
  const char *names[] = {"VERMELHO", "VERDE", "AZUL"};
  for (int i = 0; i < 3; i++) {
    tft.fillRect(i * 160, 90, 160, 52, colors[i]);
    tft.setTextColor(i == 1 ? TFT_BLACK : TFT_WHITE, colors[i]);
    tft.setCursor(i * 160 + 12, 108);
    tft.print(names[i]);
  }

  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setCursor(12, 160);
#if SAFEBOX_LCD_ONLY
  tft.println("Touch e MISO fora deste teste.");
  tft.setCursor(12, 195);
  tft.println("Confirme texto e tres faixas RGB.");
  tft.setCursor(12, 240);
  tft.println("Serial: r=reiniciar tela");
#else
  tft.println("Pressione o touch com a caneta.");
  tft.setCursor(12, 240);
  tft.println(touchCalibrated ? "Touch calibrado nesta sessao." : "X/Y abaixo sao valores brutos.");
  tft.setCursor(12, 270);
  tft.println("Serial: c=calibrar r=tela d=diagn.");
#endif
}

#if !SAFEBOX_LCD_ONLY
void calibrateTouch() {
  Serial.println("Calibracao: toque e segure cada canto indicado na tela.");
  Serial.println("Esta etapa espera pelos 4 toques. RESET reinicia o teste.");
  tft.fillScreen(TFT_BLACK);
  tft.setTextSize(2);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setCursor(45, 130);
  tft.println("Toque nos 4 cantos indicados.");
  uint16_t calibration[5];
  tft.calibrateTouch(calibration, TFT_YELLOW, TFT_BLACK, 20);
  tft.setTouch(calibration);
  touchCalibrated = true;
  Serial.print("Calibracao em RAM: ");
  for (int i = 0; i < 5; i++) {
    if (i) Serial.print(", ");
    Serial.print(calibration[i]);
  }
  Serial.println();
  showTestScreen();
}
#endif

void setup() {
  Serial.begin(115200);
  delay(500);
#if SAFEBOX_LCD_ONLY
  Serial.println("\nTeste LCD ISOLADO: ST7796S, somente escrita, SPI 1 MHz.");
  Serial.printf("Mapa B: SCK=%d MOSI=%d CS=%d DC=%d RESET=%d; MISO desabilitado.\n",
                TFT_SCLK, TFT_MOSI, TFT_CS, TFT_DC, TFT_RST);
  Serial.println("Retire SDO(MISO), T_CLK, T_CS, T_DIN, T_DO e T_IRQ com USB desligado.");
#else
  Serial.println("\nTeste separado do SafeBox: tela e touch apenas.");
  Serial.printf("Mapa B: SCK=%d MOSI=%d MISO=%d CS=%d DC=%d RESET=%d TOUCH_CS=%d\n",
                TFT_SCLK, TFT_MOSI, TFT_MISO, TFT_CS, TFT_DC, TFT_RST, TOUCH_CS);
#endif
  Serial.println("MicroSD fora de uso; T_IRQ desconectado; LED em 3V3.");

  // Deselect only peripherals wired for the selected test mode.
  pinMode(TFT_CS, OUTPUT);
  digitalWrite(TFT_CS, HIGH);
#if !SAFEBOX_LCD_ONLY
  pinMode(TOUCH_CS, OUTPUT);
  digitalWrite(TOUCH_CS, HIGH);
#endif

  tft.init();
  tft.setRotation(1);
  showTestScreen();
  Serial.println("Comandos enviados. Confirme visualmente texto e faixas RGB.");
#if SAFEBOX_LCD_ONLY
  Serial.println("Sem leituras SPI nem acesso ao touch. Envie r para reiniciar a tela.");
#else
  Serial.println("Pressione a tela: X/Y/Z devem aparecer e variar ao tocar.");
  Serial.println("Envie c para calibrar, r para redesenhar ou d para diagnostico.");
  printLcdDiagnostics();
#endif
}

void loop() {
  if (Serial.available()) {
    const char command = Serial.read();
#if !SAFEBOX_LCD_ONLY
    if (command == 'c' || command == 'C') calibrateTouch();
#endif
    if (command == 'r' || command == 'R') {
#if SAFEBOX_LCD_ONLY
      tft.init();
      tft.setRotation(1);
#endif
      showTestScreen();
      Serial.println("Tela redesenhada; confirme a imagem fisicamente.");
    }
#if !SAFEBOX_LCD_ONLY
    if (command == 'd' || command == 'D') printLcdDiagnostics();
#endif
  }

#if SAFEBOX_LCD_ONLY
  delay(10);
#else
  if (millis() - sampleAt < 60) return;
  sampleAt = millis();
  uint16_t x = 0, y = 0;
  const uint16_t pressure = tft.getTouchRawZ();
  bool touched = false;
  if (touchCalibrated) {
    touched = tft.getTouch(&x, &y, 350);
  } else if (pressure > 350) {
    tft.getTouchRaw(&x, &y);
    touched = x > 0 && x < 4095 && y > 0 && y < 4095;
  }

  tft.fillRect(12, 195, 456, 20, TFT_BLACK);
  tft.setCursor(12, 195);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setTextSize(2);
  if (touched) {
    tft.printf("X=%u  Y=%u  Z=%u", x, y, pressure);
    if (millis() - logAt >= 250) {
      Serial.printf("Touch %s: X=%u Y=%u Z=%u\n",
                    touchCalibrated ? "calibrado" : "bruto", x, y, pressure);
      logAt = millis();
    }
  } else {
    tft.print("Aguardando toque...");
  }
  delay(1);
#endif
}
