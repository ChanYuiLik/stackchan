#!/usr/bin/env bash
# Populate overlays/hermes/m5_rsa_keys.h from the official StackChan World APK.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/overlays/hermes/m5_rsa_keys.h"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

APK_URL="https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/1205/StackChan_World_apk.zip"
curl -fsSL -o "$TMP/apk.zip" "$APK_URL"
unzip -q -j "$TMP/apk.zip" -d "$TMP"
APK="$(ls "$TMP"/*.apk | head -1)"
unzip -q -j "$APK" "lib/arm64-v8a/libapp.so" -d "$TMP"

python3 - "$TMP/libapp.so" "$OUT" <<'PY'
import re, sys
from pathlib import Path
data = Path(sys.argv[1]).read_bytes()
pattern = rb"-----BEGIN (?:RSA )?PUBLIC KEY-----[\r\n]+(?:[A-Za-z0-9+/=\r\n]+)-----END (?:RSA )?PUBLIC KEY-----"
keys = re.findall(pattern, data)
if not keys:
    sys.exit("No RSA public keys found in libapp.so")
server = keys[0].decode()
ble = keys[1].decode() if len(keys) > 1 else server
out = Path(sys.argv[2])
out.write_text(f"""/*
 * Auto-generated from official StackChan World APK. Gitignored — do not commit.
 */
#pragma once

static constexpr const char kM5ServerPublicKeyPem[] = R\"({server})\";

static constexpr const char kM5BlePublicKeyPem[] = R\"({ble})\";
""")
print(f"Wrote {out} ({len(keys)} key(s) found)")
PY

echo "Rebuild: idf.py build && idf.py -p PORT flash"
