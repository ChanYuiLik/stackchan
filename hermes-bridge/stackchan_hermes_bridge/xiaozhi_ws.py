from __future__ import annotations

import asyncio
import json
import logging
import struct
import time
from dataclasses import dataclass, field
from typing import Any

from aiohttp import WSMsgType, web

from .asr import AsrEngine
from .config import Settings
from .device_mcp import DeviceMcpRelay
from .device_registry import DeviceRegistry
from .expressions import EXPRESSION_PRESETS, detect_expression_from_text  # noqa: F401 — presets for display
from .hermes_client import HermesClient
from .robot import RobotController
from .tts import TtsEngine

logger = logging.getLogger(__name__)

_SPEECH_RMS_THRESHOLD = 250


@dataclass
class DeviceSession:
  ws: web.WebSocketResponse
  session_id: str = ""
  device_id: str = ""
  listen_mode: str = "auto"
  is_listening: bool = False
  had_speech: bool = False
  last_speech_at: float = 0.0
  responding: bool = False
  last_expression: str = "neutral"
  opus_packets: list[bytes] = field(default_factory=list)
  decoder: Any | None = None
  pcm_buffer: bytearray = field(default_factory=bytearray)
  lock: asyncio.Lock = field(default_factory=asyncio.Lock)
  endpoint_task: asyncio.Task[None] | None = None
  watchdog_task: asyncio.Task[None] | None = None
  thinking_task: asyncio.Task[None] | None = None
  active_turn: int = 0
  respond_cooldown_until: float = 0.0


class XiaozhiWebSocketHandler:
  def __init__(
    self,
    settings: Settings,
    hermes: HermesClient,
    asr: AsrEngine,
    tts: TtsEngine,
    registry: DeviceRegistry,
    mcp_relay: DeviceMcpRelay,
    robot: RobotController,
  ) -> None:
    self._settings = settings
    self._hermes = hermes
    self._asr = asr
    self._tts = tts
    self._registry = registry
    self._mcp = mcp_relay
    self._robot = robot

  def _auth_ok(self, request: web.Request) -> bool:
    auth = request.headers.get("Authorization", "")
    token = self._settings.bridge_token
    if not token:
      return True
    expected = f"Bearer {token}"
    return auth == expected or auth == token

  async def handle(self, request: web.Request) -> web.WebSocketResponse:
    if not self._auth_ok(request):
      raise web.HTTPUnauthorized(text="invalid Authorization header")

    ws = web.WebSocketResponse(protocols=("xiaozhi",), heartbeat=30)
    await ws.prepare(request)
    device = DeviceSession(
      ws=ws,
      device_id=request.headers.get("Device-Id", ""),
    )
    logger.info(
      "Device connected device-id=%s client-id=%s",
      device.device_id or "?",
      request.headers.get("Client-Id", "?"),
    )

    try:
      async for msg in ws:
        if msg.type == WSMsgType.TEXT:
          await self._on_text(device, msg.data)
        elif msg.type == WSMsgType.BINARY:
          await self._on_binary(device, msg.data)
        elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.ERROR):
          break
    finally:
      await self._cancel_endpoint_task(device)
      await self._cancel_watchdog_task(device)
      if device.session_id:
        await self._registry.unregister(device.session_id)
      if device.is_listening and device.pcm_buffer and not device.responding:
        logger.info(
          "Device disconnected with buffered audio session=%s packets=%d",
          device.session_id,
          len(device.opus_packets),
        )
        device.is_listening = False
        try:
          await self._finalize_utterance(device)
        except Exception:  # noqa: BLE001
          logger.exception("Finalize on disconnect failed session=%s", device.session_id)
      logger.info("Device disconnected session_id=%s", device.session_id)
    return ws

  async def _on_text(self, device: DeviceSession, raw: str) -> None:
    try:
      payload = json.loads(raw)
    except json.JSONDecodeError:
      logger.warning("Invalid JSON from device: %s", raw[:200])
      return

    msg_type = payload.get("type")
    if msg_type == "hello":
      await self._handle_hello(device, payload)
    elif msg_type == "listen":
      await self._handle_listen(device, payload)
    elif msg_type == "abort":
      await self._cancel_endpoint_task(device)
      device.is_listening = False
      device.had_speech = False
      device.opus_packets.clear()
      device.pcm_buffer.clear()
    elif msg_type == "mcp":
      await self._handle_mcp(device, payload)
    else:
      logger.debug("Unhandled text type=%s", msg_type)

  async def _handle_hello(self, device: DeviceSession, payload: dict[str, Any]) -> None:
    device.session_id = payload.get("session_id") or f"sess-{int(time.time())}"
    await self._registry.register(device.session_id, device.ws, device.device_id)
    reply = {
      "type": "hello",
      "transport": "websocket",
      "session_id": device.session_id,
      "audio_params": {
        "format": "opus",
        "sample_rate": self._settings.opus_sample_rate,
        "channels": self._settings.opus_channels,
        "frame_duration": self._settings.opus_frame_duration_ms,
      },
    }
    await device.ws.send_str(json.dumps(reply))
    logger.info("Hello OK session=%s", device.session_id)

  async def _handle_listen(self, device: DeviceSession, payload: dict[str, Any]) -> None:
    state = payload.get("state")
    mode = payload.get("mode", device.listen_mode)
    device.listen_mode = mode
    logger.info(
      "Listen session=%s state=%s mode=%s text=%s",
      device.session_id,
      state,
      mode,
      (payload.get("text") or "")[:80],
    )

    if state == "start":
      await self._cancel_endpoint_task(device)
      await self._cancel_watchdog_task(device)
      device.is_listening = True
      device.responding = False
      device.had_speech = False
      device.opus_packets.clear()
      device.pcm_buffer.clear()
      device.watchdog_task = asyncio.create_task(self._listen_watchdog(device))
    elif state in ("stop", "detect"):
      device.is_listening = False
      await self._cancel_endpoint_task(device)
      await self._finalize_utterance(device, wake_text=payload.get("text"))

  async def _on_binary(self, device: DeviceSession, data: bytes) -> None:
    if time.monotonic() < device.respond_cooldown_until:
      return
    if not device.is_listening or device.responding:
      return
    packet_n = len(device.opus_packets) + 1
    device.opus_packets.append(data)
    if packet_n == 1 or packet_n % 25 == 0:
      logger.info(
        "Audio rx session=%s packet=%d bytes=%d",
        device.session_id,
        packet_n,
        len(data),
      )
    pcm = _decode_opus_packet(device, data, self._settings)
    if not pcm:
      if packet_n <= 3:
        logger.warning(
          "Opus decode failed session=%s packet=%d bytes=%d",
          device.session_id,
          packet_n,
          len(data),
        )
      return
    device.pcm_buffer.extend(pcm)
    if _pcm_has_speech(pcm):
      device.had_speech = True
      device.last_speech_at = time.monotonic()
    if device.listen_mode in ("auto", "realtime"):
      await self._schedule_auto_endpoint(device)

  async def _schedule_auto_endpoint(self, device: DeviceSession) -> None:
    await self._cancel_endpoint_task(device)
    device.endpoint_task = asyncio.create_task(self._auto_finalize_after_silence(device))

  async def _auto_finalize_after_silence(self, device: DeviceSession) -> None:
    silence_s = self._settings.auto_endpoint_silence_ms / 1000.0
    await asyncio.sleep(silence_s)
    if not device.is_listening or device.responding or not device.had_speech:
      return
    if time.monotonic() - device.last_speech_at < silence_s:
      return
    logger.info(
      "Auto endpoint session=%s packets=%d pcm_bytes=%d",
      device.session_id,
      len(device.opus_packets),
      len(device.pcm_buffer),
    )
    device.is_listening = False
    await self._finalize_utterance(device)

  async def _listen_watchdog(self, device: DeviceSession) -> None:
    await asyncio.sleep(3)
    if not device.is_listening or device.responding:
      return
    if device.opus_packets:
      logger.info(
        "Audio progress session=%s packets=%d pcm_bytes=%d had_speech=%s",
        device.session_id,
        len(device.opus_packets),
        len(device.pcm_buffer),
        device.had_speech,
      )
    else:
      logger.warning("No audio packets 3s after listen start session=%s", device.session_id)

    await asyncio.sleep(2)
    if not device.is_listening or device.responding or not device.opus_packets:
      return
    logger.info("Watchdog endpoint session=%s packets=%d", device.session_id, len(device.opus_packets))
    device.is_listening = False
    await self._finalize_utterance(device)

  async def _cancel_watchdog_task(self, device: DeviceSession) -> None:
    task = device.watchdog_task
    device.watchdog_task = None
    if task and not task.done():
      task.cancel()
      try:
        await task
      except asyncio.CancelledError:
        pass

  async def _cancel_endpoint_task(self, device: DeviceSession) -> None:
    task = device.endpoint_task
    device.endpoint_task = None
    if task and not task.done():
      task.cancel()
      try:
        await task
      except asyncio.CancelledError:
        pass

  def _is_thinking_ack_echo(self, user_text: str) -> bool:
    ack = (self._settings.hermes_thinking_ack or "").strip()
    if not ack:
      return False
    norm = lambda s: s.replace("。", "").replace("，", "").replace(" ", "").strip()
    t, a = norm(user_text), norm(ack)
    return bool(t and a and (a in t or t in a or t == a))

  async def _cancel_thinking_task(self, device: DeviceSession) -> None:
    task = device.thinking_task
    device.thinking_task = None
    if task and not task.done():
      task.cancel()
      try:
        await task
      except asyncio.CancelledError:
        pass

  async def _delayed_thinking_ack(self, device: DeviceSession, turn: int) -> None:
    """Play filler only if Hermes is still running after delay (once per turn)."""
    delay = max(0.0, self._settings.hermes_thinking_delay_s)
    try:
      await asyncio.sleep(delay)
    except asyncio.CancelledError:
      return
    if not device.responding or device.active_turn != turn:
      return
    await self._send_thinking_ack(device)

  async def _send_thinking_ack(self, device: DeviceSession) -> None:
    """Short filler while Hermes runs (optional; avoid echo loops)."""
    ack = (self._settings.hermes_thinking_ack or "").strip()
    if not ack:
      return
    try:
      await device.ws.send_str(
        json.dumps({"session_id": device.session_id, "type": "tts", "state": "start"})
      )
      await device.ws.send_str(
        json.dumps(
          {
            "session_id": device.session_id,
            "type": "tts",
            "state": "sentence_start",
            "text": ack,
          }
        )
      )
      frames = await self._tts.synthesize_opus_frames(ack)
      for frame in frames:
        await device.ws.send_bytes(frame)
        await asyncio.sleep(self._settings.opus_frame_duration_ms / 1000.0)
      await device.ws.send_str(
        json.dumps({"session_id": device.session_id, "type": "tts", "state": "stop"})
      )
    except Exception as exc:  # noqa: BLE001
      logger.debug("Thinking ack skipped: %s", exc)

  async def _maybe_apply_voice_intent(self, device: DeviceSession, user_text: str) -> str | None:
    if not self._settings.enable_voice_intents:
      return None
    from .asr import is_likely_whisper_prompt_hallucination

    prompt = (self._settings.asr_whisper_initial_prompt or "").strip() or None
    if is_likely_whisper_prompt_hallucination(user_text, prompt):
      return None
    expr = detect_expression_from_text(user_text)
    if not expr:
      return None
    try:
      result = await self._robot.set_expression(expr, session_id=device.session_id)
      device.last_expression = expr
      logger.info("Voice intent expression=%s result=%s", expr, result)
      return expr
    except Exception as exc:  # noqa: BLE001
      logger.warning("Voice intent failed expression=%s: %s", expr, exc)
      return None

  async def _finalize_utterance(self, device: DeviceSession, wake_text: str | None = None) -> None:
    if time.monotonic() < device.respond_cooldown_until:
      logger.debug(
        "Skip finalize during cooldown session=%s",
        device.session_id,
      )
      return

    async with device.lock:
      if device.responding:
        return
      device.responding = True
      device.is_listening = False
      device.active_turn += 1
      turn = device.active_turn
      await self._cancel_endpoint_task(device)
      await self._cancel_watchdog_task(device)
      await self._cancel_thinking_task(device)

    user_text = (wake_text or "").strip()
    if not user_text:
      pcm = bytes(device.pcm_buffer)
      if pcm:
        try:
          user_text = await self._asr.transcribe_pcm(pcm, self._settings.opus_sample_rate)
        except Exception as exc:  # noqa: BLE001
          logger.exception("ASR failed: %s", exc)
          user_text = ""
    if not user_text:
      user_text = "(no speech detected)"

    logger.info("STT session=%s text=%r", device.session_id, user_text[:120])

    if self._is_thinking_ack_echo(user_text):
      logger.info("STT ignored (robot TTS echo) session=%s", device.session_id)
      device.responding = False
      return

    await device.ws.send_str(
      json.dumps({"session_id": device.session_id, "type": "stt", "text": user_text})
    )

    if self._settings.enable_voice_intents:
      await self._maybe_apply_voice_intent(device, user_text)

    if (self._settings.hermes_thinking_ack or "").strip():
      device.thinking_task = asyncio.create_task(
        self._delayed_thinking_ack(device, turn)
      )

    try:
      answer = await self._hermes.ask(user_text, session_id=device.session_id)
    except Exception as exc:  # noqa: BLE001
      logger.exception("Hermes failed: %s", exc)
      answer = "對唔住，我而家連唔到 Hermes agent。"
    finally:
      await self._cancel_thinking_task(device)

    if not answer:
      answer = "對唔住，我聽唔清楚你講咩，可唔可以再講一次？"

    logger.info(
      "Hermes session=%s answer_chars=%d preview=%r",
      device.session_id,
      len(answer or ""),
      (answer or "")[:80],
    )

    display_emotion = "happy"
    if device.last_expression in EXPRESSION_PRESETS:
      display_emotion = EXPRESSION_PRESETS[device.last_expression].display_emotion

    await device.ws.send_str(
      json.dumps(
        {
          "session_id": device.session_id,
          "type": "llm",
          "emotion": display_emotion,
          "text": "😊",
        }
      )
    )
    await device.ws.send_str(
      json.dumps({"session_id": device.session_id, "type": "tts", "state": "start"})
    )
    if answer:
      await device.ws.send_str(
        json.dumps(
          {
            "session_id": device.session_id,
            "type": "tts",
            "state": "sentence_start",
            "text": answer,
          }
        )
      )
      try:
        frames = await self._tts.synthesize_opus_frames(answer)
        logger.info("TTS session=%s opus_frames=%d", device.session_id, len(frames))
        for frame in frames:
          await device.ws.send_bytes(frame)
          await asyncio.sleep(self._settings.opus_frame_duration_ms / 1000.0)
      except Exception as exc:  # noqa: BLE001
        logger.exception("TTS failed: %s", exc)
    await device.ws.send_str(
      json.dumps({"session_id": device.session_id, "type": "tts", "state": "stop"})
    )
    device.opus_packets.clear()
    device.pcm_buffer.clear()
    device.had_speech = False
    device.responding = False
    device.respond_cooldown_until = (
      time.monotonic() + max(0.0, self._settings.post_response_cooldown_s)
    )

  async def _handle_mcp(self, device: DeviceSession, payload: dict[str, Any]) -> None:
    inner = payload.get("payload")
    if isinstance(inner, dict):
      handled = self._mcp.handle_incoming(device.session_id, inner)
      if handled:
        logger.debug("MCP response handled session=%s id=%s", device.session_id, inner.get("id"))
      else:
        logger.info("MCP from device session=%s keys=%s", device.session_id, list(inner.keys()))
    else:
      logger.info("MCP from device session=%s (no payload object)", device.session_id)


def _pcm_has_speech(pcm: bytes) -> bool:
  if len(pcm) < 2:
    return False
  samples = struct.unpack(f"<{len(pcm) // 2}h", pcm)
  if not samples:
    return False
  mean_sq = sum(s * s for s in samples) / len(samples)
  return mean_sq**0.5 >= _SPEECH_RMS_THRESHOLD


def _decode_opus_packet(device: DeviceSession, packet: bytes, settings: Settings) -> bytes | None:
  try:
    import opuslib

    if device.decoder is None:
      device.decoder = opuslib.Decoder(settings.opus_sample_rate, settings.opus_channels)
    frame_size = int(settings.opus_sample_rate * settings.opus_frame_duration_ms / 1000)
    return device.decoder.decode(packet, frame_size)
  except Exception:  # noqa: BLE001
    return None
