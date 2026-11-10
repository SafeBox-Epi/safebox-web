#!/bin/sh
set -eu
: "${MQTT_USERNAME:?defina MQTT_USERNAME}"
: "${MQTT_PASSWORD:?defina MQTT_PASSWORD}"
mosquitto_passwd -c -b /mosquitto/data/passwd "$MQTT_USERNAME" "$MQTT_PASSWORD"
# Linhas antes de "user" valem para clientes anônimos (firmware): somente leitura.
printf 'topic read safebox/#\n\nuser %s\ntopic readwrite safebox/#\n' "$MQTT_USERNAME" > /mosquitto/data/acl
chown mosquitto:mosquitto /mosquitto/data/passwd /mosquitto/data/acl
chmod 0600 /mosquitto/data/passwd /mosquitto/data/acl
exec mosquitto -c /mosquitto/config/mosquitto.conf
