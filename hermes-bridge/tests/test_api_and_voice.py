import json

import pytest
from aiohttp import WSMsgType
from aiohttp.test_utils import TestClient, TestServer
from unittest.mock import AsyncMock, MagicMock

from stackchan_hermes_bridge.config import Settings
from stackchan_hermes_bridge.device_mcp import DeviceMcpRelay
from stackchan_hermes_bridge.device_registry import DeviceRegistry
from stackchan_hermes_bridge.robot import RobotController
from stackchan_hermes_bridge.server import create_app


@pytest.fixture
def settings() -> Settings:
  return Settings(
    _env_file=None,
    bridge_host="127.0.0.1",
    bridge_port=8765,
    bridge_public_host="127.0.0.1",
    bridge_token="test-token",
    hermes_backend="mock",
    asr_backend="mock",
    tts_backend="mock",
    mock_hermes_response="我係 Peter Parker。",
    enable_voice_intents=False,
    hermes_use_cantonese_prompt=False,
    hermes_thinking_ack="",
  )


@pytest.mark.asyncio
async def test_stackchan_tools_call_expression(settings: Settings) -> None:
  registry = DeviceRegistry()
  mcp = DeviceMcpRelay(registry)
  robot = RobotController(mcp)
  robot.set_expression = AsyncMock(return_value={"expression": "excited"})  # type: ignore[method-assign]

  app = create_app(settings)
  app["robot"] = robot

  server = TestServer(app)
  client = TestClient(server)
  await client.start_server()
  try:
    async with client.post(
      "/stackchan/tools/call",
      json={"tool": "stackchan.set_expression", "arguments": {"expression": "excited"}},
      headers={"Authorization": "Bearer test-token"},
    ) as resp:
      assert resp.status == 200
      data = await resp.json()
      assert data["ok"] is True
      assert data["result"]["expression"] == "excited"
  finally:
    await client.close()


def test_thinking_ack_echo_detection() -> None:
  from stackchan_hermes_bridge.xiaozhi_ws import XiaozhiWebSocketHandler

  handler = XiaozhiWebSocketHandler(
    Settings(_env_file=None, hermes_thinking_ack="等我諗下先。"),
    MagicMock(),
    MagicMock(),
    MagicMock(),
    MagicMock(),
    MagicMock(),
    MagicMock(),
  )
  assert handler._is_thinking_ack_echo("等我諗下先。")
  assert handler._is_thinking_ack_echo("你叫咩名") is False


@pytest.mark.asyncio
async def test_voice_uses_hermes_reply_not_bridge_canned_line(settings: Settings) -> None:
  app = create_app(settings)
  server = TestServer(app)
  client = TestClient(server)
  await client.start_server()

  mcp: DeviceMcpRelay = app["device_mcp"]
  mcp.call_tool = AsyncMock(return_value=True)  # type: ignore[method-assign]
  mcp.send_display_emotion = AsyncMock()  # type: ignore[method-assign]

  try:
    headers = {"Authorization": "Bearer test-token"}
    async with client.ws_connect("/xiaozhi/v1/", headers=headers) as ws:
      await ws.send_str(
        json.dumps(
          {
            "type": "hello",
            "version": 1,
            "features": {"mcp": True},
            "transport": "websocket",
            "audio_params": {
              "format": "opus",
              "sample_rate": 16000,
              "channels": 1,
              "frame_duration": 60,
            },
          }
        )
      )
      hello = json.loads((await ws.receive()).data)
      session_id = hello["session_id"]

      await ws.send_str(
        json.dumps(
          {
            "session_id": session_id,
            "type": "listen",
            "state": "detect",
            "text": "你叫咩名",
          }
        )
      )

      stt = json.loads((await ws.receive()).data)
      assert stt["type"] == "stt"
      assert "你叫咩名" in stt["text"]

      mcp.call_tool.assert_not_awaited()

      llm = json.loads((await ws.receive()).data)
      assert llm["type"] == "llm"

      spoken = ""
      while True:
        msg = await ws.receive()
        if msg.type == WSMsgType.BINARY:
          continue
        payload = json.loads(msg.data)
        if payload.get("type") == "tts" and payload.get("state") == "sentence_start":
          spoken = payload.get("text", "")
        if payload.get("type") == "tts" and payload.get("state") == "stop":
          break
      assert "Peter Parker" in spoken
  finally:
    await client.close()
