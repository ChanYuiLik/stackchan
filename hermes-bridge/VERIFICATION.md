# Hermes overlay verification (2026-05-17)

## Hermes `peterparker` profile

| Check | Result |
|-------|--------|
| `hermes -z` with `HERMES_PROFILE=peterparker` | OK (`pong`) |
| Webhook `http://127.0.0.1:8644/health` | Not running (connection refused) |
| API server `http://127.0.0.1:8642/` | Not running (connection refused) |
| Gateway state (`gateway_state.json`) | Telegram connected; api_server/webhook retrying |

**Bridge default backend:** `HERMES_BACKEND=hermes` (CLI), so voice works without API server.

## Bridge

| Check | Result |
|-------|--------|
| `pytest` mock handshake + listen flow | PASS |
| OTA JSON includes `websocket.url` | PASS (unit test) |
| Live `stackchan-hermes-bridge` + WS hello | PASS on `127.0.0.1` when env matches |

## Firmware overlay

| Check | Result |
|-------|--------|
| `CONFIG_STACKCHAN_HERMES_OVERLAY` Kconfig | Added |
| `secret_logic_hermes.cpp` weak override | Added (only when overlay enabled) |
| `fetch_repos.py` | Run successfully |
| `idf.py build` | Skipped — ESP-IDF not installed on this machine |

Use `scripts/build_hermes_overlay.sh` after sourcing ESP-IDF.
