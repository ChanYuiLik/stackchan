# Stack-chan Hermes Bridge

Additive overlay service: speaks the **Xiaozhi WebSocket voice protocol** on the device side and forwards conversation to your **Hermes** profile (default: `peterparker`).

Does **not** modify M5 StackChan server/app firmware. Disable by stopping this service and flashing firmware **without** the Hermes overlay.

## Quick start

```bash
cd hermes-bridge
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env
# Edit BRIDGE_PUBLIC_HOST to your Mac LAN IP (not 127.0.0.1)

verify-hermes
stackchan-hermes-bridge
```

## Firmware (Hermes overlay)

### 1. Install build tools and ESP-IDF v5.5.4 (once)

#### Build tools (macOS)

`idf.py build` needs **CMake** on your PATH. If you see `"cmake" must be available on the PATH`, install:

```bash
brew install cmake ninja dfu-util
```

- **cmake** — required to configure the firmware build  
- **ninja** — build system used by ESP-IDF  
- **dfu-util** — USB flashing helper on macOS  

On Apple Silicon, if `cmake` is still not found after install:

```bash
eval "$(/opt/homebrew/bin/brew shellenv)"
```

#### ESP-IDF

`idf.py: command not found` means ESP-IDF is not installed or not loaded in your shell.

```bash
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.4 --recursive https://github.com/espressif/esp-idf.git
cd esp-idf
./install.sh esp32s3
```

Before every build/flash terminal session:

```bash
source ~/esp/esp-idf/export.sh
cmake --version
idf.py --version
```

### 2. Fetch, build, flash

Run these from **`StackChan/firmware`** (not from `~/esp/esp-idf`):

```bash
cd StackChan/firmware
# Edit host/IP in overlays/hermes/sdkconfig.defaults.hermes (match hermes-bridge/.env)
python3 ./fetch_repos.py
idf.py set-target esp32s3
idf.py build

# Find the port (wildcards are NOT expanded by idf.py — use the exact path):
ls /dev/cu.*
idf.py -p /dev/cu.usbmodem1101 flash monitor   # example; yours will differ
```

Stack-chan (CoreS3) is usually `cu.usbmodem*` (on-board USB) or `cu.wchusbserial*` / `cu.usbserial*` (external UART). If `ls /dev/cu.*` only shows `Bluetooth-Incoming-Port`, plug in the device with a **data** USB-C cable, try another port/cable, and on macOS install the [CP210x driver](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers) if needed.

If `fetch_repos.py` says a patch was skipped, run `python3 ./fetch_repos.py` again (it now resets `xiaozhi-esp32` before applying the patch).

**Common build errors**

| Error | Fix |
|-------|-----|
| `build doesn't seem to be a CMake build directory` | `rm -rf build` then retry `idf.py set-target esp32s3` |
| `.component_hash` missing for `lvgl/lvgl` | `rm -rf managed_components/lvgl__lvgl build` then `idf.py set-target esp32s3` |
| `Cannot find ... secret_logic_hermes.cpp` | Enable overlay only after pulling latest firmware (path is `../overlays/hermes/` from `main/`) |
| `lv_imgfont_create` undeclared | Run `rm -rf sdkconfig build` so layered defaults apply (`xiaozhi-esp32/sdkconfig.defaults` enables `CONFIG_LV_USE_IMGFONT`) |
| Boot loop, backtrace shows `mspi_init` / `Failed to init external RAM` | Add `CONFIG_SPIRAM_MODE_QUAD=y` in `sdkconfig.defaults.board` (CoreS3), `rm sdkconfig`, rebuild, `idf.py erase-flash flash` |
| Bridge log: `GET /stackChan/ws` **404** from robot IP | Reflash firmware with fixed overlay (`get_server_url` → M5 cloud, not bridge). Hermes voice uses `/xiaozhi/v1/` only |
| **Connect to server failed** after Hermes flash | Same as above; Wi‑Fi can work while avatar WS was aimed at the bridge |

To return to the original layer:

1. Remove or comment `CONFIG_STACKCHAN_HERMES_OVERLAY` from `sdkconfig.defaults`
2. Rebuild/flash, **or** restore factory firmware with M5Burner

## Endpoints


| Endpoint                 | Purpose                                    |
| ------------------------ | ------------------------------------------ |
| `GET/POST /xiaozhi/ota/` | Device OTA check → returns `websocket.url` |
| `GET /xiaozhi/v1/`       | Xiaozhi voice WebSocket                    |
| `GET /health`            | Bridge health + connected devices          |
| `GET /stackchan/status`  | Connected StackChan sessions               |
| `POST /stackchan/tools/call` | Robot tools (expression, head, LED)    |
| `POST /stackchan/track` | Hand-follow: normalized x,y → head angles |
| `POST /stackchan/track/stop` | Return head to center |


## Cantonese STT

Whisper settings in `.env`:

```env
ASR_BACKEND=whisper_cli
ASR_WHISPER_MODEL=small
ASR_WHISPER_LANGUAGE=zh
ASR_WHISPER_INITIAL_PROMPT=廣東話口語。你叫咩名。你好。今日天氣點呀。
```

For cloud STT (optional, often more accurate on short phrases):

```env
ASR_BACKEND=groq_whisper
GROQ_API_KEY=your_key
```

## Hand tracking (webcam → head)

Mac webcam + MediaPipe steers StackChan head over HTTP (no firmware change).

```bash
pip install -e ".[hand-tracker]"
export STACKCHAN_BRIDGE_URL=http://192.168.1.10:8765
export STACKCHAN_BRIDGE_KEY=stackchan-hermes-dev
stackchan-hand-track
```

See [hand_tracker/README.md](hand_tracker/README.md). StackChan must stay connected to the bridge WebSocket while tracking runs.


## Robot tools (Hermes MCP)

Register the StackChan MCP server in `~/.hermes/config.yaml` (see
[`config/hermes-mcp-stackchan.example.yaml`](config/hermes-mcp-stackchan.example.yaml)):

```yaml
mcp_servers:
  stackchan:
    command: stackchan-mcp-server
    env:
      STACKCHAN_BRIDGE_URL: http://127.0.0.1:8765
      STACKCHAN_BRIDGE_KEY: stackchan-hermes-dev
```

Tools exposed to Hermes:

| Tool | Purpose |
|------|---------|
| `stackchan.set_expression` | `excited`, `happy`, `sad`, `angry`, `thinking`, `sleepy`, `neutral` |
| `stackchan.set_head_angles` | Yaw/pitch in degrees |
| `stackchan.get_head_angles` | Read current pose |
| `stackchan.set_led_color` | Onboard LED |
| `stackchan.look_center` | Look toward user |

**Voice path (default):** STT → `hermes -z` with `HERMES_PROFILE=peterparker` → TTS.
Persona and robot control live in the agent profile (`home/soul.md` + `stackchan` MCP).
The bridge only tags the active `session_id`; it does **not** inject a StackChan persona or
canned replies. Set `ENABLE_VOICE_INTENTS=false` (default) so Hermes MCP moves the face.

`HERMES_USE_CANTONESE_PROMPT=false` (default) — do not wrap utterances with bridge system text.
`TTS_VOICE=zh-HK-HiuGaaiNeural`, `ASR_WHISPER_LANGUAGE=zh`.


## Hermes backends


| `HERMES_BACKEND` | Behavior                                                                        |
| ---------------- | ------------------------------------------------------------------------------- |
| `hermes`         | `hermes -z` CLI with profile soul + MCP toolsets (default)                        |
| `api`            | `POST /v1/responses` on gateway port 8642, falls back to CLI                   |
| `mock`           | Fixed `MOCK_HERMES_RESPONSE`                                                    |


## Requirements

- Python 3.11+
- `hermes` CLI on PATH
- `ffmpeg` for Edge TTS (`TTS_BACKEND=edge`)
- System **libopus** for `opuslib` (macOS: `brew install opus`)
- **cmake**, **ninja**, **dfu-util** for firmware build (macOS: `brew install cmake ninja dfu-util`)
- ESP-IDF v5.5.4 for `idf.py build` / `flash`

