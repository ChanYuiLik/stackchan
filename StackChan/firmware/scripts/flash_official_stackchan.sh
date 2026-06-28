#!/usr/bin/env bash
# Flash official M5 StackChan factory firmware (StackChan-UserDemo) without M5Burner GUI.
# NOT "UIFlow2.0" — that image only shows the UiFlow2 programming UI.
set -euo pipefail

PORT="${1:-/dev/cu.usbmodem3101}"
VERSION="${STACKCHAN_FW_VERSION:-V1.4.2}"
FW_FILE="${STACKCHAN_FW_FILE:-2a01bededaa55d8a2650486cd90845a7.bin}"
CDN="https://m5burner-cdn.m5stack.com/firmware/${FW_FILE}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Downloading StackChan-UserDemo ${VERSION} (factory / StackChan World)..."
curl -fsSL -o "$TMP/firmware.bin" "$CDN"

magic="$(xxd -p -l 2 "$TMP/firmware.bin")"
if [[ "$magic" == "1f8b" ]]; then
  echo "Decompressing gzip firmware..."
  gunzip -c "$TMP/firmware.bin" > "$TMP/flash.bin"
elif [[ "$magic" == "504b" ]]; then
  echo "ERROR: firmware is a zip bundle; use M5Burner or unzip manually." >&2
  exit 1
elif [[ "$(head -c 1 "$TMP/firmware.bin")" == "[" ]]; then
  echo "ERROR: CDN returned JSON, not firmware. Check FW_FILE / network." >&2
  exit 1
else
  cp "$TMP/firmware.bin" "$TMP/flash.bin"
fi

size="$(wc -c < "$TMP/flash.bin" | tr -d ' ')"
echo "Firmware size: ${size} bytes"
if (( size < 1000000 )); then
  echo "ERROR: firmware looks too small (${size} bytes)." >&2
  exit 1
fi

if [[ -z "${IDF_PYTHON_ENV_PATH:-}" ]]; then
  export IDF_PYTHON_ENV_PATH="${HOME}/.espressif/python_env/idf5.5_py3.9_env"
fi
if [[ -f "${HOME}/esp/esp-idf/export.sh" ]]; then
  # shellcheck disable=SC1091
  source "${HOME}/esp/esp-idf/export.sh" >/dev/null 2>&1 || true
fi

ESPTOOL="$(python3 -c 'import esptool, os; print(os.path.join(os.path.dirname(esptool.__file__), "esptool.py"))' 2>/dev/null || true)"
if [[ -z "$ESPTOOL" || ! -f "$ESPTOOL" ]]; then
  ESPTOOL="/Volumes/m5burner 1/M5Burner.app/Contents/Resources/packages/tool/esptool.py"
fi
if [[ ! -f "$ESPTOOL" ]]; then
  ESPTOOL="/Applications/M5Burner.app/Contents/Resources/packages/tool/esptool.py"
fi
if [[ ! -f "$ESPTOOL" ]]; then
  echo "ERROR: esptool.py not found. Install ESP-IDF or M5Burner." >&2
  exit 1
fi

echo "Erasing flash on ${PORT}..."
python3 "$ESPTOOL" --chip esp32s3 --port "$PORT" erase_flash

echo "Flashing official firmware (same as M5Burner: write_flash -z 0x0)..."
python3 "$ESPTOOL" --chip esp32s3 --port "$PORT" --baud 460800 \
  --before default_reset --after hard_reset \
  write_flash -z --flash_mode dio --flash_freq 80m --flash_size detect \
  0x0 "$TMP/flash.bin"

echo "Done. Unplug StackChan, replug — you should see the StackChan welcome screen (not UiFlow2)."
