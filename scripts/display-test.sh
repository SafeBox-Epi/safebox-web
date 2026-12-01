#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

cli="${ARDUINO_CLI:-arduino-cli}"
if [[ -x .tools/arduino-cli && -z "${ARDUINO_CLI:-}" ]]; then cli=.tools/arduino-cli; fi
fqbn='esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,CDCOnBoot=default,PartitionScheme=app3M_fat9M_16MB,UploadSpeed=115200'
sketch='firmware/DisplayTouchTest'
output='firmware/build/display-test'
setup_header="$PWD/$sketch/TftSetup.h"

case "${1:-compile}" in
  compile)
    "$cli" compile --fqbn "$fqbn" --jobs 2 \
      --build-property "compiler.cpp.extra_flags=-include \"$setup_header\"" \
      --output-dir "$output" "$sketch"
    ;;
  upload)
    "$0" compile
    printf '%s\n' 'Enviando o teste de tela: substitui o programa em execucao no ESP.'
    "$cli" upload --fqbn "$fqbn" --port "${2:-/dev/ttyACM0}" \
      --input-dir "$output" "$sketch"
    ;;
  monitor)
    "$cli" monitor --port "${2:-/dev/ttyACM0}" --config baudrate=115200
    ;;
  *) printf '%s\n' 'Uso: scripts/display-test.sh [compile|upload|monitor] [/dev/ttyACM0]' >&2; exit 1 ;;
esac
