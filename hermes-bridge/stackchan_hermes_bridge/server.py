from __future__ import annotations

import json
import logging
import time
from typing import Any

from aiohttp import web

from .api_routes import register_routes as register_stackchan_routes
from .tracking import TrackRateLimiter
from .asr import AsrEngine
from .config import Settings, get_settings
from .device_mcp import DeviceMcpRelay
from .device_registry import DeviceRegistry
from .hermes_client import HermesClient
from .robot import RobotController
from .tts import TtsEngine
from .xiaozhi_ws import XiaozhiWebSocketHandler

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> web.Application:
  settings = settings or get_settings()
  registry = DeviceRegistry()
  mcp_relay = DeviceMcpRelay(registry)
  robot = RobotController(mcp_relay)
  hermes = HermesClient(settings)
  asr = AsrEngine(settings)
  tts = TtsEngine(settings)
  ws_handler = XiaozhiWebSocketHandler(settings, hermes, asr, tts, registry, mcp_relay, robot)

  app = web.Application()
  app["settings"] = settings
  app["device_registry"] = registry
  app["device_mcp"] = mcp_relay
  app["robot"] = robot
  app["track_limiter"] = TrackRateLimiter(max_hz=settings.track_max_hz)

  async def health(_request: web.Request) -> web.Response:
    sessions = registry.list_session_ids()
    return web.json_response(
      {
        "status": "ok",
        "service": "stackchan-hermes-bridge",
        "devices_connected": len(sessions),
        "sessions": sessions,
      }
    )

  async def ota_check(request: web.Request) -> web.Response:
    body: dict[str, Any] = {}
    if request.can_read_body:
      try:
        body = await request.json()
      except json.JSONDecodeError:
        body = {}
    logger.info(
      "OTA check device-id=%s client-id=%s",
      request.headers.get("Device-Id"),
      request.headers.get("Client-Id"),
    )
    _ = body
    now_ms = int(time.time() * 1000)
    response = {
      "websocket": {
        "url": settings.websocket_url,
        "token": settings.bridge_token,
        "version": 1,
      },
      "server_time": {
        "timestamp": now_ms,
        "timezone_offset": 0,
      },
      "firmware": {
        "version": "0.0.0",
        "url": "",
      },
    }
    return web.json_response(response)

  app.router.add_get("/health", health)
  app.router.add_get("/xiaozhi/ota/", ota_check)
  app.router.add_post("/xiaozhi/ota/", ota_check)
  app.router.add_get("/xiaozhi/v1/", ws_handler.handle)
  app.router.add_get("/xiaozhi/v1", ws_handler.handle)
  register_stackchan_routes(app)
  return app


def run_server(settings: Settings | None = None) -> None:
  settings = settings or get_settings()
  logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
  )
  app = create_app(settings)
  logger.info("OTA URL: %s", settings.ota_url)
  logger.info("WebSocket URL: %s", settings.websocket_url)
  logger.info("Hermes profile: %s backend=%s", settings.hermes_profile, settings.hermes_backend)
  logger.info(
    "ASR backend=%s whisper_lang=%s model=%s | TTS backend=%s voice=%s",
    settings.asr_backend,
    settings.asr_whisper_language,
    settings.asr_whisper_model,
    settings.tts_backend,
    settings.tts_voice,
  )
  logger.info(
    "Cantonese prompt=%s voice_intents=%s api_conversation=%s",
    settings.hermes_use_cantonese_prompt,
    settings.enable_voice_intents,
    settings.hermes_api_conversation,
  )
  logger.info(
    "ASR backend=%s model=%s initial_prompt=%s | track_max_hz=%s",
    settings.asr_backend,
    settings.asr_whisper_model,
    bool(settings.asr_whisper_initial_prompt),
    settings.track_max_hz,
  )
  try:
    web.run_app(app, host=settings.bridge_host, port=settings.bridge_port)
  except OSError as exc:
    if exc.errno == 48:
      raise SystemExit(
        f"Port {settings.bridge_port} is already in use. "
        "Another stackchan-hermes-bridge is probably already running.\n"
        f"  Check: lsof -nP -iTCP:{settings.bridge_port} -sTCP:LISTEN\n"
        "  Stop it: kill <PID>   (or use that existing terminal)\n"
        "You only need one bridge instance."
      ) from exc
    raise
