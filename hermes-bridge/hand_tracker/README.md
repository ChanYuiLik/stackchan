# Hand tracker (webcam → StackChan head)

Uses OpenCV + MediaPipe Hands on your Mac to steer StackChan's head via the Hermes bridge.

## Prerequisites

1. `stackchan-hermes-bridge` running with StackChan connected (voice WebSocket active).
2. Install dependencies:

```bash
cd hermes-bridge
pip install -e ".[hand-tracker]"
```

## Environment

```bash
export STACKCHAN_BRIDGE_URL=http://192.168.1.10:8765
export STACKCHAN_BRIDGE_KEY=stackchan-hermes-dev
```

## Run

```bash
python -m hand_tracker.track_hands
```

Options:

- `--camera 0` — webcam index
- `--hz 15` — send rate (bridge also rate-limits)
- `--speed 300` — head movement speed
- `--no-preview` — headless (no OpenCV window)

Keys in preview window:

- `q` — quit
- `c` — center head

Move your hand left/right/up/down relative to the camera center; the robot head should follow.
