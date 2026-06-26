"""HTTP API for StackChan robot tools (used by MCP stdio server and hand tracker)."""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import web

from .robot import RobotController
from .tracking import TrackRateLimiter

logger = logging.getLogger(__name__)


def _auth_ok(request: web.Request) -> bool:
  settings = request.app["settings"]
  key = getattr(settings, "internal_api_key", "") or settings.bridge_token or ""
  if not key:
    return True
  auth = request.headers.get("Authorization", "")
  if auth == f"Bearer {key}":
    return True
  return request.headers.get("X-Bridge-Key") == key


async def stackchan_tools_call(request: web.Request) -> web.Response:
  if not _auth_ok(request):
    raise web.HTTPUnauthorized(text="invalid bridge API key")

  try:
    body = await request.json()
  except Exception as exc:  # noqa: BLE001
    raise web.HTTPBadRequest(text=f"invalid JSON: {exc}") from exc

  tool = body.get("tool")
  arguments = body.get("arguments") or {}
  session_id = body.get("session_id")

  robot: RobotController = request.app["robot"]
  try:
    result = await _dispatch_tool(robot, tool, arguments, session_id)
    return web.json_response({"ok": True, "result": result})
  except ValueError as exc:
    raise web.HTTPBadRequest(text=str(exc)) from exc
  except RuntimeError as exc:
    return web.json_response({"ok": False, "error": str(exc)}, status=503)
  except TimeoutError as exc:
    return web.json_response({"ok": False, "error": str(exc)}, status=504)


async def stackchan_track(request: web.Request) -> web.Response:
  if not _auth_ok(request):
    raise web.HTTPUnauthorized(text="invalid bridge API key")

  limiter: TrackRateLimiter = request.app["track_limiter"]
  if not limiter.should_send():
    return web.json_response(
      {"ok": False, "error": "rate limited", "retry_after_ms": int(1000 / limiter.max_hz)},
      status=429,
    )

  try:
    body = await request.json()
  except Exception as exc:  # noqa: BLE001
    raise web.HTTPBadRequest(text=f"invalid JSON: {exc}") from exc

  x = float(body.get("x", 0))
  y = float(body.get("y", 0))
  settings = request.app["settings"]
  speed = int(body.get("speed", settings.track_default_speed))
  session_id = body.get("session_id")

  robot: RobotController = request.app["robot"]
  try:
    result = await robot.look_at_normalized(x, y, speed=speed, session_id=session_id)
    return web.json_response({"ok": True, "result": result})
  except RuntimeError as exc:
    return web.json_response({"ok": False, "error": str(exc)}, status=503)
  except TimeoutError as exc:
    return web.json_response({"ok": False, "error": str(exc)}, status=504)


async def stackchan_track_stop(request: web.Request) -> web.Response:
  if not _auth_ok(request):
    raise web.HTTPUnauthorized(text="invalid bridge API key")

  body: dict[str, Any] = {}
  if request.can_read_body:
    try:
      body = await request.json()
    except Exception:  # noqa: BLE001
      body = {}

  session_id = body.get("session_id")
  robot: RobotController = request.app["robot"]
  try:
    result = await robot.look_center(session_id=session_id)
    return web.json_response({"ok": True, "result": result})
  except RuntimeError as exc:
    return web.json_response({"ok": False, "error": str(exc)}, status=503)


async def stackchan_status(request: web.Request) -> web.Response:
  registry = request.app["device_registry"]
  return web.json_response(
    {
      "connected_sessions": registry.list_session_ids(),
      "connected": bool(registry.list_session_ids()),
    }
  )


async def _dispatch_tool(
  robot: RobotController,
  tool: str,
  arguments: dict[str, Any],
  session_id: str | None,
) -> Any:
  if tool == "stackchan.set_expression":
    return await robot.set_expression(
      arguments.get("expression", ""),
      float(arguments.get("intensity", 1.0)),
      session_id=session_id,
    )
  if tool == "stackchan.set_head_angles":
    return await robot.set_head_angles(
      int(arguments["yaw"]),
      int(arguments["pitch"]),
      int(arguments.get("speed", 150)),
      session_id=session_id,
    )
  if tool == "stackchan.get_head_angles":
    return await robot.get_head_angles(session_id=session_id)
  if tool == "stackchan.set_led_color":
    return await robot.set_led_color(
      int(arguments["red"]),
      int(arguments["green"]),
      int(arguments["blue"]),
      session_id=session_id,
    )
  if tool == "stackchan.look_center":
    return await robot.look_center(session_id=session_id)
  if tool == "stackchan.look_at_normalized":
    return await robot.look_at_normalized(
      float(arguments["x"]),
      float(arguments["y"]),
      int(arguments.get("speed", 300)),
      session_id=session_id,
    )
  raise ValueError(f"Unknown tool: {tool}")


def register_routes(app: web.Application) -> None:
  app.router.add_post("/stackchan/tools/call", stackchan_tools_call)
  app.router.add_post("/stackchan/track", stackchan_track)
  app.router.add_post("/stackchan/track/stop", stackchan_track_stop)
  app.router.add_get("/stackchan/status", stackchan_status)
