#pragma once
#define WIFI_SSID "SEU_WIFI_2G4"
#define WIFI_PASSWORD "SUA_SENHA"
#define API_BASE_URL "http://192.168.100.26:8000"
#define DEVICE_KEY "COPIE_DO_ENV_LOCAL"
#define DEVICE_ID "safebox-01"
#define DEVICE_NAME "SafeBox ESP32-S3 OV5640"
#define MQTT_HOST "192.168.100.26"
#define MQTT_PORT 1883
// false = heartbeat/MQTT only. Disconnect the camera physically with USB unplugged.
#define CAMERA_ENABLED false
// Start with VGA. Larger jpeg_quality means more compression (10..63).
#define CAMERA_JPEG_QUALITY 20
