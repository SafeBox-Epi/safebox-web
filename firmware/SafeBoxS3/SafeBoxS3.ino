#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <PubSubClient.h>
#include <Preferences.h>
#include "esp_camera.h"
#include "config.h"

WiFiClient mqttTransport;
PubSubClient mqtt(mqttTransport);
Preferences preferences;
WiFiClient previewTransport;
HTTPClient previewHttp;
String serialLine;
String resultTopic;
uint32_t activeId = 0;
uint32_t reportedId = 0;
unsigned long heartbeatAt = 0, mqttAt = 0, wifiAt = 0;
bool wasConnected = false;
bool discardLine = false;
String previewSession;
String failedPreviewSession;
bool previewRunning = false;
unsigned long previewAt = 0, previewStarted = 0, previewCommandAt = 0;

void stopPreviewCamera() {
  previewHttp.end();
  if (previewRunning) esp_camera_deinit();
  previewRunning = false;
  previewSession = "";
}

bool finalStatus(const String &status) {
  return status == "compliant" || status == "non_compliant" || status == "error";
}

void rememberId(uint32_t id) {
  activeId = id;
  preferences.putUInt("inspection", id);
}

void showResult(JsonDocument &doc, uint32_t id) {
  String status = doc["status"] | "unknown";
  if (!id || id != activeId) return;
  if (finalStatus(status) && reportedId == id) return;
  Serial.printf("Inspecao %lu: %s\n", (unsigned long)id, status.c_str());
  if (finalStatus(status)) {
    reportedId = id;
    Serial.print("EPIs ausentes: ");
    serializeJson(doc["missing_ppe"], Serial);
    Serial.println();
    Serial.println("Resultado do backend; no modo mock NAO e deteccao real de EPI.");
  }
}

void mqttMessage(char *topic, byte *payload, unsigned int length) {
  if (resultTopic != topic) return;
  JsonDocument doc;
  if (!deserializeJson(doc, payload, length)) showResult(doc, doc["inspection_id"] | 0U);
}

int request(const String &method, const String &path, const uint8_t *body,
            size_t length, const char *contentType, JsonDocument &response, uint16_t timeoutMs = 60000) {
  if (WiFi.status() != WL_CONNECTED) return -1;
  WiFiClient transport;
  HTTPClient http;
  if (!http.begin(transport, String(API_BASE_URL) + path)) return -1;
  http.setConnectTimeout(min((uint16_t)5000, timeoutMs));
  http.setTimeout(timeoutMs);
  http.addHeader("X-Device-Key", DEVICE_KEY);
  if (length) http.addHeader("Content-Type", contentType);
  int code = http.sendRequest(method.c_str(), const_cast<uint8_t *>(body), length);
  if (code > 0) {
    String text = http.getString();
    if (deserializeJson(response, text)) {
      Serial.printf("Resposta JSON invalida (HTTP %d). Consulte o estado antes de repetir.\n", code);
      code = -2;
    } else if (code >= 400) {
      Serial.printf("HTTP %d: %s\n", code, response["detail"] | "erro da API");
    }
  } else Serial.printf("Falha HTTP: %d; nenhuma repeticao automatica do envio.\n", code);
  http.end();
  return code;
}

int postJson(const String &path, JsonDocument &body, JsonDocument &response) {
  String data;
  serializeJson(body, data);
  return request("POST", path, reinterpret_cast<const uint8_t *>(data.c_str()),
                 data.length(), "application/json", response);
}

bool heartbeat() {
  JsonDocument body, response;
  body["name"] = DEVICE_NAME;
  body["preview_supported"] = bool(CAMERA_ENABLED);
  int code = postJson(String("/api/devices/") + DEVICE_ID + "/heartbeat", body, response);
  Serial.printf("Heartbeat: %d\n", code);
  heartbeatAt = millis();
  return code == 200;
}

void queryResult() {
  if (!activeId) { Serial.println("Nenhuma inspecao salva. Envie um codigo de cracha."); return; }
  JsonDocument doc;
  int code = request("GET", "/api/inspections/" + String(activeId), nullptr, 0, "", doc);
  if (code == 200) showResult(doc, activeId);
}

bool startCamera(bool forPreview = false) {
  if (!psramFound()) { Serial.println("PSRAM ausente: selecione OPI PSRAM."); return false; }
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  // ESP32-S3 CAM / Freenove-style wiring, same camera pins as ESP32S3_EYE.
  c.pin_d0 = 11; c.pin_d1 = 9; c.pin_d2 = 8; c.pin_d3 = 10;
  c.pin_d4 = 12; c.pin_d5 = 18; c.pin_d6 = 17; c.pin_d7 = 16;
  c.pin_xclk = 15; c.pin_pclk = 13; c.pin_vsync = 6; c.pin_href = 7;
  c.pin_sccb_sda = 4; c.pin_sccb_scl = 5;
  c.pin_pwdn = -1; c.pin_reset = -1;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size = forPreview ? FRAMESIZE_QVGA : FRAMESIZE_VGA;
  c.jpeg_quality = CAMERA_JPEG_QUALITY;
  c.fb_count = forPreview ? 2 : 1;
  c.fb_location = CAMERA_FB_IN_PSRAM;
  c.grab_mode = forPreview ? CAMERA_GRAB_LATEST : CAMERA_GRAB_WHEN_EMPTY;
  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("Camera falhou: 0x%x. Nenhuma inspecao criada.\n", err);
    return false;
  }
  sensor_t *sensor = esp_camera_sensor_get();
  Serial.printf("Sensor PID: 0x%04x (OV5640 = 0x5640)\n", sensor->id.PID);
  // Rotate 180 degrees relative to the previous vertical-flip-only view.
  sensor->set_vflip(sensor, 0);
  sensor->set_hmirror(sensor, 1);
  return true;
}

void servicePreview() {
  if (!CAMERA_ENABLED) return;
  if (previewRunning && millis() - previewStarted >= 30000) {
    failedPreviewSession = previewSession;
    stopPreviewCamera();
    JsonDocument stopped;
    request("DELETE", String("/api/devices/") + DEVICE_ID + "/preview-command", nullptr, 0, "", stopped, 2000);
  }
  if (millis() - previewAt < 100) return;
  previewAt = millis();
  String id = previewSession;
  int code = 0;
  // Controls are checked once a second; frames need not wait on a second HTTP round trip.
  if (!previewRunning || millis() - previewCommandAt >= 1000) {
    if (millis() - previewCommandAt < 1000) return;
    previewCommandAt = millis();
    JsonDocument command;
    code = request("GET", String("/api/devices/") + DEVICE_ID + "/preview-command",
                   nullptr, 0, "", command, 2000);
    if (code != 200 || command.isNull()) { stopPreviewCamera(); return; }
    id = command["session_id"] | "";
    if (!id.length() || id == failedPreviewSession || (command["remaining_ms"] | 0U) < 500) { stopPreviewCamera(); return; }
  }
  if (id != previewSession) {
    stopPreviewCamera();
    if (!startCamera(true)) {
      failedPreviewSession = id;
      JsonDocument stopped;
      request("DELETE", String("/api/devices/") + DEVICE_ID + "/preview-command", nullptr, 0, "", stopped, 2000);
      return;
    }
    previewSession = id;
    previewRunning = true;
    previewStarted = millis();
    String url = String(API_BASE_URL) + "/api/devices/" + DEVICE_ID + "/preview/" + id + "/frame";
    if (!previewHttp.begin(previewTransport, url)) { failedPreviewSession = id; stopPreviewCamera(); return; }
    previewHttp.setReuse(true);
    previewHttp.setConnectTimeout(2000);
    previewHttp.setTimeout(2000);
    previewHttp.addHeader("X-Device-Key", DEVICE_KEY);
    previewHttp.addHeader("Content-Type", "image/jpeg");
    delay(250);
    camera_fb_t *first = esp_camera_fb_get();
    if (first) esp_camera_fb_return(first);
    Serial.println("Previa iniciada (limite 30 segundos).");
  }
  camera_fb_t *frame = esp_camera_fb_get();
  if (!frame) { failedPreviewSession = id; stopPreviewCamera(); return; }
  code = previewHttp.POST(frame->buf, frame->len);
  // Consume the response before reusing the connection for the next frame.
  if (code > 0) previewHttp.getString();
  esp_camera_fb_return(frame);
  if (code != 200) { failedPreviewSession = id; stopPreviewCamera(); }
}

uint32_t inspectBadge(const String &badge) {
  stopPreviewCamera();
  JsonDocument stopped;
  if (request("DELETE", String("/api/devices/") + DEVICE_ID + "/preview-command",
              nullptr, 0, "", stopped, 2000) != 200) {
    Serial.println("Nao foi possivel encerrar a previa; tente novamente.");
    return 0;
  }
  if (!CAMERA_ENABLED) {
    Serial.println("Camera desativada em config.h. Heartbeat/MQTT continuam funcionando.");
    return 0;
  }
  if (!heartbeat()) return 0;
  // Server-side recovery also covers a lost creation response or an ESP reboot.
  JsonDocument current;
  int code = request("GET", String("/api/devices/") + DEVICE_ID + "/active-inspection",
                     nullptr, 0, "", current);
  if (code != 200) return 0; // Never create if recovery state is unknown.
  uint32_t pendingId = 0;
  if (!current.isNull()) {
    pendingId = current["id"] | 0U;
    if (!pendingId) { Serial.println("Estado de recuperacao invalido."); return 0; }
    rememberId(pendingId);
    String state = current["status"] | "";
    if (state != "pending") { queryResult(); return 0; }
    String originalBadge = current["employee"]["nfc_id"] | "";
    if (originalBadge != badge) {
      Serial.println("Ha inspecao pendente de outro cracha. Retome com o cracha original.");
      return 0;
    }
    Serial.printf("Retomando inspecao %lu.\n", (unsigned long)pendingId);
  }
  // Capture BEFORE creating a new inspection; hardware failure must not leave pending rows.
  if (!startCamera()) return 0;
  delay(250);
  camera_fb_t *frame = esp_camera_fb_get();
  if (frame) esp_camera_fb_return(frame); // Discard the first exposure.
  frame = esp_camera_fb_get();
  uint8_t *jpeg = nullptr;
  size_t jpegSize = 0;
  if (frame && frame->format == PIXFORMAT_JPEG && frame->len >= 4 &&
      frame->len <= 5 * 1024 * 1024 && frame->buf[0] == 0xff && frame->buf[1] == 0xd8) {
    jpegSize = frame->len;
    jpeg = static_cast<uint8_t *>(ps_malloc(jpegSize));
    if (jpeg) memcpy(jpeg, frame->buf, jpegSize);
  }
  if (frame) esp_camera_fb_return(frame);
  esp_camera_deinit(); // Releases driver/XCLK; does NOT guarantee removal of sensor power.
  if (!jpeg) { Serial.println("Falha na captura/alocacao; nenhuma nova inspecao criada."); return 0; }
  Serial.printf("JPEG capturado: %u bytes. Driver encerrado.\n", (unsigned)jpegSize);
  if (!pendingId) {
    JsonDocument body, created;
    body["device_id"] = DEVICE_ID;
    body["nfc_id"] = badge;
    code = postJson("/api/inspections", body, created);
    pendingId = created["inspection_id"] | 0U;
    if (code != 201 || !pendingId) {
      free(jpeg);
      Serial.println("Criacao nao confirmada. Reenvie o cracha para consultar/retomar com seguranca.");
      return 0;
    }
    rememberId(pendingId);
  }
  JsonDocument result;
  code = request("POST", "/api/inspections/" + String(pendingId) + "/image",
                 jpeg, jpegSize, "image/jpeg", result);
  free(jpeg);
  if (code == 200) showResult(result, pendingId);
  else {
    queryResult();
    Serial.println("Se ainda pending, reenvie o MESMO cracha para nova captura e upload ao mesmo ID.");
  }
  return pendingId;
}

void serviceStation() {
  static unsigned long checkedAt = 0;
  if (millis() - checkedAt < 1000) return;
  checkedAt = millis();
  JsonDocument command;
  String path = String("/api/station/devices/") + DEVICE_ID;
  int code = request("POST", path + "/claim", nullptr, 0, "", command, 2000);
  if (code != 200 || command.isNull()) return;
  String sid = command["session_id"] | "";
  String badge = command["nfc_id"] | "";
  if (!sid.length() || !badge.length()) return;
  uint32_t id = inspectBadge(badge);
  JsonDocument body, response;
  body["inspection_id"] = id;
  // Do not repeat the photograph if acknowledgement is lost.
  postJson(path + "/sessions/" + sid + "/result", body, response);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  preferences.begin("safebox", false);
  activeId = preferences.getUInt("inspection", 0);
  Serial.println("SafeBox S3: comandos status, heartbeat ou codigo de cracha (ex.: ABC123). Use Nova linha.");
  Serial.printf("Camera: %s; Flash %u MB; PSRAM %u MB\n", CAMERA_ENABLED ? "sob demanda" : "desativada",
    (unsigned)(ESP.getFlashChipSize() / 1048576), (unsigned)(ESP.getPsramSize() / 1048576));
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setSleep(false); // Avoid modem-sleep latency during preview transfers.
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  resultTopic = String("safebox/") + DEVICE_ID + "/inspection/result";
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(mqttMessage);
  mqtt.setBufferSize(2048);
  mqtt.setKeepAlive(120);
  mqtt.setSocketTimeout(3);
}

void loop() {
  unsigned long now = millis();
  bool connected = WiFi.status() == WL_CONNECTED;
  if (!connected) {
    stopPreviewCamera();
    wasConnected = false;
    if (now - wifiAt >= 15000) { wifiAt = now; WiFi.reconnect(); Serial.println("Aguardando Wi-Fi..."); }
  } else {
    if (!wasConnected) {
      wasConnected = true;
      Serial.print("Wi-Fi conectado: "); Serial.println(WiFi.localIP());
      heartbeat();
      queryResult();
    }
    if (millis() - heartbeatAt >= 30000) heartbeat();
    if (!mqtt.connected() && now - mqttAt >= 5000) {
      mqttAt = now;
      String clientId = String(DEVICE_ID) + "-" + String((uint32_t)ESP.getEfuseMac(), HEX);
      if (mqtt.connect(clientId.c_str())) {
        if (mqtt.subscribe(resultTopic.c_str(), 1)) Serial.println("MQTT conectado e inscrito.");
        else mqtt.disconnect();
      }
    }
    mqtt.loop();
    serviceStation();
    servicePreview();
  }
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\r') continue;
    if (ch == '\n') {
      if (!discardLine) {
        serialLine.trim();
        if (!connected) Serial.println("Aguarde o Wi-Fi antes de enviar comandos.");
        else if (serialLine == "status") queryResult();
        else if (serialLine == "heartbeat") heartbeat();
        else if (serialLine.length()) inspectBadge(serialLine);
      }
      serialLine = "";
      discardLine = false;
    } else if (!discardLine) {
      if (serialLine.length() < 100) serialLine += ch;
      else { discardLine = true; serialLine = ""; Serial.println("Codigo muito longo; linha descartada."); }
    }
  }
  delay(10);
}
