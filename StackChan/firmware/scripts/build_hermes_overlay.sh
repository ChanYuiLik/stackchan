#!/usr/bin/env bash
# Build StackChan firmware with Hermes overlay (requires ESP-IDF v5.5.4).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v idf.py >/dev/null 2>&1; then
  echo "ESP-IDF not found. Install ESP-IDF v5.5.4 and run: . \$IDF_PATH/export.sh"
  echo "Then merge overlays/hermes/sdkconfig.defaults.hermes into sdkconfig.defaults"
  exit 1
fi

python3 ./fetch_repos.py

if [[ ! -f sdkconfig.defaults ]] || ! grep -q STACKCHAN_HERMES_OVERLAY sdkconfig.defaults 2>/dev/null; then
  echo "Merging Hermes overlay sdkconfig.defaults..."
  cat overlays/hermes/sdkconfig.defaults.hermes >> sdkconfig.defaults
fi

idf.py set-target esp32s3
idf.py build
echo "Build OK. Flash with: idf.py -p PORT flash"
