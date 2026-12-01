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
#include "StationLink.h"

namespace {

constexpr int displayWidth = 320;
constexpr int displayHeight = 480;
constexpr uint8_t portraitRotation = 0;
constexpr int jpegQuality = 6;
constexpr int initialBrightness = 1;
constexpr int exposureCompensation = 1;
constexpr size_t imageBytes = displayWidth * displayHeight * sizeof(uint16_t);
constexpr int cardMargin = 12;
constexpr int statusWidth = displayWidth - 2 * cardMargin;
constexpr int statusRowHeight = 26;
constexpr int statusMaxHeight = 38 + 3 * statusRowHeight;
constexpr uint32_t panelBackground = 0x151e29;
constexpr uint32_t textColor = 0xf0f5fa;
constexpr uint32_t mutedColor = 0x9fadc0;
constexpr uint32_t neutralColor = 0x78c4ee;
constexpr uint32_t pendingColor = 0xf4cf80;
constexpr uint32_t passedColor = 0x75e5ab;
constexpr uint32_t missingColor = 0xffad91;
constexpr int nfcClock = 39;
constexpr int nfcMiso = 21;
constexpr int nfcMosi = 40;
constexpr int nfcSelect = 1;
constexpr int buzzerPin = 20;
constexpr int rgbPin = 48;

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

struct InspectionFeedback {
  InspectionPhase phase = InspectionPhase::Idle;
  PpeChecklist checklist;
  char detail[64] = {};
  uint32_t until = 0;
};

PortraitDisplay display;
lgfx::LGFX_Sprite statusCard;
ImageBuffer imageBuffers[2];
QueueHandle_t freeBuffers = nullptr;
QueueHandle_t readyBuffers = nullptr;
QueueHandle_t feedbackQueue = nullptr;
StaticSemaphore_t indicatorMutexStorage;
SemaphoreHandle_t indicatorMutex = nullptr;
uint32_t indicatorUntil = 0;
jpeg_dec_handle_t decoder = nullptr;
std::atomic<bool> nfcReady{false};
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
  for (uint32_t attempt = 1;; ++attempt) {
    reader.PCD_Init();
    const byte version = driver.PCD_ReadRegister(MFRC522::PCD_Register::VersionReg);
    const bool ready = version == 0x91 || version == 0x92 || version == 0x88 || version == 0xB2;
    if (ready || attempt == 1 || attempt % 15 == 0) {
      Serial.printf("RC522: %s (VersionReg=0x%02X)\n", ready ? "pronto" : "sem resposta",
                    unsigned(version));
    }
    if (ready) { nfcReady.store(true); break; }
    vTaskDelay(pdMS_TO_TICKS(2000));
  }

  char previousUid[21] = {};
  unsigned misses = 0;
  bool readErrorShown = false;
  while (true) {
    byte atqa[2], length = sizeof(atqa);
    const auto response = reader.PICC_WakeupA(atqa, &length);
    if (response == MFRC522::StatusCode::STATUS_OK || response == MFRC522::StatusCode::STATUS_COLLISION) {
      misses = 0;
      char uid[sizeof(previousUid)] = {};
      if (response == MFRC522::StatusCode::STATUS_OK && reader.PICC_ReadCardSerial()) {
        constexpr char hex[] = "0123456789ABCDEF";
        for (size_t i = 0; i < reader.uid.size && i < sizeof(reader.uid.uidByte); ++i) {
          const byte value = reader.uid.uidByte[i];
          uid[2 * i] = hex[value >> 4];
          uid[2 * i + 1] = hex[value & 0x0F];
        }
        reader.PICC_HaltA();
      }
      if (!uid[0] && !previousUid[0] && !readErrorShown) {
        readErrorShown = true;
        showInspectionFeedback(InspectionPhase::ReadError, "Afaste e tente novamente");
      } else if (uid[0] && strcmp(uid, previousUid) != 0 &&
                 enqueueDeviceCommand(DeviceCommand::Inspect, uid)) {
        strlcpy(previousUid, uid, sizeof(previousUid));
        Serial.printf("NFC: UID=%s\n", uid);
      }
    } else if (response == MFRC522::StatusCode::STATUS_TIMEOUT && (previousUid[0] || readErrorShown) && ++misses >= 3) {
      previousUid[0] = '\0';
      readErrorShown = false;
    }
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}

void drawChecklist(PpeChecklist checklist, bool finalResult) {
  int item = 0;
  constexpr int columnWidth = (statusWidth - 24 - 8) / 2;
  statusCard.setFont(&fonts::DejaVu18);
  statusCard.setTextSize(1);
  statusCard.setTextColor(textColor);
  for (size_t label = 0; label < sizeof(ppeLabels) / sizeof(ppeLabels[0]); ++label) {
    const uint8_t bit = 1U << label;
    if (!(checklist.required & bit)) continue;
    const bool missing = checklist.missing & bit;
    const int x = 12 + (item % 2) * (columnWidth + 8);
    const int y = 34 + (item / 2) * statusRowHeight;
    ++item;
    const uint32_t background = !finalResult ? 0x243243 : missing ? 0x493027 : 0x1e3b34;
    const uint32_t marker = !finalResult ? mutedColor : missing ? missingColor : passedColor;
    statusCard.fillRoundRect(x, y, columnWidth, 22, 6, background);
    if (!finalResult) {
      statusCard.drawCircle(x + 13, y + 11, 4, marker);
    } else if (missing) {
      statusCard.fillRect(x + 12, y + 6, 2, 7, marker);
      statusCard.fillCircle(x + 13, y + 15, 1, marker);
    } else {
      statusCard.drawLine(x + 9, y + 11, x + 12, y + 14, marker);
      statusCard.drawLine(x + 12, y + 14, x + 17, y + 8, marker);
    }
    const char *name = ppeLabels[label];
    // DejaVu on the TFT contains only ASCII glyphs.
    if (strcmp(name, "Óculos") == 0) name = "Oculos";
    if (strcmp(name, "Máscara") == 0) name = "Mascara";
    statusCard.drawString(name, x + 25, y + 11);
  }
}

int drawFeedback(const InspectionFeedback &feedback, bool readerReady) {
  const bool idle = readerReady && feedback.phase == InspectionPhase::Idle;
  const char *title = readerReady ? "Aproxime o cracha" : "Leitor indisponivel";
  uint32_t accent = readerReady ? neutralColor : pendingColor;
  switch (feedback.phase) {
    case InspectionPhase::Idle: break;
    case InspectionPhase::Positioning: title = "Enquadre os EPIs"; accent = pendingColor; break;
    case InspectionPhase::Checking: title = "Analisando"; accent = pendingColor; break;
    case InspectionPhase::Compliant: title = "EPIs em conformidade"; accent = passedColor; break;
    case InspectionPhase::NonCompliant: title = "EPIs nao detectados"; accent = missingColor; break;
    case InspectionPhase::Unknown: title = "Cracha nao cadastrado"; accent = missingColor; break;
    case InspectionPhase::Error: title = "Falha na inspecao"; accent = missingColor; break;
    case InspectionPhase::ReadError: title = "Erro de leitura"; accent = missingColor; break;
  }
  const int rows = (__builtin_popcount(feedback.checklist.required) + 1) / 2;
  const int height = rows ? 38 + rows * statusRowHeight : idle ? 40 : 58;
  statusCard.fillRect(0, 0, statusWidth, height, TFT_BLACK);
  statusCard.fillRoundRect(0, 0, statusWidth, height, 12, panelBackground);
  statusCard.drawRoundRect(0, 0, statusWidth, height, 12, uint32_t(0x35465b));
  statusCard.fillCircle(16, idle ? 20 : 17, 4, accent);
  statusCard.setFont(&fonts::DejaVu24);
  statusCard.setTextDatum(middle_left);
  statusCard.setTextSize(1);
  constexpr int titleWidth = statusWidth - 40;
  const int measuredWidth = statusCard.textWidth(title);
  if (measuredWidth > titleWidth) statusCard.setTextSize(float(titleWidth) / measuredWidth);
  statusCard.setTextColor(textColor);
  statusCard.drawString(title, 28, idle ? 20 : 17);
  if (feedback.checklist.required) {
    drawChecklist(feedback.checklist, feedback.phase == InspectionPhase::Compliant ||
                                     feedback.phase == InspectionPhase::NonCompliant);
  } else if (!idle) {
    const char *detail = feedback.detail[0] ? feedback.detail : readerReady ? "Aproxime o cracha" : "Confira a conexao";
    statusCard.setFont(&fonts::DejaVu18);
    statusCard.setTextSize(1);
    statusCard.setTextColor(mutedColor);
    statusCard.drawString(detail, 28, 42);
  }
  return height;
}

void compositeCard(uint16_t *pixels, const lgfx::LGFX_Sprite &card, int x, int y, int height) {
  constexpr uint16_t backdrop = lgfx::color565(panelBackground >> 16,
                                              uint8_t(panelBackground >> 8), uint8_t(panelBackground));
  constexpr uint16_t blendKey = __builtin_bswap16(backdrop);
  // Discard two low bits per channel before shifting to retain 25% of the camera color.
  constexpr uint16_t channelMask = 0xe79c;
  constexpr uint16_t cardTone = backdrop - ((backdrop & channelMask) >> 2);
  const int width = card.width();
  const auto *source = static_cast<const uint16_t *>(card.getBuffer());
  for (int row = 0; row < height; ++row) {
    uint16_t *output = pixels + (y + row) * displayWidth + x;
    for (int col = 0; col < width; ++col) {
      const uint16_t color = *source++;
      if (!color) continue;
      output[col] = color == blendKey
          ? __builtin_bswap16(cardTone + ((__builtin_bswap16(output[col]) & channelMask) >> 2))
          : color;
    }
  }
}

void renderFrames(void *) {
  int64_t previousFrameAt = 0;
  int bufferIndex = 0;
  InspectionFeedback feedback;
  int statusHeight = 0;
  bool readerReady = false, refreshFeedback = true;
  while (true) {
    xQueueReceive(readyBuffers, &bufferIndex, portMAX_DELAY);
    const int64_t began = esp_timer_get_time();
    const uint8_t rotation = requestedRotation.load();
    if (display.getRotation() != rotation) {
      display.setRotation(rotation);
    }
    if (xQueueReceive(feedbackQueue, &feedback, 0) == pdTRUE) {
      refreshFeedback = true;
    }
    if (readerReady != nfcReady.load()) {
      readerReady = nfcReady.load();
      refreshFeedback = true;
    }
    if (feedback.until && int32_t(millis() - feedback.until) >= 0) {
      feedback = {};
      refreshFeedback = true;
    }
    if (refreshFeedback) {
      statusHeight = drawFeedback(feedback, readerReady);
      refreshFeedback = false;
    }
    auto *pixels = imageBuffers[bufferIndex].pixels;
    compositeCard(pixels, statusCard, cardMargin, displayHeight - cardMargin - statusHeight, statusHeight);
    display.pushImageDMA(0, 0, displayWidth, displayHeight, pixels);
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
  static String line;
  while (Serial.available()) {
    const char command = Serial.read();
    if (command == '\r') continue;
    if (command == '\n') {
      line.trim();
      if (line.startsWith("inspect ") && line.length() > 8) {
        if (!enqueueDeviceCommand(DeviceCommand::Inspect, line.c_str() + 8)) Serial.println("Inspecao ocupada ou cracha invalido.");
      } else if (line == "status") {
        enqueueDeviceCommand(DeviceCommand::Status);
      } else if (line == "heartbeat") {
        enqueueDeviceCommand(DeviceCommand::Heartbeat);
      } else if (line.length()) {
        Serial.println("Use inspect <cracha>, status ou heartbeat.");
      }
      line = "";
      continue;
    }
    if (line.length() || command == 'i' || command == 's' || command == 'h') {
      if (line.length() <= 108) line += command;
      continue;
    }
    if (command == 'b' || (command >= '0' && command <= '3')) {
      if (xSemaphoreTake(indicatorMutex, 0) != pdTRUE) {
        Serial.println("Afaste a tag para usar o teste manual.");
        continue;
      }
      if (command == 'b') {
        Serial.println(beep(250) ? "Buzzer: pulso enviado" : "Buzzer: falha no RMT");
      } else {
        indicatorUntil = 0;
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
  if (!freeBuffers || !readyBuffers || !feedbackQueue) return false;
  statusCard.setColorDepth(lgfx::rgb565_2Byte);
  statusCard.setPsram(true);
  if (!statusCard.createSprite(statusWidth, statusMaxHeight)) return false;
  for (int index = 0; index < 2; ++index) xQueueSend(freeBuffers, &index, portMAX_DELAY);

  jpeg_dec_config_t config = DEFAULT_JPEG_DEC_CONFIG();
  config.output_type = JPEG_PIXEL_FORMAT_RGB565_BE;
  if (jpeg_dec_open(&config, &decoder) != JPEG_ERR_OK || !startCamera()) return false;

  lastReport = millis();
  return xTaskCreatePinnedToCore(renderFrames, "preview-display", 4096,
                                 nullptr, 1, nullptr, 0) == pdPASS;
}

}  // namespace

void positionForCapture(PpeChecklist checklist) {
  InspectionFeedback feedback{InspectionPhase::Positioning, checklist};
  xQueueOverwrite(feedbackQueue, &feedback);
  vTaskDelay(pdMS_TO_TICKS(3000));
  feedback.phase = InspectionPhase::Checking;
  strlcpy(feedback.detail, "Aguarde a analise", sizeof(feedback.detail));
  xQueueOverwrite(feedbackQueue, &feedback);
}

void showInspectionFeedback(InspectionPhase phase, const char *detail, PpeChecklist checklist) {
  xSemaphoreTake(indicatorMutex, portMAX_DELAY);
  const bool checking = phase == InspectionPhase::Checking;
  const bool compliant = phase == InspectionPhase::Compliant;
  const bool result = compliant || phase == InspectionPhase::NonCompliant;
  indicatorUntil = checking ? 0 : millis() + (result ? 8000 : 5000);
  InspectionFeedback feedback{phase, checklist, {}, indicatorUntil};
  strlcpy(feedback.detail, detail, sizeof(feedback.detail));
  xQueueOverwrite(feedbackQueue, &feedback);
  rgbLedWrite(rgbPin, compliant ? 0 : 48, compliant ? 48 : checking ? 32 : 0, 0);
  beep(checking ? 100 : compliant ? 280 : 145);
  if (!checking && !compliant) {
    vTaskDelay(pdMS_TO_TICKS(290));
    beep(145);
  }
  xSemaphoreGive(indicatorMutex);
}

void setup() {
  Serial.begin(115200);
  Serial.println("SafeShot - inspect <cracha>, status, heartbeat");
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
  feedbackQueue = xQueueCreate(1, sizeof(InspectionFeedback));
  previewReady = preparePreview();
  if (!previewReady) {
    esp_camera_deinit();
    if (decoder) jpeg_dec_close(decoder);
    statusCard.deleteSprite();
    for (auto &buffer : imageBuffers) heap_caps_free(buffer.pixels);
    if (freeBuffers) vQueueDelete(freeBuffers);
    if (readyBuffers) vQueueDelete(readyBuffers);
    if (feedbackQueue) vQueueDelete(feedbackQueue);
    showError("Falha na previa");
    return;
  }

  if (!startStationLink()) Serial.println("SafeBox: falha ao iniciar a rede");
  // The reader can wait for RF replies while the higher-priority decoder runs.
  if (xTaskCreatePinnedToCore(scanNfc, "nfc-reader", 4096, nullptr, 0, nullptr, 1) != pdPASS) {
    Serial.println("RC522: falha ao criar tarefa");
  }
}

void loop() {
  if (!previewReady) {
    delay(100);
    return;
  }
  readCommands();
  if (xSemaphoreTake(indicatorMutex, 0) == pdTRUE) {
    if (indicatorUntil && int32_t(millis() - indicatorUntil) >= 0) {
      indicatorUntil = 0;
      rgbLedWrite(rgbPin, 0, 0, 0);
    }
    xSemaphoreGive(indicatorMutex);
  }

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
