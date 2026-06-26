"""JSON-RPC MCP relay between bridge and connected StackChan firmware."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from .device_registry import ConnectedDevice, DeviceRegistry

logger = logging.getLogger(__name__)


class DeviceMcpRelay:
  def __init__(self, registry: DeviceRegistry) -> None:
    self._registry = registry
    self._pending: dict[tuple[str, int], asyncio.Future[Any]] = {}
    self._next_id = 1
    self._lock = asyncio.Lock()

  async def call_tool(
    self,
    tool_name: str,
    arguments: dict[str, Any],
    session_id: str | None = None,
    timeout_s: float = 12.0,
  ) -> Any:
    device = self._resolve_device(session_id)
    req_id = await self._alloc_id()
    payload = {
      "jsonrpc": "2.0",
      "id": req_id,
      "method": "tools/call",
      "params": {"name": tool_name, "arguments": arguments},
    }
    loop = asyncio.get_running_loop()
    future: asyncio.Future[Any] = loop.create_future()
    key = (device.session_id, req_id)
    self._pending[key] = future
    message = {
      "session_id": device.session_id,
      "type": "mcp",
      "payload": payload,
    }
    logger.info(
      "MCP call session=%s tool=%s args=%s",
      device.session_id,
      tool_name,
      {k: arguments[k] for k in list(arguments)[:6]},
    )
    await device.ws.send_str(json.dumps(message))
    try:
      return await asyncio.wait_for(future, timeout=timeout_s)
    except asyncio.TimeoutError:
      self._pending.pop(key, None)
      raise TimeoutError(f"MCP tool {tool_name} timed out after {timeout_s}s") from None

  async def send_display_emotion(self, session_id: str | None, emotion: str) -> None:
    device = self._resolve_device(session_id)
    await device.ws.send_str(
      json.dumps(
        {
          "session_id": device.session_id,
          "type": "llm",
          "emotion": emotion,
          "text": "",
        }
      )
    )

  def handle_incoming(self, session_id: str, payload: dict[str, Any]) -> bool:
    """Handle MCP JSON-RPC response from device. Returns True if handled."""
    if not isinstance(payload, dict):
      return False
    req_id = payload.get("id")
    if req_id is None:
      method = payload.get("method")
      logger.debug("MCP notification from device session=%s method=%s", session_id, method)
      return method is not None
    key = (session_id, int(req_id))
    future = self._pending.pop(key, None)
    if future is None:
      logger.debug("MCP orphan response session=%s id=%s", session_id, req_id)
      return False
    if "error" in payload:
      err = payload["error"]
      msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
      future.set_exception(RuntimeError(msg))
    else:
      future.set_result(payload.get("result"))
    return True

  def _resolve_device(self, session_id: str | None) -> ConnectedDevice:
    if session_id:
      device = self._registry.get(session_id)
      if device:
        return device
    device = self._registry.first_connected()
    if not device:
      raise RuntimeError("No StackChan device connected to the bridge")
    return device

  async def _alloc_id(self) -> int:
    async with self._lock:
      req_id = self._next_id
      self._next_id += 1
      return req_id
