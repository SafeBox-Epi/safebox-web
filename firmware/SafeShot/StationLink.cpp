#include "StationLink.h"
#include "config.h"

#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <esp_camera.h>
#include <atomic>

namespace {

struct Command {
  DeviceCommand type;
  char badge[101];
};

struct Jpeg {
  uint8_t *data = nullptr;
  size_t size = 0;
  ~Jpeg() { free(data); }
};

QueueHandle_t commands = nullptr;
std::atomic<bool> inspecting{false};
WiFiClient mqttTransport;
PubSubClient mqtt(mqttTransport);
Preferences preferences;
const String devicePath = String("/api/devices/") + DEVICE_ID;
const String stationPath = String("/api/station/devices/") + DEVICE_ID;
const String resultTopic = String("safebox/") + DEVICE_ID + "/inspection/result";
String activeBadge, previewSession;
uint32_t activeId = 0, shownId = 0;
uint8_t activeRequired = 0;
uint32_t heartbeatAt = 0, previewCommandAt = 0, previewFrameAt = 0, previewUntil = 0;
uint32_t resultUntil = 0, resultAt = 0;
bool registered = false;

int request(const char *method, const String &path, JsonDocument &response,
            uint8_t *body = nullptr, size_t size = 0, const char *type = "", uint16_t timeout = 3000) {
  if (WiFi.status() != WL_CONNECTED) return -1;
  WiFiClient transport;
  HTTPClient http;
  if (!http.begin(transport, String(API_BASE_URL) + path)) return -1;
  http.setConnectTimeout(2000);
  http.setTimeout(timeout);
  http.addHeader("X-Device-Key", DEVICE_KEY);
  if (size) http.addHeader("Content-Type", type);
  const int code = http.sendRequest(method, body, size);
  if (code <= 0) return code;
  const auto error = deserializeJson(response, http.getString());
  if (code >= 400) Serial.printf("HTTP %d %s: %s\n", code, path.c_str(), response["detail"] | "erro da API");
  return error && code < 400 ? -2 : code;
}

int postJson(const String &path, const JsonDocument &body, JsonDocument &response) {
  String data;
  serializeJson(body, data);
  return request("POST", path, response, reinterpret_cast<uint8_t *>(data.begin()),
                 data.length(), "application/json");
}

bool capture(Jpeg &jpeg) {
  camera_fb_t *frame = esp_camera_fb_get();
  if (!frame) return false;
  if (frame->format == PIXFORMAT_JPEG && frame->len >= 4 && frame->len <= 512 * 1024 &&
      frame->buf[0] == 0xff && frame->buf[1] == 0xd8 &&
      frame->buf[frame->len - 2] == 0xff && frame->buf[frame->len - 1] == 0xd9) {
    jpeg.data = static_cast<uint8_t *>(ps_malloc(frame->len));
    if (jpeg.data) {
      jpeg.size = frame->len;
      memcpy(jpeg.data, frame->buf, jpeg.size);
    }
  }
  esp_camera_fb_return(frame);
  return jpeg.data != nullptr;
}

void heartbeat() {
  JsonDocument body, response;
  body["name"] = DEVICE_NAME;
  body["preview_supported"] = true;
  const int code = postJson(devicePath + "/heartbeat", body, response);
  registered = code == 200;
  heartbeatAt = millis();
  Serial.printf("Heartbeat: %d\n", code);
}

uint8_t ppeMask(JsonVariantConst field) {
  constexpr const char *keys[] = {"helmet", "vest", "glasses", "mask", "gloves", "boots"};
  static_assert(sizeof(keys) == sizeof(ppeLabels));
  uint8_t mask = 0;
  for (JsonVariantConst value : field.as<JsonArrayConst>()) {
    const char *key = value | "";
    for (size_t i = 0; i < sizeof(keys) / sizeof(*keys); ++i) {
      if (strcmp(key, keys[i]) == 0) mask |= 1U << i;
    }
  }
  return mask;
}

bool showResult(const JsonDocument &doc, uint32_t id) {
  const String status = doc["status"] | "";
  Serial.printf("Inspecao %lu: %s\n", (unsigned long)id, status.c_str());
  if (status != "compliant" && status != "non_compliant" && status != "error") return false;
  if (shownId == id || !activeBadge.length()) return true;
  shownId = id;
  resultUntil = 0;
  Serial.print("EPIs ausentes: ");
  serializeJson(doc["missing_ppe"], Serial);
  Serial.println();
  const uint8_t missing = ppeMask(doc["missing_ppe"]);
  const uint8_t required = doc["required_ppe"].is<JsonArrayConst>() ? ppeMask(doc["required_ppe"]) : activeRequired;
  const PpeChecklist checklist{uint8_t(required | missing), missing};
  if (status == "compliant") {
    showInspectionFeedback(InspectionPhase::Compliant, "Todos os EPIs detectados", checklist);
  } else if (status == "non_compliant") {
    showInspectionFeedback(InspectionPhase::NonCompliant, "Confira os EPIs", checklist);
  } else {
    showInspectionFeedback(InspectionPhase::Error, "A analise falhou");
  }
  return true;
}

bool queryResult() {
  if (!activeId) { Serial.println("Nenhuma inspecao salva."); return false; }
  JsonDocument response;
  const int code = request("GET", "/api/inspections/" + String(activeId), response);
  if (code != 200) return false;
  if (showResult(response, activeId)) return true;
  if (response["status"] == "pending") {
    showInspectionFeedback(InspectionPhase::Error, "Reaproxime o cracha");
    return true;
  }
  return false;
}

void mqttMessage(char *topic, uint8_t *payload, unsigned length) {
  if (resultTopic != topic) return;
  JsonDocument doc;
  if (!deserializeJson(doc, payload, length) && activeId && doc["inspection_id"] == activeId) {
    showResult(doc, activeId);
  }
}

void rememberInspection(uint32_t id, const char *badge, uint8_t required) {
  if (id != activeId) preferences.putUInt("inspection", id);
  activeId = id;
  activeBadge = badge;
  activeRequired = required;
}

uint32_t createInspection(const char *badge, const String &stationSession, uint8_t &required) {
  JsonDocument body, response;
  body["device_id"] = DEVICE_ID;
  body["nfc_id"] = badge;
  if (stationSession.length()) body["station_session_id"] = stationSession;
  int code = postJson("/api/inspections", body, response);
  if (code < 0 && stationSession.length()) code = postJson("/api/inspections", body, response);
  const uint32_t id = response["inspection_id"] | 0U;
  if (code == 201 && id) {
    required = ppeMask(response["required_ppe"]);
    return id;
  }
  showInspectionFeedback(code == 404 ? InspectionPhase::Unknown : InspectionPhase::Error,
                         code == 404 ? badge : "Confira o cadastro");
  return 0;
}

uint32_t inspect(const char *badge, const String &stationSession = "") {
  showInspectionFeedback(InspectionPhase::Checking, badge);
  resultUntil = 0;
  activeBadge = "";
  if (!registered) heartbeat();
  if (!registered) {
    showInspectionFeedback(InspectionPhase::Error, "Verifique a conexao");
    return 0;
  }

  JsonDocument current;
  if (request("GET", devicePath + "/active-inspection", current) != 200) {
    showInspectionFeedback(InspectionPhase::Error, "Verifique a conexao");
    return 0;
  }
  uint32_t id = current["id"] | 0U;
  uint8_t required = ppeMask(current["required_ppe"]);
  if (id && current["employee"]["nfc_id"] != badge) {
    showInspectionFeedback(InspectionPhase::Error, "Outro cracha em analise");
    return 0;
  }
  if (id && current["status"] == "processing") {
    rememberInspection(id, badge, required);
    resultUntil = millis() + 60000;
    return id;
  }
  const bool direct = !stationSession.length();
  if (direct) {
    if (!id) id = createInspection(badge, stationSession, required);
    if (!id) return 0;
    rememberInspection(id, badge, required);
    positionForCapture({required});
  }
  Jpeg jpeg;
  if (!capture(jpeg)) {
    showInspectionFeedback(InspectionPhase::Error, direct ? "Reaproxime o cracha" : "Falha na captura");
    return 0;
  }
  if (!direct) {
    id = createInspection(badge, stationSession, required);
    if (!id) return 0;
    rememberInspection(id, badge, required);
  }
  previewSession = "";
  JsonDocument response;
  const int code = request("POST", "/api/inspections/" + String(id) + "/image", response,
                           jpeg.data, jpeg.size, "image/jpeg", 45000);
  if (code == 200 && showResult(response, id)) return id;
  if (!queryResult()) resultUntil = millis() + 60000;
  return id;
}

void serviceStation() {
  static uint32_t checkedAt = 0;
  if (millis() - checkedAt < 1000 || inspecting.load()) return;
  checkedAt = millis();
  JsonDocument command;
  const String claimPath = stationPath + "/claim";
  int code = request("POST", claimPath, command);
  if (code < 0) code = request("POST", claimPath + "?recover=true", command);
  if (code == 200 && !command.isNull()) {
    const String session = command["session_id"] | "";
    const char *badge = command["nfc_id"] | "";
    if (session.length() && *badge) {
      const bool queuedInspection = inspecting.exchange(true);
      JsonDocument body, response;
      body["inspection_id"] = inspect(badge, session);
      const String path = stationPath + "/sessions/" + session + "/result";
      if (postJson(path, body, response) < 0) postJson(path, body, response);
      if (!queuedInspection) inspecting.store(false);
    }
  }
}

void servicePreview() {
  const uint32_t now = millis();
  if (now - previewCommandAt >= 1000) {
    previewCommandAt = now;
    JsonDocument command;
    const int code = request("GET", devicePath + "/preview-command", command);
    previewSession = code == 200 ? String(command["session_id"] | "") : String();
    previewUntil = millis() + (command["remaining_ms"] | 0U);
  }
  if (!previewSession.length() || int32_t(millis() - previewUntil) >= 0 || now - previewFrameAt < 200) return;
  previewFrameAt = now;
  Jpeg jpeg;
  JsonDocument response;
  if (capture(jpeg) &&
      request("POST", devicePath + "/preview/" + previewSession + "/frame", response,
              jpeg.data, jpeg.size, "image/jpeg") != 200) previewSession = "";
}

void runLink(void *) {
  preferences.begin("safebox", false);
  activeId = preferences.getUInt("inspection", 0);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(mqttMessage);
  mqtt.setBufferSize(1024);
  mqtt.setKeepAlive(120);
  mqtt.setSocketTimeout(2);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  bool connected = false;
  uint32_t mqttAt = 0;
  while (true) {
    const bool online = WiFi.status() == WL_CONNECTED;
    const uint32_t now = millis();
    if (online && (!connected || now - heartbeatAt >= (registered ? 30000 : 5000))) {
      if (!connected) { Serial.print("Wi-Fi conectado: "); Serial.println(WiFi.localIP()); }
      heartbeat();
    }
    if (!online) { registered = false; previewSession = ""; }
    connected = online;
    if (online && !mqtt.connected() && now - mqttAt >= 5000) {
      mqttAt = now;
      const String client = String(DEVICE_ID) + "-" + String(uint32_t(ESP.getEfuseMac()), HEX);
      if (mqtt.connect(client.c_str()) && mqtt.subscribe(resultTopic.c_str(), 1)) Serial.println("MQTT inscrito.");
      else mqtt.disconnect();
    }
    if (online) mqtt.loop();

    Command command;
    if (xQueueReceive(commands, &command, 0) == pdTRUE) {
      if (command.type == DeviceCommand::Inspect) {
        inspect(command.badge);
        inspecting.store(false);
      } else if (command.type == DeviceCommand::Heartbeat) heartbeat();
      else queryResult();
    }
    if (resultUntil && int32_t(millis() - resultUntil) >= 0) {
      resultUntil = 0;
      showInspectionFeedback(InspectionPhase::Error, "Consulte o painel");
    } else if (online && resultUntil && now - resultAt >= 2000) {
      resultAt = millis();
      if (queryResult()) resultUntil = 0;
    }
    if (registered) {
      serviceStation();
      servicePreview();
    }
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}

}  // namespace

bool startStationLink() {
  commands = xQueueCreate(2, sizeof(Command));
  if (!commands) return false;
  if (xTaskCreatePinnedToCore(runLink, "station-link", 8192, nullptr, 1, nullptr, 0) == pdPASS) return true;
  vQueueDelete(commands);
  commands = nullptr;
  return false;
}

bool enqueueDeviceCommand(DeviceCommand type, const char *badge) {
  Command command = {type, {}};
  if (!commands || strlen(badge) >= sizeof(command.badge)) return false;
  if (type == DeviceCommand::Inspect && inspecting.exchange(true)) return false;
  strlcpy(command.badge, badge, sizeof(command.badge));
  if (xQueueSend(commands, &command, 0) == pdTRUE) return true;
  if (type == DeviceCommand::Inspect) inspecting.store(false);
  return false;
}
