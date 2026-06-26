"""Registry of connected StackChan devices (WebSocket sessions)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
  from aiohttp import web


@dataclass
class ConnectedDevice:
  session_id: str
  ws: web.WebSocketResponse
  device_id: str = ""


class DeviceRegistry:
  def __init__(self) -> None:
    self._devices: dict[str, ConnectedDevice] = {}
    self._lock = asyncio.Lock()

  async def register(self, session_id: str, ws: web.WebSocketResponse, device_id: str = "") -> None:
    async with self._lock:
      self._devices[session_id] = ConnectedDevice(session_id=session_id, ws=ws, device_id=device_id)

  async def unregister(self, session_id: str) -> None:
    async with self._lock:
      self._devices.pop(session_id, None)

  def get(self, session_id: str) -> ConnectedDevice | None:
    return self._devices.get(session_id)

  def first_connected(self) -> ConnectedDevice | None:
    if not self._devices:
      return None
    return next(iter(self._devices.values()))

  def list_session_ids(self) -> list[str]:
    return list(self._devices.keys())
