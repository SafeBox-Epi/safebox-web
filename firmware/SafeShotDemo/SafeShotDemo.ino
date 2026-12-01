#include <Arduino.h>
#include <LovyanGFX.hpp>
#include <MFRC522DriverPinSimple.h>
#include <MFRC522DriverSPI.h>
#include <MFRC522v2.h>
#include <SPI.h>
#include <esp_attr.h>
#include <esp_camera.h>
#include <esp_heap_caps.h>
#include <esp_jpeg_dec.h>
#include <esp_timer.h>
#include <atomic>

namespace {

constexpr int displayWidth = 320;
constexpr int displayHeight = 480;
constexpr uint8_t portraitRotation = 0;
constexpr int jpegQuality = 6;
constexpr int initialBrightness = 1;
constexpr int exposureCompensation = 1;
constexpr size_t imageBytes = displayWidth * displayHeight * sizeof(uint16_t);
constexpr int nfcStatusHeight = 52;
constexpr int nfcStatusY = displayHeight - nfcStatusHeight;
constexpr int nfcClock = 39;
constexpr int nfcMiso = 21;
constexpr int nfcMosi = 40;
constexpr int nfcSelect = 1;
constexpr int buzzerPin = 20;
constexpr int rgbPin = 48;
constexpr char demoCard[] = "4A98724F";
constexpr char demoKeyFob[] = "1904D42A";

class PortraitDisplay : public lgfx::LGFX_Device {
  lgfx::Panel_ST7796 panel;
  lgfx::Bus_SPI bus;

public:
  PortraitDisplay() {
    auto busConfig = bus.config();
    busConfig.spi_host = SPI2_HOST;
    busConfig.spi_mode = 0;
    busConfig.freq_write = 8000000;  // Initialize the panel at the validated startup clock.
    busConfig.freq_read = 16000000;
    busConfig.spi_3wire = false;
    busConfig.use_lock = true;
    busConfig.dma_channel = SPI_DMA_CH_AUTO;
    busConfig.pin_sclk = 14;
    busConfig.pin_mosi = 2;
    busConfig.pin_miso = -1;
    busConfig.pin_dc = 41;
    bus.config(busConfig);
    panel.setBus(&bus);

    auto panelConfig = panel.config();
    panelConfig.pin_cs = 47;
    panelConfig.pin_rst = 42;
    panelConfig.pin_busy = -1;
    panelConfig.panel_width = displayWidth;
    panelConfig.panel_height = displayHeight;
    panelConfig.readable = false;
    panelConfig.invert = false;
    panelConfig.rgb_order = false;
    panelConfig.dlen_16bit = false;
    panelConfig.bus_shared = true;
    panel.config(panelConfig);
    setPanel(&panel);
  }

  void useVideoClock() { bus.setClock(80000000); }
};


struct ImageBuffer {
  uint16_t *pixels = nullptr;
  int64_t capturedAt = 0;
};

struct PreviewStats {
  uint32_t displayedFrames = 0;
  uint32_t decodedFrames = 0;
  uint32_t errors = 0;
  uint64_t decodeUs = 0;
  uint64_t displayUs = 0;
  uint64_t latencyUs = 0;
  uint32_t longestIntervalUs = 0;
};

enum class NfcPhase { Idle, Checking, Granted, Denied, Unknown, ReadError };

struct NfcStatus {
  bool ready = false;
  NfcPhase phase = NfcPhase::Idle;
  char uid[21] = {};
};

PortraitDisplay display;
ImageBuffer imageBuffers[2];
QueueHandle_t freeBuffers = nullptr;
QueueHandle_t readyBuffers = nullptr;
QueueHandle_t nfcStatusQueue = nullptr;
StaticSemaphore_t indicatorMutexStorage;
SemaphoreHandle_t indicatorMutex = nullptr;
jpeg_dec_handle_t decoder = nullptr;
std::atomic<uint8_t> requestedRotation{portraitRotation};
portMUX_TYPE statsLock = portMUX_INITIALIZER_UNLOCKED;
PreviewStats stats;
bool previewReady = false;
int brightness = initialBrightness;
uint32_t lastReport = 0;

void showError(const char *message) {
  // Called during setup, before the display task owns the SPI bus.
  display.fillScreen(TFT_BLACK);
  display.setTextColor(TFT_WHITE);
  display.setTextSize(2);
  display.setCursor(12, 12);
  display.println(message);
  Serial.println(message);
}

bool startCamera() {
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = 11;
  config.pin_d1 = 9;
  config.pin_d2 = 8;
  config.pin_d3 = 10;
  config.pin_d4 = 12;
  config.pin_d5 = 18;
  config.pin_d6 = 17;
  config.pin_d7 = 16;
  config.pin_xclk = 15;
  config.pin_pclk = 13;
  config.pin_vsync = 6;
  config.pin_href = 7;
  config.pin_sccb_sda = 4;
  config.pin_sccb_scl = 5;
  config.pin_pwdn = -1;
  config.pin_reset = -1;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  // VGA reserves enough JPEG storage for the sensor's custom portrait window.
  config.frame_size = FRAMESIZE_VGA;
  config.fb_count = 2;
  config.jpeg_quality = jpegQuality;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.grab_mode = CAMERA_GRAB_LATEST;


  esp_err_t result = esp_camera_init(&config);
  if (result != ESP_OK) {
    Serial.printf("esp_camera_init: %s\n", esp_err_to_name(result));
    return false;
  }
  result = esp_camera_set_psram_mode(true);
  if (result != ESP_OK) {
    Serial.printf("PSRAM DMA: %s\n", esp_err_to_name(result));
    return false;
  }

  sensor_t *sensor = esp_camera_sensor_get();
  if (!sensor || sensor->id.PID != OV2640_PID) {
    Serial.println("Este recorte requer o sensor OV2640.");
    return false;
  }

  // OV2640's set_res_raw uses its first argument as the sensor mode (1 = SVGA).
  // Crop the middle 400x600 of its 800x600 image, then scale to 320x480 in the DSP.
  // The JPEG header carries the actual size; the driver's fb.width remains VGA.
  if (sensor->set_res_raw(sensor, 1, 0, 0, 0, 200, 0, 400, 600,
                          displayWidth, displayHeight, true, true) != 0 ||
      sensor->set_quality(sensor, jpegQuality) != 0 ||
      sensor->set_vflip(sensor, !sensor->status.vflip) != 0 ||
      sensor->set_brightness(sensor, brightness) != 0 ||
      sensor->set_ae_level(sensor, exposureCompensation) != 0 ||
      sensor->set_gainceiling(sensor, GAINCEILING_4X) != 0) {
    Serial.println("Falha ao configurar o sensor.");
    return false;
  }

  // Release frames queued before the sensor's window and exposure were applied.
  for (int count = 0; count < 2; ++count) {
    camera_fb_t *frame = esp_camera_fb_get();
    if (!frame) return false;
    esp_camera_fb_return(frame);
  }
  Serial.printf("OV2640, JPEG %dx%d, qualidade %d, brilho %+d, exposicao %+d, vflip %u\n",
                displayWidth, displayHeight, jpegQuality, brightness, exposureCompensation,
                unsigned(sensor->status.vflip));
  return true;
}

bool decodeFrame(const camera_fb_t &frame, int bufferIndex) {
  if (frame.format != PIXFORMAT_JPEG || frame.len == 0) return false;

  jpeg_dec_io_t io = {};
  io.inbuf = frame.buf;
  io.inbuf_len = frame.len;
  io.outbuf = reinterpret_cast<uint8_t *>(imageBuffers[bufferIndex].pixels);
  jpeg_dec_header_info_t header = {};
  if (jpeg_dec_parse_header(decoder, &io, &header) != JPEG_ERR_OK ||
      header.width != displayWidth || header.height != displayHeight) {
    return false;
  }

  int requiredBytes = 0;
  if (jpeg_dec_get_outbuf_len(decoder, &requiredBytes) != JPEG_ERR_OK ||
      requiredBytes != imageBytes) {
    return false;
  }
  return jpeg_dec_process(decoder, &io) == JPEG_ERR_OK;
}

bool beep(unsigned durationMs) {
  // At 1 MHz, this period produces the 3.6 kHz tone selected with the case assembled.
  constexpr unsigned halfPeriodUs = 139;
  static rmt_data_t pulse = {
      .duration0 = halfPeriodUs, .level0 = 1, .duration1 = halfPeriodUs, .level1 = 0};
  const unsigned cycles = durationMs * 1000 / (2 * halfPeriodUs);
  return rmtInit(buzzerPin, RMT_TX_MODE, RMT_MEM_NUM_BLOCKS_1, 1000000)
         && rmtWriteRepeated(buzzerPin, &pulse, 1, cycles);
}

void showNfcResult(NfcStatus &status) {
  status.phase = NfcPhase::Checking;
  xQueueOverwrite(nfcStatusQueue, &status);
  rgbLedWrite(rgbPin, 48, 32, 0);
  beep(100);
  vTaskDelay(pdMS_TO_TICKS(650));

  if (strcmp(status.uid, demoCard) == 0) status.phase = NfcPhase::Granted;
  else if (strcmp(status.uid, demoKeyFob) == 0) status.phase = NfcPhase::Denied;
  else status.phase = status.uid[0] ? NfcPhase::Unknown : NfcPhase::ReadError;

  const bool granted = status.phase == NfcPhase::Granted;
  rgbLedWrite(rgbPin, granted ? 0 : 48, granted ? 48 : 0, 0);
  xQueueOverwrite(nfcStatusQueue, &status);
  Serial.printf("NFC: %s UID=%s\n", granted ? "AUTORIZADO" : "NEGADO", status.uid);
  if (granted) {
    beep(280);
  } else {
    beep(145);
    vTaskDelay(pdMS_TO_TICKS(290));
    beep(145);
  }
  vTaskDelay(pdMS_TO_TICKS(700));
}

void scanNfc(void *) {
  // The display owns SPI2. The RC522 uses SPI3 and has RST wired to 3V3.
  static SPIClass spi(HSPI);
  static MFRC522DriverPinSimple chipSelect(nfcSelect);
  static MFRC522DriverSPI driver(chipSelect, spi, SPISettings(1000000, MSBFIRST, SPI_MODE0));
  static MFRC522 reader(driver);
  // SS is driven in software by MFRC522DriverPinSimple, so SPI3 gets no hardware CS.
  if (!spi.begin(nfcClock, nfcMiso, nfcMosi, -1)) {
    Serial.println("RC522: falha ao iniciar SPI3");
    vTaskDelete(nullptr);
    return;
  }

  // Keep probing until the chip answers, so a loose wire can be fixed without a reboot.
  // 0x91/0x92 = MFRC522 v1/v2, 0x88 = FM17522 clone, 0xB2 = FM17550 clone.
  // 0x00/0xFF means MISO is not being driven: check power, GND, SDA and RST.
  NfcStatus status;
  byte version = 0;
  for (uint32_t attempt = 1;; ++attempt) {
    reader.PCD_Init();
    version = driver.PCD_ReadRegister(MFRC522::PCD_Register::VersionReg);
    status.ready = version == 0x91 || version == 0x92 || version == 0x88 || version == 0xB2;
    if (status.ready || attempt == 1 || attempt % 15 == 0) {
      Serial.printf("RC522: %s (VersionReg=0x%02X)\n", status.ready ? "pronto" : "sem resposta",
                    unsigned(version));
      xQueueOverwrite(nfcStatusQueue, &status);
    }
    if (status.ready) break;
    vTaskDelay(pdMS_TO_TICKS(2000));
  }

  unsigned misses = 0;
  while (true) {
    byte atqa[2], length = sizeof(atqa);
    const auto response = reader.PICC_WakeupA(atqa, &length);
    if (response == MFRC522::StatusCode::STATUS_OK || response == MFRC522::StatusCode::STATUS_COLLISION) {
      misses = 0;
      char uid[sizeof(status.uid)] = {};
      if (response == MFRC522::StatusCode::STATUS_OK && reader.PICC_ReadCardSerial()) {
        constexpr char hex[] = "0123456789ABCDEF";
        for (size_t i = 0; i < reader.uid.size && i < sizeof(reader.uid.uidByte); ++i) {
          const byte value = reader.uid.uidByte[i];
          uid[2 * i] = hex[value >> 4];
          uid[2 * i + 1] = hex[value & 0x0F];
        }
        reader.PICC_HaltA();
      }
      const bool idle = status.phase == NfcPhase::Idle;
      if (idle || (uid[0] && strcmp(uid, status.uid) != 0)) {
        if (idle) xSemaphoreTake(indicatorMutex, portMAX_DELAY);
        memcpy(status.uid, uid, sizeof(uid));
        showNfcResult(status);
      }
    } else if (response == MFRC522::StatusCode::STATUS_TIMEOUT && status.phase != NfcPhase::Idle) {
      if (++misses >= 3) {
        status.phase = NfcPhase::Idle;
        status.uid[0] = '\0';
        rgbLedWrite(rgbPin, 0, 0, 0);
        xQueueOverwrite(nfcStatusQueue, &status);
        xSemaphoreGive(indicatorMutex);
        Serial.println("NFC: retirado");
      }
    }
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}

void drawNfcStatus(const NfcStatus &status) {
  constexpr uint16_t background = 0x0862;
  const bool hasUid = status.uid[0] != '\0';
  const char *title = status.ready ? "NFC pronto" : "NFC indisponivel";
  uint16_t accent = status.ready ? TFT_CYAN : TFT_ORANGE;
  switch (status.phase) {
    case NfcPhase::Idle: break;
    case NfcPhase::Checking: title = "Aguarde..."; accent = TFT_YELLOW; break;
    case NfcPhase::Granted: title = "Cartao autorizado"; accent = TFT_GREEN; break;
    case NfcPhase::Denied: title = "Chaveiro negado"; accent = TFT_RED; break;
    case NfcPhase::Unknown: title = "Tag nao cadastrada"; accent = TFT_RED; break;
    case NfcPhase::ReadError: title = "Erro de leitura"; accent = TFT_RED; break;
  }
  display.startWrite();
  display.fillRect(0, nfcStatusY, displayWidth, nfcStatusHeight, background);
  display.fillRect(0, nfcStatusY, 4, nfcStatusHeight, accent);
  display.setFont(&fonts::Font0);
  display.setTextSize(2);
  display.setTextColor(accent, background);
  display.setCursor(14, nfcStatusY + 7);
  display.print(title);
  display.setTextColor(TFT_WHITE, background);
  display.setCursor(14, nfcStatusY + 29);
  if (hasUid) {
    display.printf("UID %s", status.uid);
  } else {
    display.print(status.phase == NfcPhase::ReadError ? "Afaste e tente novamente"
                  : status.ready ? "Aproxime a tag" : "Confira a conexao");
  }
  display.endWrite();
}

void renderFrames(void *) {
  int64_t previousFrameAt = 0;
  int bufferIndex = 0;
  NfcStatus nfcStatus;
  bool refreshNfcStatus = true;
  while (true) {
    xQueueReceive(readyBuffers, &bufferIndex, portMAX_DELAY);
    const int64_t began = esp_timer_get_time();
    const uint8_t rotation = requestedRotation.load();
    if (display.getRotation() != rotation) {
      display.setRotation(rotation);
      refreshNfcStatus = true;
    }
    if (nfcStatusQueue && xQueueReceive(nfcStatusQueue, &nfcStatus, 0) == pdTRUE) {
      refreshNfcStatus = true;
    }
    if (refreshNfcStatus) {
      drawNfcStatus(nfcStatus);
      refreshNfcStatus = false;
    }
    display.pushImageDMA(0, 0, displayWidth, nfcStatusY, imageBuffers[bufferIndex].pixels);
    display.waitDMA();
    const int64_t finished = esp_timer_get_time();

    portENTER_CRITICAL(&statsLock);
    ++stats.displayedFrames;
    stats.displayUs += finished - began;
    stats.latencyUs += finished - imageBuffers[bufferIndex].capturedAt;
    if (previousFrameAt) {
      stats.longestIntervalUs = max(stats.longestIntervalUs, uint32_t(finished - previousFrameAt));
    }
    portEXIT_CRITICAL(&statsLock);
    previousFrameAt = finished;

    // A buffer becomes writable only after its entire SPI transfer has completed.
    xQueueSend(freeBuffers, &bufferIndex, portMAX_DELAY);
    vTaskDelay(1);
  }
}

void readCommands() {
  while (Serial.available()) {
    const int command = Serial.read();
    if (command == 'b' || (command >= '0' && command <= '3')) {
      if (xSemaphoreTake(indicatorMutex, 0) != pdTRUE) {
        Serial.println("Afaste a tag para usar o teste manual.");
        continue;
      }
      if (command == 'b') {
        Serial.println(beep(250) ? "Buzzer: pulso enviado" : "Buzzer: falha no RMT");
      } else {
        rgbLedWrite(rgbPin, command == '1' ? 48 : 0, command == '2' ? 48 : 0,
                    command == '3' ? 48 : 0);
        Serial.printf("LED: comando %c\n", command);
      }
      xSemaphoreGive(indicatorMutex);
    }
    if (command == 'r') {
      requestedRotation.store(requestedRotation.load() ^ 2);
      Serial.printf("Rotacao da tela: %u\n", unsigned(requestedRotation.load()));
    }
    if (command == '+' || command == '-') {
      const int nextBrightness = constrain(brightness + (command == '+' ? 1 : -1), -2, 2);
      sensor_t *sensor = esp_camera_sensor_get();
      if (sensor->set_brightness(sensor, nextBrightness) == 0) {
        brightness = nextBrightness;
        Serial.printf("Brilho: %+d\n", brightness);
      }
    }
  }
}

void reportStats() {
  const uint32_t now = millis();
  if (now - lastReport < 5000) return;

  portENTER_CRITICAL(&statsLock);
  const PreviewStats snapshot = stats;
  stats = {};
  portEXIT_CRITICAL(&statsLock);

  const double decodedCount = max(uint32_t(1), snapshot.decodedFrames);
  const double displayedCount = max(uint32_t(1), snapshot.displayedFrames);
  Serial.printf("Retrato %dx%d: %.2f quadros/s | decode %.1f ms | tela %.1f ms | "
                "latencia %.1f ms | maior intervalo %.1f ms | falhas %lu | heap %lu\n",
                displayWidth, displayHeight, 1000.0 * snapshot.displayedFrames / (now - lastReport),
                snapshot.decodeUs / decodedCount / 1000, snapshot.displayUs / displayedCount / 1000,
                snapshot.latencyUs / displayedCount / 1000, snapshot.longestIntervalUs / 1000.0,
                static_cast<unsigned long>(snapshot.errors), static_cast<unsigned long>(ESP.getFreeHeap()));
  lastReport = now;
}

bool preparePreview() {
  if (!psramFound()) return false;
  for (auto &buffer : imageBuffers) {
    buffer.pixels = static_cast<uint16_t *>(heap_caps_aligned_alloc(
        64, imageBytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    if (!buffer.pixels) return false;
  }
  freeBuffers = xQueueCreate(2, sizeof(int));
  readyBuffers = xQueueCreate(2, sizeof(int));
  if (!freeBuffers || !readyBuffers) return false;
  for (int index = 0; index < 2; ++index) xQueueSend(freeBuffers, &index, portMAX_DELAY);

  jpeg_dec_config_t config = DEFAULT_JPEG_DEC_CONFIG();
  config.output_type = JPEG_PIXEL_FORMAT_RGB565_BE;
  if (jpeg_dec_open(&config, &decoder) != JPEG_ERR_OK || !startCamera()) return false;

  lastReport = millis();
  return xTaskCreatePinnedToCore(renderFrames, "preview-display", 4096,
                                 nullptr, 1, nullptr, 0) == pdPASS;
}

}  // namespace

void setup() {
  Serial.begin(115200);
  Serial.println("SafeShot - previa em retrato, processamento em dois nucleos");
  if (!display.init()) {
    Serial.println("Falha ao iniciar a tela.");
    return;
  }
  display.setRotation(portraitRotation);
  display.setSwapBytes(false);
  display.initDMA();
  display.fillScreen(TFT_BLACK);
  display.waitDisplay();
  display.useVideoClock();
  indicatorMutex = xSemaphoreCreateMutexStatic(&indicatorMutexStorage);
  rgbLedWrite(rgbPin, 0, 0, 0);
  nfcStatusQueue = xQueueCreate(1, sizeof(NfcStatus));
  previewReady = preparePreview();
  if (!previewReady) {
    esp_camera_deinit();
    if (decoder) jpeg_dec_close(decoder);
    for (auto &buffer : imageBuffers) heap_caps_free(buffer.pixels);
    if (freeBuffers) vQueueDelete(freeBuffers);
    if (readyBuffers) vQueueDelete(readyBuffers);
    if (nfcStatusQueue) vQueueDelete(nfcStatusQueue);
    showError("Falha na previa");
    return;
  }

  // The reader can wait for RF replies while the higher-priority decoder runs.
  if (!nfcStatusQueue ||
      xTaskCreatePinnedToCore(scanNfc, "nfc-reader", 4096, nullptr, 0, nullptr, 1) != pdPASS) {
    Serial.println("RC522: falha ao criar tarefa");
  }
}

void loop() {
  if (!previewReady) {
    delay(100);
    return;
  }
  readCommands();

  int bufferIndex = 0;
  xQueueReceive(freeBuffers, &bufferIndex, portMAX_DELAY);
  camera_fb_t *frame = esp_camera_fb_get();
  bool decoded = false;
  int64_t decodeTime = 0;
  if (frame) {
    imageBuffers[bufferIndex].capturedAt =
        int64_t(frame->timestamp.tv_sec) * 1000000 + frame->timestamp.tv_usec;
    const int64_t began = esp_timer_get_time();
    decoded = decodeFrame(*frame, bufferIndex);
    decodeTime = esp_timer_get_time() - began;
    esp_camera_fb_return(frame);
  }

  portENTER_CRITICAL(&statsLock);
  if (decoded) {
    ++stats.decodedFrames;
    stats.decodeUs += decodeTime;
  } else {
    ++stats.errors;
  }
  portEXIT_CRITICAL(&statsLock);

  xQueueSend(decoded ? readyBuffers : freeBuffers, &bufferIndex, portMAX_DELAY);
  reportStats();
}
