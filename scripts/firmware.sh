#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cli="${ARDUINO_CLI:-arduino-cli}"
if [[ -x .tools/arduino-cli && -z "${ARDUINO_CLI:-}" ]]; then cli=.tools/arduino-cli; fi
fqbn='esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=default,PartitionScheme=app3M_fat9M_16MB,UploadSpeed=115200'
if [[ ! -f firmware/SafeBoxS3/config.h ]]; then
  echo 'Copie config.example.h para config.h e preencha Wi-Fi, API, MQTT e DEVICE_KEY.' >&2
  exit 1
fi
case "${1:-compile}" in
  compile) "$cli" compile --fqbn "$fqbn" --output-dir firmware/build firmware/SafeBoxS3 ;;
  upload)
    "$0" compile
    "$cli" upload --fqbn "$fqbn" --port "${2:-/dev/ttyACM0}" --input-dir firmware/build firmware/SafeBoxS3 ;;
  monitor) "$cli" monitor --port "${2:-/dev/ttyACM0}" --config baudrate=115200 ;;
  *) echo 'Uso: scripts/firmware.sh [compile|upload|monitor] [/dev/ttyACM0]' >&2; exit 1 ;;
esac
