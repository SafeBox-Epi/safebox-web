#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cli="${ARDUINO_CLI:-arduino-cli}"
if [[ -x .tools/arduino-cli && -z "${ARDUINO_CLI:-}" ]]; then cli=.tools/arduino-cli; fi
fqbn='esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=default,PartitionScheme=app3M_fat9M_16MB,UploadSpeed=115200'
sketch='firmware/DisplayArduinoGfx'
output='firmware/build/arduino-gfx'
case "${1:-compile}" in
  compile)
    "$cli" compile --fqbn "$fqbn" --jobs 2 --output-dir "$output" "$sketch"
    ;;
  upload)
    "$0" compile
    "$cli" upload --fqbn "$fqbn" --port "${2:-/dev/ttyACM0}" --input-dir "$output" "$sketch"
    ;;
  monitor)
    "$cli" monitor --port "${2:-/dev/ttyACM0}" --config baudrate=115200
    ;;
  *) printf '%s\n' 'Use: scripts/display-arduino-gfx.sh [compile|upload|monitor] [/dev/ttyACM0]' >&2; exit 1 ;;
esac
