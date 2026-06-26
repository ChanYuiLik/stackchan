from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen

from .config import Settings, get_settings


def _check_port(url: str, timeout: float = 2.0) -> tuple[bool, str]:
  try:
    req = Request(url, method="GET")
    with urlopen(req, timeout=timeout) as resp:
      body = resp.read(500).decode("utf-8", errors="replace")
      return True, f"HTTP {resp.status}: {body[:120]}"
  except URLError as exc:
    return False, str(exc.reason if hasattr(exc, "reason") else exc)


def _check_hermes_cli(profile: str) -> tuple[bool, str]:
  if not shutil.which("hermes"):
    return False, "hermes CLI not in PATH"
  env = {"HERMES_PROFILE": profile}
  try:
    import os

    proc = subprocess.run(
      ["hermes", "-z", "Reply with exactly: pong"],
      env={**os.environ.copy(), **env},
      capture_output=True,
      text=True,
      timeout=120,
      check=False,
    )
    if proc.returncode != 0:
      return False, f"exit {proc.returncode}"
    out = (proc.stdout or "").strip()
    return "pong" in out.lower(), out[:80]
  except subprocess.TimeoutExpired:
    return False, "timeout"


async def _check_bridge_ws(settings: Settings) -> tuple[bool, str]:
  try:
    import aiohttp
  except ImportError:
    return False, "aiohttp not installed"

  url = settings.websocket_url
  headers = {"Authorization": f"Bearer {settings.bridge_token}"}
  try:
    async with aiohttp.ClientSession() as session:
      async with session.ws_connect(url, headers=headers, timeout=5) as ws:
        hello = {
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
        await ws.send_str(json.dumps(hello))
        msg = await asyncio.wait_for(ws.receive(), timeout=5)
        if msg.type != aiohttp.WSMsgType.TEXT:
          return False, f"unexpected ws type {msg.type}"
        data = json.loads(msg.data)
        if data.get("type") != "hello":
          return False, f"unexpected payload {data}"
        return True, f"session_id={data.get('session_id')}"
  except Exception as exc:  # noqa: BLE001
    return False, str(exc)


def main() -> int:
  parser = argparse.ArgumentParser(description="Verify Hermes + bridge connectivity")
  parser.add_argument("--profile", default=None)
  parser.add_argument("--bridge", action="store_true", help="Also test WebSocket handshake")
  args = parser.parse_args()

  settings = get_settings()
  profile = args.profile or settings.hermes_profile

  print("Stack-chan Hermes overlay verification")
  print(f"  profile: {profile}")
  print(f"  public host: {settings.public_host}")
  print(f"  OTA URL: {settings.ota_url}")
  print(f"  WebSocket URL: {settings.websocket_url}")
  print()

  ok_cli, cli_msg = _check_hermes_cli(profile)
  print(f"[{'OK' if ok_cli else 'FAIL'}] Hermes CLI (-z): {cli_msg}")

  ok_wh, wh_msg = _check_port(f"{settings.webhook_url.rstrip('/')}/health")
  print(f"[{'OK' if ok_wh else 'WARN'}] Webhook /health: {wh_msg}")

  ok_api, api_msg = _check_port(f"{settings.api_server_url.rstrip('/')}/")
  print(f"[{'OK' if ok_api else 'WARN'}] API server: {api_msg}")

  ok_ota, ota_msg = _check_port(settings.ota_url)
  print(f"[{'OK' if ok_ota else 'WARN'}] Bridge OTA: {ota_msg}")

  if args.bridge:
    ok_ws, ws_msg = asyncio.run(_check_bridge_ws(settings))
    print(f"[{'OK' if ok_ws else 'FAIL'}] Bridge WebSocket hello: {ws_msg}")

  print()
  if not ok_cli:
    print("Hermes CLI is required for the default bridge backend.")
    return 1
  print("CLI path is ready. Start bridge: stackchan-hermes-bridge")
  return 0


if __name__ == "__main__":
  sys.exit(main())
