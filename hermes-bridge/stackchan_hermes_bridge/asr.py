from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import aiohttp

from .config import Settings

logger = logging.getLogger(__name__)

# Short sample phrases (not instructions). Long instructional prompts cause Whisper
# to hallucinate the prompt text when audio is quiet or short.
DEFAULT_WHISPER_INITIAL_PROMPT = "廣東話口語。你叫咩名。你好。今日天氣點呀。"

# Substrings that appear when Whisper echoes an old/long initial_prompt.
_PROMPT_LEAK_MARKERS = (
  "請用繁體中文輸出",
  "以下係香港廣東話",
  "常見詞",
  "繁體中文輸出",
)


def _norm_for_compare(text: str) -> str:
  return re.sub(r"[\s，。、：；！？,.:;!?\u3000]", "", text or "")


def is_likely_whisper_prompt_hallucination(text: str, initial_prompt: str | None) -> bool:
  """True when transcript looks like Whisper repeating the initial_prompt."""
  t = (text or "").strip()
  if not t:
    return False
  for marker in _PROMPT_LEAK_MARKERS:
    if marker in t:
      return True
  if not initial_prompt:
    return False
  nt = _norm_for_compare(t)
  if not nt:
    return False
  # Multiple comma-separated prompt fragments (legacy long prompts echoed verbatim).
  fragments = [
    _norm_for_compare(part)
    for part in re.split(r"[，。、：；\s]+", initial_prompt)
    if len(part.strip()) >= 2
  ]
  if not fragments:
    return False
  matched = sum(1 for frag in fragments if frag and frag in nt)
  return matched >= 2


def sanitize_whisper_transcript(text: str, initial_prompt: str | None) -> str:
  cleaned = (text or "").strip()
  if not cleaned:
    return ""
  if is_likely_whisper_prompt_hallucination(cleaned, initial_prompt):
    logger.warning("STT discarded likely prompt hallucination: %r", cleaned[:120])
    return ""
  return cleaned


class AsrEngine:
  def __init__(self, settings: Settings) -> None:
    self._settings = settings

  async def transcribe_pcm(self, pcm_s16le: bytes, sample_rate: int = 16000) -> str:
    backend = self._settings.asr_backend.lower()
    if backend == "mock":
      return "今日天氣點呀？"
    if backend == "whisper_cli":
      return await self._whisper_cli(pcm_s16le, sample_rate)
    if backend == "groq_whisper":
      return await self._groq_whisper(pcm_s16le, sample_rate)
    raise ValueError(f"Unknown ASR backend: {backend}")

  def _whisper_initial_prompt(self) -> str | None:
    prompt = (self._settings.asr_whisper_initial_prompt or "").strip()
    return prompt or None

  async def _whisper_cli(self, pcm_s16le: bytes, sample_rate: int) -> str:
    cmd = _whisper_command()
    if not cmd:
      raise RuntimeError(
        "whisper CLI not found; set ASR_BACKEND=mock or: pip install openai-whisper"
      )

    initial_prompt = self._whisper_initial_prompt()

    def run() -> str:
      with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "audio.wav"
        _pcm_to_wav(pcm_s16le, sample_rate, wav_path)
        args = [
          *cmd,
          str(wav_path),
          "--model",
          self._settings.asr_whisper_model,
          "--language",
          self._settings.asr_whisper_language,
          "--output_format",
          "txt",
          "--output_dir",
          tmp,
        ]
        if initial_prompt:
          args.extend(["--initial_prompt", initial_prompt])
        # Reduces repetition / prompt echo on short utterances.
        args.extend(["--condition_on_previous_text", "False"])
        proc = subprocess.run(
          args,
          capture_output=True,
          text=True,
          check=False,
        )
        if proc.returncode != 0:
          raise RuntimeError((proc.stderr or proc.stdout or "whisper failed")[:500])
        txt_path = Path(tmp) / "audio.txt"
        if txt_path.exists():
          raw = txt_path.read_text(encoding="utf-8").strip()
        else:
          txt_files = list(Path(tmp).glob("*.txt"))
          if not txt_files:
            raw = ""
          else:
            raw = txt_files[0].read_text(encoding="utf-8").strip()
        return sanitize_whisper_transcript(raw, initial_prompt)

    return await asyncio.to_thread(run)

  async def _groq_whisper(self, pcm_s16le: bytes, sample_rate: int) -> str:
    api_key = (self._settings.groq_api_key or "").strip()
    if not api_key:
      raise RuntimeError("GROQ_API_KEY is required for ASR_BACKEND=groq_whisper")

    def encode_wav() -> bytes:
      with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "audio.wav"
        _pcm_to_wav(pcm_s16le, sample_rate, wav_path)
        return wav_path.read_bytes()

    wav_bytes = await asyncio.to_thread(encode_wav)
    url = self._settings.groq_whisper_url.rstrip("/")
    headers = {"Authorization": f"Bearer {api_key}"}
    form = aiohttp.FormData()
    form.add_field(
      "file",
      wav_bytes,
      filename="audio.wav",
      content_type="audio/wav",
    )
    form.add_field("model", self._settings.groq_whisper_model)
    form.add_field("language", self._settings.asr_whisper_language)
    form.add_field("response_format", "json")
    initial_prompt = self._whisper_initial_prompt()
    if initial_prompt:
      form.add_field("prompt", initial_prompt)

    timeout = aiohttp.ClientTimeout(total=120)
    async with aiohttp.ClientSession(timeout=timeout) as session:
      async with session.post(
        f"{url}/audio/transcriptions",
        data=form,
        headers=headers,
      ) as resp:
        if resp.status >= 400:
          body = await resp.text()
          raise RuntimeError(f"Groq Whisper HTTP {resp.status}: {body[:300]}")
        data = await resp.json(content_type=None)
    if isinstance(data, dict):
      text = data.get("text")
      if isinstance(text, str):
        return sanitize_whisper_transcript(text, initial_prompt)
    return ""


def _whisper_command() -> list[str] | None:
  whisper = shutil.which("whisper")
  if whisper:
    return [whisper]
  import sys

  try:
    import whisper  # noqa: F401
  except ImportError:
    return None
  return [sys.executable, "-m", "whisper"]


def _pcm_to_wav(pcm: bytes, sample_rate: int, path: Path) -> None:
  import wave

  with wave.open(str(path), "wb") as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(sample_rate)
    wf.writeframes(pcm)
