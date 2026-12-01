#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tools_dir="$HOME/.local/share/micro-project/esp32"
cli="${ARDUINO_CLI:-arduino-cli}"
if [[ -z "${ARDUINO_CLI:-}" ]] && ! command -v "$cli" >/dev/null; then
  if [[ -x "$tools_dir/arduino-cli" ]]; then cli="$tools_dir/arduino-cli"
  elif [[ "$(uname -s)" == Linux && -x .tools/arduino-cli ]]; then cli=.tools/arduino-cli
  fi
fi
fqbn='esp32:esp32:esp32s3:CDCOnBoot=default,PSRAM=opi,UploadSpeed=115200'
sketch='firmware/SafeShot'
output='firmware/build/SafeShot'
port="${2:-/dev/ttyACM0}"

compile() {
  if [[ ! -f "$sketch/config.h" ]]; then
    echo "Copie $sketch/config.example.h para $sketch/config.h e preencha Wi-Fi, API, MQTT e DEVICE_KEY." >&2
    exit 1
  fi
  local args=(--fqbn "$fqbn" --output-dir "$output")
  if [[ -x "$tools_dir/ctags" ]]; then
    args+=(--build-property "runtime.tools.ctags.path=$tools_dir")
  fi
  "$cli" compile "${args[@]}" "$sketch"
}

case "${1:-compile}" in
  compile) compile ;;
  upload)
    compile
    "$cli" upload --fqbn "$fqbn" --port "$port" --input-dir "$output" "$sketch" ;;
  monitor) "$cli" monitor --port "$port" --config baudrate=115200 ;;
  *) echo 'Uso: scripts/firmware.sh [compile|upload|monitor] [porta serial]' >&2; exit 1 ;;
esac
