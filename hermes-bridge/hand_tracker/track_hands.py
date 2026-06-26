"""Webcam + MediaPipe hand tracking → StackChan head via hermes-bridge."""

from __future__ import annotations

import argparse
import os
import sys
import time

import cv2
import mediapipe as mp

from hand_tracker.client import StackChanTrackClient

# Palm center: wrist + MCP joints
_PALM_IDS = (0, 5, 9, 13, 17)


def _palm_center(landmarks, width: int, height: int) -> tuple[float, float]:
  xs = [landmarks[i].x * width for i in _PALM_IDS]
  ys = [landmarks[i].y * height for i in _PALM_IDS]
  return sum(xs) / len(xs), sum(ys) / len(ys)


def _normalize(cx: float, cy: float, width: int, height: int) -> tuple[float, float]:
  nx = (cx - width / 2) / (width / 2)
  ny = (cy - height / 2) / (height / 2)
  return max(-1.0, min(1.0, nx)), max(-1.0, min(1.0, ny))


def main() -> int:
  parser = argparse.ArgumentParser(description="Track hand with webcam and steer StackChan head")
  parser.add_argument("--camera", type=int, default=0, help="Webcam index (default 0)")
  parser.add_argument("--hz", type=float, default=15.0, help="Target send rate to bridge")
  parser.add_argument("--speed", type=int, default=300, help="Head movement speed 100-1000")
  parser.add_argument("--bridge-url", default=os.environ.get("STACKCHAN_BRIDGE_URL"))
  parser.add_argument("--no-preview", action="store_true", help="Disable OpenCV preview window")
  parser.add_argument(
    "--lost-hand",
    choices=("hold", "center"),
    default="hold",
    help="When hand lost: hold last pose or return to center",
  )
  args = parser.parse_args()

  client = StackChanTrackClient(base_url=args.bridge_url)
  try:
    status = client.status()
    if not status.get("connected"):
      print("Warning: no StackChan connected to bridge. Start bridge and connect robot first.")
    else:
      print(f"StackChan connected: {status.get('connected_sessions')}")
  except Exception as exc:  # noqa: BLE001
    print(f"Bridge status check failed: {exc}")

  cap = cv2.VideoCapture(args.camera)
  if not cap.isOpened():
    print(f"Cannot open camera {args.camera}", file=sys.stderr)
    return 1

  hands = mp.solutions.hands.Hands(
    static_image_mode=False,
    max_num_hands=1,
    min_detection_confidence=0.6,
    min_tracking_confidence=0.5,
  )

  smooth_x, smooth_y = 0.0, 0.0
  alpha = 0.35
  min_interval = 1.0 / args.hz if args.hz > 0 else 0.05
  last_send = 0.0
  had_hand = False

  print("Hand tracker running. Press 'q' to quit, 'c' to center head.")

  try:
    while True:
      ok, frame = cap.read()
      if not ok:
        break

      frame = cv2.flip(frame, 1)
      h, w = frame.shape[:2]
      rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
      result = hands.process(rgb)

      nx, ny = smooth_x, smooth_y
      hand_seen = False

      if result.multi_hand_landmarks:
        hand = result.multi_hand_landmarks[0]
        cx, cy = _palm_center(hand.landmark, w, h)
        nx, ny = _normalize(cx, cy, w, h)
        smooth_x = alpha * nx + (1 - alpha) * smooth_x
        smooth_y = alpha * ny + (1 - alpha) * smooth_y
        hand_seen = True
        had_hand = True

        if not args.no_preview:
          mp.solutions.drawing_utils.draw_landmarks(frame, hand, mp.solutions.hands.HAND_CONNECTIONS)
          cv2.circle(frame, (int(cx), int(cy)), 8, (0, 255, 0), -1)
      elif args.lost_hand == "center" and had_hand:
        smooth_x *= 0.9
        smooth_y *= 0.9
        if abs(smooth_x) < 0.05 and abs(smooth_y) < 0.05:
          client.track_stop()
          had_hand = False

      now = time.monotonic()
      if hand_seen and now - last_send >= min_interval:
        last_send = now
        try:
          client.track(smooth_x, smooth_y, speed=args.speed)
        except Exception as exc:  # noqa: BLE001
          print(f"track failed: {exc}")

      if not args.no_preview:
        label = f"x={smooth_x:.2f} y={smooth_y:.2f}"
        cv2.putText(frame, label, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.imshow("StackChan hand track", frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
          break
        if key == ord("c"):
          client.track_stop()
      else:
        time.sleep(0.001)

  finally:
    cap.release()
    hands.close()
    if not args.no_preview:
      cv2.destroyAllWindows()
    try:
      client.track_stop()
    except Exception:  # noqa: BLE001
      pass

  return 0


if __name__ == "__main__":
  raise SystemExit(main())
