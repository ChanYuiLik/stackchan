import asyncio
import json

import pytest
from aiohttp import ClientSession, WSMsgType
from aiohttp.test_utils import TestClient, TestServer

from stackchan_hermes_bridge.config import Settings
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
    mock_hermes_response="好呀！我而家好興奮呀！",
    enable_voice_intents=False,
    hermes_thinking_ack="",
  )


@pytest.mark.asyncio
async def test_ota_and_websocket_handshake(settings: Settings) -> None:
  app = create_app(settings)
  server = TestServer(app)
  client = TestClient(server)
  await client.start_server()

  try:
    async with client.get("/xiaozhi/ota/") as resp:
      assert resp.status == 200
      data = await resp.json()
      assert "websocket" in data
      assert data["websocket"]["url"].startswith("ws://127.0.0.1")

    ws_url = "/xiaozhi/v1/"
    headers = {"Authorization": "Bearer test-token"}
    async with client.ws_connect(ws_url, headers=headers) as ws:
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
      msg = await ws.receive()
      assert msg.type == WSMsgType.TEXT
      hello = json.loads(msg.data)
      assert hello["type"] == "hello"
      session_id = hello["session_id"]

      await ws.send_str(
        json.dumps(
          {
            "session_id": session_id,
            "type": "listen",
            "state": "detect",
            "text": "Hi Hermes",
          }
        )
      )

      stt = json.loads((await ws.receive()).data)
      assert stt["type"] == "stt"

      llm = json.loads((await ws.receive()).data)
      assert llm["type"] == "llm"

      tts_start = json.loads((await ws.receive()).data)
      assert tts_start["type"] == "tts"
      assert tts_start["state"] == "start"

      sentence = json.loads((await ws.receive()).data)
      assert sentence["type"] == "tts"
      assert sentence["state"] == "sentence_start"
      assert "興奮" in sentence["text"] or "好" in sentence["text"]

      # binary opus frames then tts stop
      while True:
        msg = await asyncio.wait_for(ws.receive(), timeout=5)
        if msg.type == WSMsgType.BINARY:
          continue
        payload = json.loads(msg.data)
        if payload.get("type") == "tts" and payload.get("state") == "stop":
          break
      assert payload["state"] == "stop"
  finally:
    await client.close()
