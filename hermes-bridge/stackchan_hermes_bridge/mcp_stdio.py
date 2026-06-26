"""Minimal MCP stdio server exposing StackChan tools to Hermes Agent.

Hermes config example (~/.hermes/config.yaml):

  mcp_servers:
    stackchan:
      command: python3
      args:
        - -m
        - stackchan_hermes_bridge.mcp_stdio
      env:
        STACKCHAN_BRIDGE_URL: http://127.0.0.1:8765
        STACKCHAN_BRIDGE_KEY: stackchan-hermes-dev
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

TOOLS: list[dict[str, Any]] = [
  {
    "name": "stackchan.set_expression",
    "description": (
      "Set the robot's face mood and body language. "
      "Expressions: neutral, happy, excited, sad, angry, thinking, sleepy."
    ),
    "inputSchema": {
      "type": "object",
      "properties": {
        "expression": {"type": "string"},
        "intensity": {"type": "number", "default": 1.0},
        "session_id": {"type": "string"},
      },
      "required": ["expression"],
    },
  },
  {
    "name": "stackchan.set_head_angles",
    "description": "Move robot head. Yaw -128..128 (left negative), pitch 0..90, speed 100-1000.",
    "inputSchema": {
      "type": "object",
      "properties": {
        "yaw": {"type": "integer"},
        "pitch": {"type": "integer"},
        "speed": {"type": "integer", "default": 150},
        "session_id": {"type": "string"},
      },
      "required": ["yaw", "pitch"],
    },
  },
  {
    "name": "stackchan.get_head_angles",
    "description": "Get current head yaw and pitch in degrees.",
    "inputSchema": {
      "type": "object",
      "properties": {"session_id": {"type": "string"}},
    },
  },
  {
    "name": "stackchan.set_led_color",
    "description": "Set onboard LED color (0-168 per channel).",
    "inputSchema": {
      "type": "object",
      "properties": {
        "red": {"type": "integer"},
        "green": {"type": "integer"},
        "blue": {"type": "integer"},
        "session_id": {"type": "string"},
      },
      "required": ["red", "green", "blue"],
    },
  },
  {
    "name": "stackchan.look_center",
    "description": "Look toward the user (center pose).",
    "inputSchema": {
      "type": "object",
      "properties": {"session_id": {"type": "string"}},
    },
  },
]


def _bridge_url() -> str:
  return os.environ.get("STACKCHAN_BRIDGE_URL", "http://127.0.0.1:8765").rstrip("/")


def _bridge_key() -> str:
  return os.environ.get("STACKCHAN_BRIDGE_KEY", os.environ.get("BRIDGE_TOKEN", ""))


def _http_post(path: str, body: dict[str, Any]) -> dict[str, Any]:
  url = f"{_bridge_url()}{path}"
  data = json.dumps(body).encode("utf-8")
  headers = {"Content-Type": "application/json"}
  key = _bridge_key()
  if key:
    headers["Authorization"] = f"Bearer {key}"
  req = urllib.request.Request(url, data=data, headers=headers, method="POST")
  try:
    with urllib.request.urlopen(req, timeout=30) as resp:
      return json.loads(resp.read().decode("utf-8"))
  except urllib.error.HTTPError as exc:
    detail = exc.read().decode("utf-8", errors="replace")
    raise RuntimeError(f"HTTP {exc.code}: {detail[:300]}") from exc


def _call_bridge_tool(name: str, arguments: dict[str, Any]) -> Any:
  args = dict(arguments)
  sid = (os.environ.get("STACKCHAN_SESSION_ID") or "").strip()
  if sid and not args.get("session_id"):
    args["session_id"] = sid
  payload: dict[str, Any] = {"tool": name, "arguments": args}
  if sid:
    payload["session_id"] = sid
  data = _http_post("/stackchan/tools/call", payload)
  if not data.get("ok"):
    raise RuntimeError(data.get("error", "bridge tool call failed"))
  return data.get("result")


def _send(msg: dict[str, Any]) -> None:
  body = json.dumps(msg, ensure_ascii=False).encode("utf-8")
  header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
  sys.stdout.buffer.write(header + body)
  sys.stdout.buffer.flush()


def _read_message() -> dict[str, Any] | None:
  headers: dict[str, str] = {}
  while True:
    line = sys.stdin.buffer.readline()
    if not line:
      return None
    if line in (b"\r\n", b"\n"):
      break
    if b":" in line:
      k, v = line.decode("ascii", errors="replace").split(":", 1)
      headers[k.strip().lower()] = v.strip()
  length = int(headers.get("content-length", "0"))
  if length <= 0:
    return None
  raw = sys.stdin.buffer.read(length)
  return json.loads(raw.decode("utf-8"))


def _handle(msg: dict[str, Any]) -> dict[str, Any] | None:
  msg_id = msg.get("id")
  method = msg.get("method", "")
  params = msg.get("params") or {}

  if method == "initialize":
    return {
      "jsonrpc": "2.0",
      "id": msg_id,
      "result": {
        "protocolVersion": "2024-11-05",
        "capabilities": {"tools": {}},
        "serverInfo": {"name": "stackchan-bridge", "version": "0.1.0"},
      },
    }

  if method == "notifications/initialized":
    return None

  if method == "tools/list":
    return {
      "jsonrpc": "2.0",
      "id": msg_id,
      "result": {"tools": TOOLS},
    }

  if method == "tools/call":
    name = params.get("name", "")
    arguments = params.get("arguments") or {}
    try:
      result = _call_bridge_tool(name, arguments)
      content = [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]
      return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "result": {"content": content, "isError": False},
      }
    except Exception as exc:  # noqa: BLE001
      return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "result": {
          "content": [{"type": "text", "text": str(exc)}],
          "isError": True,
        },
      }

  if msg_id is not None:
    return {
      "jsonrpc": "2.0",
      "id": msg_id,
      "error": {"code": -32601, "message": f"Method not found: {method}"},
    }
  return None


def main() -> None:
  while True:
    msg = _read_message()
    if msg is None:
      break
    reply = _handle(msg)
    if reply is not None:
      _send(reply)


if __name__ == "__main__":
  main()
