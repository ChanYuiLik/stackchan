from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import aiohttp

from .config import Settings
from .prompts import wrap_voice_message

logger = logging.getLogger(__name__)


def _parse_hermes_stdout(raw: str) -> str:
  """Use full Hermes reply for TTS — last line alone is often a short fragment."""
  text = (raw or "").strip()
  if not text:
    return ""
  lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
  if not lines:
    return text
  if len(lines) == 1:
    return lines[0]
  # Prefer Cantonese-heavy lines; fall back to full text for TTS.
  cjk = [ln for ln in lines if re.search(r"[\u4e00-\u9fff]", ln)]
  if cjk:
    return "\n".join(cjk)
  return "\n".join(lines)


def _hermes_profile_home(profile: str) -> Path:
  return Path.home() / ".hermes" / "profiles" / profile


class HermesClient:
  def __init__(self, settings: Settings) -> None:
    self._settings = settings
    self._response_ids: dict[str, str] = {}

  async def ask(self, prompt: str, session_id: str | None = None) -> str:
    backend = self._settings.hermes_backend.lower()
    if backend == "mock":
      return self._settings.mock_hermes_response

    user_prompt = self._build_prompt(prompt, session_id)

    if backend == "api":
      text = await self._ask_api(user_prompt, session_id)
      if text:
        return text
      logger.warning("Hermes API unavailable, falling back to CLI")

    return await self._ask_cli(user_prompt, session_id)

  def _build_prompt(self, prompt: str, session_id: str | None) -> str:
    if self._settings.hermes_use_cantonese_prompt:
      return wrap_voice_message(prompt, session_id)
    if session_id and self._settings.hermes_voice_session_tag:
      return wrap_voice_message(prompt, session_id)
    return (prompt or "").strip()

  async def _ask_cli(self, prompt: str, session_id: str | None) -> str:
    hermes_bin = shutil.which("hermes")
    if not hermes_bin:
      raise RuntimeError("hermes CLI not found in PATH")

    env = os.environ.copy()
    profile = self._settings.hermes_profile
    profile_home = _hermes_profile_home(profile)
    if profile_home.is_dir():
      env["HERMES_HOME"] = str(profile_home)
    env["HERMES_PROFILE"] = profile
    if session_id:
      env["STACKCHAN_SESSION_ID"] = session_id

    cmd = [hermes_bin, "-p", profile, "-z"]
    extra_toolsets = (self._settings.hermes_extra_toolsets or "").strip()
    if extra_toolsets:
      cmd.extend(["-t", extra_toolsets])
    cmd.append(prompt)

    def run() -> str:
      proc = subprocess.run(
        cmd,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
      )
      if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        raise RuntimeError(f"hermes exited {proc.returncode}: {stderr[:500]}")
      answer = _parse_hermes_stdout(proc.stdout or "")
      if answer:
        logger.debug("Hermes reply preview: %s", answer[:120])
      return answer

    return await asyncio.to_thread(run)

  async def _ask_api(self, prompt: str, session_id: str | None) -> str | None:
    base = self._settings.api_server_url.rstrip("/")
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if self._settings.api_server_key:
      headers["Authorization"] = f"Bearer {self._settings.api_server_key}"

    conversation = self._settings.hermes_api_conversation
    if session_id:
      conversation = f"{conversation}-{session_id}"

    previous_id = self._response_ids.get(conversation)
    payload: dict[str, Any] = {
      "model": "hermes-agent",
      "input": prompt,
      "store": True,
      "conversation": conversation,
    }
    if previous_id:
      payload["previous_response_id"] = previous_id

    timeout = aiohttp.ClientTimeout(total=300)
    try:
      async with aiohttp.ClientSession(timeout=timeout) as http:
        url = f"{base}/v1/responses"
        try:
          async with http.post(url, json=payload, headers=headers) as resp:
            if resp.status == 404:
              return await self._ask_chat_completions(http, base, headers, prompt)
            if resp.status >= 400:
              body = await resp.text()
              logger.warning("Hermes /v1/responses -> %s: %s", resp.status, body[:200])
              return await self._ask_chat_completions(http, base, headers, prompt)
            data = await resp.json(content_type=None)
            text = _extract_response_text(data)
            resp_id = data.get("id") if isinstance(data, dict) else None
            if isinstance(resp_id, str):
              self._response_ids[conversation] = resp_id
            if text:
              return text
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
          logger.debug("Hermes /v1/responses failed: %s", exc)
        return await self._ask_chat_completions(http, base, headers, prompt)
    except Exception as exc:  # noqa: BLE001
      logger.warning("Hermes API probe failed: %s", exc)
    return None

  async def _ask_chat_completions(
    self,
    http: aiohttp.ClientSession,
    base: str,
    headers: dict[str, str],
    prompt: str,
  ) -> str | None:
    payload = {
      "model": "hermes-agent",
      "messages": [{"role": "user", "content": prompt}],
      "stream": False,
    }
    url = f"{base}/v1/chat/completions"
    try:
      async with http.post(url, json=payload, headers=headers) as resp:
        if resp.status >= 400:
          return None
        data = await resp.json(content_type=None)
        return _extract_response_text(data)
    except (aiohttp.ClientError, asyncio.TimeoutError):
      return None


def _extract_response_text(data: Any) -> str | None:
  if isinstance(data, str):
    return data.strip() or None
  if not isinstance(data, dict):
    return None

  for key in ("response", "message", "content", "text", "output"):
    value = data.get(key)
    if isinstance(value, str) and value.strip():
      return value.strip()

  output = data.get("output")
  if isinstance(output, list):
    parts: list[str] = []
    for item in output:
      if not isinstance(item, dict):
        continue
      if item.get("type") == "message":
        content = item.get("content")
        if isinstance(content, list):
          for block in content:
            if isinstance(block, dict):
              t = block.get("text")
              if isinstance(t, str) and t.strip():
                parts.append(t.strip())
    if parts:
      return "\n".join(parts)

  choices = data.get("choices")
  if isinstance(choices, list) and choices:
    first = choices[0]
    if isinstance(first, dict):
      msg = first.get("message")
      if isinstance(msg, dict):
        content = msg.get("content")
        if isinstance(content, str) and content.strip():
          return content.strip()
  return None
