import asyncio
import json

import pytest

from stackchan_hermes_bridge.device_mcp import DeviceMcpRelay
from stackchan_hermes_bridge.device_registry import DeviceRegistry


class FakeWs:
  def __init__(self) -> None:
    self.sent: list[str] = []

  async def send_str(self, data: str) -> None:
    self.sent.append(data)


@pytest.mark.asyncio
async def test_mcp_call_and_response() -> None:
  registry = DeviceRegistry()
  relay = DeviceMcpRelay(registry)
  ws = FakeWs()
  await registry.register("sess-1", ws)  # type: ignore[arg-type]

  async def respond() -> None:
    await asyncio.sleep(0.05)
    sent = json.loads(ws.sent[0])
    req_id = sent["payload"]["id"]
    relay.handle_incoming(
      "sess-1",
      {"jsonrpc": "2.0", "id": req_id, "result": True},
    )

  task = asyncio.create_task(
    relay.call_tool("self.robot.set_led_color", {"red": 10, "green": 0, "blue": 0}, "sess-1")
  )
  await respond()
  result = await task
  assert result is True
