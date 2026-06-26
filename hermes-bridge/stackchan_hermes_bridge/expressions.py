"""Semantic expression presets mapped to device actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ExpressionPreset:
  name: str
  display_emotion: str
  led: tuple[int, int, int]
  head_yaw: int
  head_pitch: int
  head_speed: int
  avatar_json: dict[str, Any] | None = None


# display_emotion strings match StackChanAvatarDisplay::SetEmotion in firmware.
EXPRESSION_PRESETS: dict[str, ExpressionPreset] = {
  "neutral": ExpressionPreset("neutral", "neutral", (0, 0, 0), 0, 0, 150),
  "happy": ExpressionPreset("happy", "happy", (0, 140, 80), 0, 10, 180),
  "excited": ExpressionPreset(
    "excited",
    "laughing",
    (168, 80, 0),
    0,
    18,
    220,
    {
      "leftEye": {"weight": 90, "rotation": -8},
      "rightEye": {"weight": 90, "rotation": 8},
      "mouth": {"weight": 100},
    },
  ),
  "thinking": ExpressionPreset(
    "thinking",
    "doubtful",
    (40, 60, 120),
    -12,
    8,
    120,
    {
      "leftEye": {"weight": 40, "rotation": 10},
      "rightEye": {"weight": 70, "rotation": -5},
      "mouth": {"weight": 20},
    },
  ),
  "sad": ExpressionPreset(
    "sad",
    "sad",
    (0, 0, 100),
    0,
    -8,
    100,
    {
      "leftEye": {"weight": 30},
      "rightEye": {"weight": 30},
      "mouth": {"weight": 10, "rotation": -5},
    },
  ),
  "angry": ExpressionPreset(
    "angry",
    "angry",
    (168, 0, 0),
    0,
    5,
    200,
    {
      "leftEye": {"weight": 80, "rotation": 15},
      "rightEye": {"weight": 80, "rotation": -15},
      "mouth": {"weight": 60},
    },
  ),
  "sleepy": ExpressionPreset("sleepy", "sleepy", (20, 20, 60), 0, -15, 80),
}


CANTONESE_EXPRESSION_ALIASES: dict[str, str] = {
  "興奮": "excited",
  "兴奋": "excited",
  "開心": "happy",
  "开心": "happy",
  "快樂": "happy",
  "快乐": "happy",
  "傷心": "sad",
  "伤心": "sad",
  "唔開心": "sad",
  "生气": "angry",
  "生氣": "angry",
  "發火": "angry",
  "发火": "angry",
  "思考": "thinking",
  "諗緊": "thinking",
  "谂紧": "thinking",
  "瞓": "sleepy",
  "困": "sleepy",
  "正常": "neutral",
  "普通": "neutral",
}


def normalize_expression_name(name: str) -> str | None:
  key = (name or "").strip().lower()
  if not key:
    return None
  if key in EXPRESSION_PRESETS:
    return key
  for alias, canonical in CANTONESE_EXPRESSION_ALIASES.items():
    if alias in key or alias.lower() in key:
      return canonical
  return None


def detect_expression_from_text(text: str) -> str | None:
  """Heuristic: detect expression intent from Cantonese/English voice text."""
  t = (text or "").lower()
  patterns: list[tuple[str, str]] = [
    ("excited", "excited"),
    ("exciting", "excited"),
    ("興奮", "excited"),
    ("兴奋", "excited"),
    ("happy", "happy"),
    ("開心", "happy"),
    ("开心", "happy"),
    ("sad", "sad"),
    ("傷心", "sad"),
    ("伤心", "sad"),
    ("angry", "angry"),
    ("生氣", "angry"),
    ("生气", "angry"),
    ("thinking", "thinking"),
    ("思考", "thinking"),
    ("sleepy", "sleepy"),
    ("瞓", "sleepy"),
  ]
  for needle, expr in patterns:
    if needle in t:
      return expr
  if "整個" in t and ("興奮" in t or "兴奋" in t or "開心" in t or "开心" in t):
    return "excited"
  if "樣" in t or "样" in t or "表情" in t or "face" in t:
    for alias, canonical in CANTONESE_EXPRESSION_ALIASES.items():
      if alias in t:
        return canonical
  return None
