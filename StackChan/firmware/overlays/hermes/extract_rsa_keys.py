#!/usr/bin/env python3
"""Extract RSA PEM blocks from a StackChan APK/IPA or libapp.so (Flutter release)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

PEM_RE = re.compile(
    rb"-----BEGIN (?:RSA )?PUBLIC KEY-----[\s\S]+?-----END (?:RSA )?PUBLIC KEY-----"
)


def extract(data: bytes) -> list[bytes]:
    return PEM_RE.findall(data)


def main() -> int:
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <apk|ipa|so|dart|any-binary>", file=sys.stderr)
        return 1

    path = Path(sys.argv[1])
    blobs = [path.read_bytes()]
    if path.suffix.lower() == ".apk":
        import zipfile

        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if name.endswith((".so", ".dex", "libapp.so")) or "flutter" in name.lower():
                    blobs.append(zf.read(name))

    seen: set[bytes] = set()
    idx = 0
    for blob in blobs:
        for pem in extract(blob):
            if pem in seen:
                continue
            seen.add(pem)
            idx += 1
            print(f"\n# --- key {idx} ---\n{pem.decode('utf-8', errors='replace')}\n")

    if not seen:
        print("No PUBLIC KEY PEM blocks found.", file=sys.stderr)
        return 2
    print(f"Found {len(seen)} unique public key(s). Copy into overlays/hermes/m5_rsa_keys.h", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
