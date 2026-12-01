#include <Arduino.h>
#include <driver/gpio.h>
#include <esp_system.h>

#ifndef SAFEBOX_PIN_DIAGNOSTIC_SETUP
#error "Compile with scripts/display-pin-diagnostic.sh to load the setup in every library source."
#endif
#include <TFT_eSPI.h>

static_assert(REG_SPI_BASE(SPI_PORT) == DR_REG_SPI2_BASE,
              "ESP32-S3 needs USE_FSPI_PORT for this TFT_eSPI version.");

struct TestPin { uint8_t number; const char *name; };
constexpr TestPin kPins[] = {{14, "SCK"}, {21, "MOSI"}, {47, "CS"},
                           {41, "DC"}, {42, "RESET"}};
constexpr size_t kPinCount = sizeof(kPins) / sizeof(kPins[0]);
constexpr uint8_t kAll = (1U << kPinCount) - 1;
constexpr uint8_t kSamples = 20;
TFT_eSPI tft;
bool ready = false;
uint32_t lastHeartbeat = 0;
const char *phase = "boot";

void stage(const char *name) {
  phase = name;
  Serial.printf("[TFT-DIAG] phase=%s uptime=%lu ms\n", name, millis());
  Serial.flush();
}

bool setWeakPattern(uint8_t upMask) {
  bool ok = true;
  for (size_t i = 0; i < kPinCount; ++i) {
    const auto err = gpio_set_pull_mode(static_cast<gpio_num_t>(kPins[i].number),
                                       (upMask & (1U << i)) ? GPIO_PULLUP_ONLY : GPIO_PULLDOWN_ONLY);
    if (err != ESP_OK) {
      Serial.printf("[TFT-DIAG] GPIO%u pull configuration error=%d\n", kPins[i].number, err);
      ok = false;
    }
  }
  return ok;
}

bool sampleWeakPattern(uint8_t expected) {
  bool ok = setWeakPattern(expected);
  delay(20);
  uint8_t highCount[kPinCount] = {};
  for (uint8_t sample = 0; sample < kSamples; ++sample) {
    for (size_t i = 0; i < kPinCount; ++i)
      highCount[i] += gpio_get_level(static_cast<gpio_num_t>(kPins[i].number));
    delay(1);
  }
  Serial.printf("[TFT-DIAG] weak-pull mask=%02X HIGH samples/20:", expected);
  for (size_t i = 0; i < kPinCount; ++i) {
    const uint8_t wanted = (expected & (1U << i)) ? kSamples : 0;
    const bool matches = highCount[i] == wanted;
    Serial.printf(" %s(%u)=%u%s", kPins[i].name, kPins[i].number,
                  highCount[i], matches ? "" : "!");
    ok = matches && ok;
  }
  Serial.println(ok ? " LOCAL_MATCH" : " LOAD_OR_COUPLING_WARNING");
  return ok;
}

bool checkPins() {
  stage("weak-input-tests");
  Serial.println("[TFT-DIAG] Only weak internal pulls; no push-pull outputs during this test.");
  gpio_config_t config = {};
  for (const auto &pin : kPins) config.pin_bit_mask |= 1ULL << pin.number;
  config.mode = GPIO_MODE_INPUT;
  config.pull_down_en = GPIO_PULLDOWN_ENABLE;
  config.pull_up_en = GPIO_PULLUP_DISABLE;
  config.intr_type = GPIO_INTR_DISABLE;
  if (gpio_config(&config) != ESP_OK) return false;

  bool ok = true;
  for (uint8_t round = 0; round < 2; ++round) {
    Serial.printf("[TFT-DIAG] round=%u\n", round + 1);
    ok = sampleWeakPattern(0) && ok;
    for (size_t i = 0; i < kPinCount; ++i)
      ok = sampleWeakPattern(1U << i) && ok;
    ok = sampleWeakPattern(kAll) && ok;
    for (size_t i = 0; i < kPinCount; ++i)
      ok = sampleWeakPattern(kAll ^ (1U << i)) && ok;
  }
  // Hold RESET low weakly until the display driver takes over.
  setWeakPattern(1U << 2); // CS up, remaining inputs down.
  Serial.println(ok ? "[TFT-DIAG] Local GPIO inputs followed all weak pulls."
                    : "[TFT-DIAG] Anomaly: external load, solder bridge, wiring or damaged pin are possibilities.");
  Serial.println("[TFT-DIAG] This does NOT verify solder continuity, jumpers, LCD power, or LCD response.");
  return ok;
}

void printIdleLevels() {
  Serial.print("[TFT-DIAG] Local idle levels:");
  for (const auto &pin : kPins) {
    // Enable only the input buffer; do not replace SPI routing with gpio_config.
    if (gpio_input_enable(static_cast<gpio_num_t>(pin.number)) != ESP_OK) {
      Serial.printf(" GPIO%u=input-error", pin.number);
      continue;
    }
    Serial.printf(" %s(%u)=%d", pin.name, pin.number,
                  gpio_get_level(static_cast<gpio_num_t>(pin.number)));
  }
  Serial.println(" (not a measurement at the LCD connector)");
}

void drawTest() {
  if (!ready) {
    Serial.println("[TFT-DIAG] Drawing blocked; inspect pin warning and reboot to retest.");
    return;
  }
  const uint16_t colors[] = {TFT_RED, TFT_GREEN, TFT_BLUE};
  const char *names[] = {"fill-red", "fill-green", "fill-blue"};
  for (uint8_t i = 0; i < 3; ++i) {
    stage(names[i]);
    const uint32_t started = millis();
    tft.fillScreen(colors[i]);
    Serial.printf("[TFT-DIAG] fill returned in %lu ms\n", millis() - started);
    delay(700);
  }
  stage("stripes-and-text");
  const int16_t bandWidth = tft.width() / 3;
  for (uint8_t i = 0; i < 3; ++i)
    tft.fillRect(i * bandWidth, 0, bandWidth, tft.height(), colors[i]);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setTextSize(2);
  tft.setCursor(8, 12);
  tft.println("SafeBox - teste TFT");
  tft.println("ST7796S / SPI 1 MHz");
  tft.println("14 21 47 41 42");
  stage("draw-complete-await-visual-check");
  Serial.println("[TFT-DIAG] WRITE COMPLETED, NOT LCD ACK. Confirm visible red/green/blue stripes and text.");
  printIdleLevels();
}

void setup() {
  Serial.begin(115200);
  delay(500);
  stage("boot");
  Serial.printf("[TFT-DIAG] chip=%s rev=%u cores=%u reset_reason=%d flash=%lu psram=%lu heap=%lu\n",
                ESP.getChipModel(), ESP.getChipRevision(), ESP.getChipCores(),
                esp_reset_reason(), ESP.getFlashChipSize(), ESP.getPsramSize(), ESP.getFreeHeap());
  setup_t setup;
  tft.getSetup(setup);
  Serial.printf("[TFT-DIAG] TFT_eSPI=%s driver=%04X configured-SPI=%d x100kHz\n",
                setup.version.c_str(), setup.tft_driver, setup.tft_spi_freq);
  for (const auto &pin : kPins) Serial.printf("[TFT-DIAG] %s = GPIO%u\n", pin.name, pin.number);
  Serial.printf("[TFT-DIAG] Library MISO macro=%d; actual SPI.begin uses -1. No LCD ID read.\n", TFT_MISO);
  Serial.println("[TFT-DIAG] Commands: r=reboot and repeat checks, d=redraw, s=state.");

  if (!checkPins()) {
    stage("pin-warning-outputs-blocked");
    return;
  }
  // Remove weak test pulls before the normal SPI/display setup.
  for (const auto &pin : kPins) gpio_set_pull_mode(static_cast<gpio_num_t>(pin.number), GPIO_FLOATING);
  stage("spi-begin-write-only");
  // Avoid TFT_eSPI 2.5.43 remapping MISO=-1 to MOSI, which stalls with this core.
  if (!tft.getSPIinstance().begin(TFT_SCLK, -1, TFT_MOSI, -1)) {
    stage("spi-begin-failed");
    return;
  }
  stage("tft-init-enter");
  tft.init();
  stage("tft-init-returned");
  tft.setRotation(1);
  ready = true;
  drawTest();
}

void loop() {
  if (Serial.available()) {
    const char cmd = Serial.read();
    if (cmd == 'r') { Serial.flush(); ESP.restart(); }
    if (cmd == 'd') drawTest();
    if (cmd == 's') {
      Serial.printf("[TFT-DIAG] state=%s ready=%d\n", phase, ready);
      if (ready) printIdleLevels();
    }
  }
  if (millis() - lastHeartbeat >= 5000) {
    lastHeartbeat = millis();
    Serial.printf("[TFT-DIAG] alive uptime=%lu ms heap=%lu phase=%s\n",
                  millis(), ESP.getFreeHeap(), phase);
  }
  delay(10);
}
