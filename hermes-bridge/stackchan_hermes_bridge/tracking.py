"""Hand position → head angle mapping and rate limiting for /stackchan/track."""

from __future__ import annotations

import time
from dataclasses import dataclass


from .asr import DEFAULT_WHISPER_INITIAL_PROMPT as DEFAULT_CANTONESE_WHISPER_PROMPT


def clamp(value: float, lo: float, hi: float) -> float:
  return max(lo, min(hi, value))


def normalized_to_head_angles(
  x: float,
  y: float,
  *,
  max_yaw: int = 45,
  max_pitch: int = 45,
) -> tuple[int, int]:
  """Map normalized hand offset [-1,1] to yaw/pitch degrees (MCP safe range)."""
  x = clamp(x, -1.0, 1.0)
  y = clamp(y, -1.0, 1.0)
  # x: negative = left in image (robot looks left with negative yaw per hal_mcp)
  yaw = int(round(x * max_yaw))
  # y: negative = down, positive = up
  pitch = int(round((y + 1.0) / 2.0 * max_pitch))
  pitch = clamp(pitch, 0, max_pitch)
  return yaw, pitch


@dataclass
class TrackRateLimiter:
  """Coalesce high-frequency track requests to max_hz."""

  max_hz: float = 15.0
  _last_sent: float = 0.0

  def should_send(self) -> bool:
    now = time.monotonic()
    min_interval = 1.0 / self.max_hz if self.max_hz > 0 else 0.0
    if now - self._last_sent >= min_interval:
      self._last_sent = now
      return True
    return False

  def reset(self) -> None:
    self._last_sent = 0.0
