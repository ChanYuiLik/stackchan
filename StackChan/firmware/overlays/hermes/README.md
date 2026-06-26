# Hermes firmware overlay

Optional build layer. **Does not delete** upstream firmware code.

## Enable

Merge `sdkconfig.defaults.hermes` into `StackChan/firmware/sdkconfig.defaults` (or copy keys into menuconfig):

- `CONFIG_STACKCHAN_HERMES_OVERLAY=y`
- `CONFIG_OTA_URL` must point at the Hermes bridge OTA endpoint (Xiaozhi voice)
- `CONFIG_STACKCHAN_HERMES_BRIDGE_HOST` is only used for OTA-related Kconfig defaults; **StackChan World** `/stackChan/ws` stays on M5 cloud (`47.113.125.164:12800`) via `secret_logic_hermes.cpp`

Do **not** point `get_server_url()` at the Hermes bridge — the bridge has `/xiaozhi/v1/`, not `/stackChan/ws`.

## Avatar mode: M5 WebSocket auth

Avatar connects to M5 cloud `/stackChan/ws` with an RSA `Authorization` header (not `hi-stack-chan`).
The open-source firmware only ships weak stubs; with the Hermes overlay, `secret_logic_m5_auth.cpp`
builds a real token when `m5_rsa_keys.h` is present.

1. Copy the key template:

   ```bash
   cp overlays/hermes/m5_rsa_keys.h.example overlays/hermes/m5_rsa_keys.h
   ```

2. Paste PEM keys from the **StackChan World** mobile app release build
   (`serverPublicKey` and the BLE public key that pairs with `stackChanBluePrivateKey` in
   `app/lib/util/value_constant.dart`), or from your own StackChan server `manifest/config/config.yaml`.

   To extract from an APK on your machine:

   ```bash
   python3 overlays/hermes/extract_rsa_keys.py /path/to/stackchan.apk
   ```

3. Rebuild and flash firmware. Serial log should show `auth token ok for mac ...` when Avatar connects.

If keys are missing, Avatar shows **M5 auth keys not configured** instead of retrying with an invalid token.

## Disable (original layer)

- Set `CONFIG_STACKCHAN_HERMES_OVERLAY=n` or remove overlay keys from `sdkconfig.defaults`
- Rebuild and flash

Factory recovery: M5Burner official StackChan firmware.
