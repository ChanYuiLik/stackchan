"""High-level robot control: expressions, head, LEDs via device MCP."""

from __future__ import annotations

import json
import logging
from typing import Any

from .device_mcp import DeviceMcpRelay
from .expressions import EXPRESSION_PRESETS, normalize_expression_name

logger = logging.getLogger(__name__)


class RobotController:
  def __init__(self, mcp: DeviceMcpRelay) -> None:
    self._mcp = mcp

  async def set_expression(
    self,
    expression: str,
    intensity: float = 1.0,
    session_id: str | None = None,
  ) -> dict[str, Any]:
    name = normalize_expression_name(expression)
    if not name:
      raise ValueError(f"Unknown expression: {expression}")
    preset = EXPRESSION_PRESETS[name]
    _ = max(0.0, min(1.0, intensity))

    await self._mcp.send_display_emotion(session_id, preset.display_emotion)

    led = preset.led
    await self._mcp.call_tool(
      "self.robot.set_led_color",
      {"red": led[0], "green": led[1], "blue": led[2]},
      session_id=session_id,
    )

    await self._mcp.call_tool(
      "self.robot.set_head_angles",
      {
        "yaw": preset.head_yaw,
        "pitch": preset.head_pitch,
        "speed": preset.head_speed,
      },
      session_id=session_id,
    )

    return {
      "expression": name,
      "display_emotion": preset.display_emotion,
      "led": {"red": led[0], "green": led[1], "blue": led[2]},
      "head": {"yaw": preset.head_yaw, "pitch": preset.head_pitch},
    }

  async def set_head_angles(
    self,
    yaw: int,
    pitch: int,
    speed: int = 150,
    session_id: str | None = None,
  ) -> Any:
    return await self._mcp.call_tool(
      "self.robot.set_head_angles",
      {"yaw": yaw, "pitch": pitch, "speed": speed},
      session_id=session_id,
    )

  async def get_head_angles(self, session_id: str | None = None) -> Any:
    raw = await self._mcp.call_tool("self.robot.get_head_angles", {}, session_id=session_id)
    if isinstance(raw, str):
      try:
        return json.loads(raw)
      except json.JSONDecodeError:
        return {"raw": raw}
    return raw

  async def set_led_color(
    self,
    red: int,
    green: int,
    blue: int,
    session_id: str | None = None,
  ) -> Any:
    return await self._mcp.call_tool(
      "self.robot.set_led_color",
      {"red": red, "green": green, "blue": blue},
      session_id=session_id,
    )

  async def look_center(self, session_id: str | None = None) -> Any:
    return await self.set_head_angles(0, 15, speed=180, session_id=session_id)

  async def look_at_normalized(
    self,
    x: float,
    y: float,
    speed: int = 300,
    session_id: str | None = None,
  ) -> dict[str, Any]:
    from .tracking import normalized_to_head_angles

    yaw, pitch = normalized_to_head_angles(x, y)
    result = await self.set_head_angles(yaw, pitch, speed=speed, session_id=session_id)
    return {"yaw": yaw, "pitch": pitch, "speed": speed, "result": result}
