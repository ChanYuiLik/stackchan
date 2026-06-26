from __future__ import annotations

import asyncio
import logging
import struct
import tempfile
from pathlib import Path

import edge_tts

from .config import Settings

logger = logging.getLogger(__name__)


class TtsEngine:
  def __init__(self, settings: Settings) -> None:
    self._settings = settings

  async def synthesize_opus_frames(self, text: str) -> list[bytes]:
    backend = self._settings.tts_backend.lower()
    if backend == "mock":
      return _mock_opus_frames(self._settings)
    if backend == "edge":
      pcm = await self._edge_pcm(text)
      return _pcm_to_opus_frames(
        pcm,
        sample_rate=self._settings.opus_sample_rate,
        frame_duration_ms=self._settings.opus_frame_duration_ms,
      )
    raise ValueError(f"Unknown TTS backend: {backend}")

  async def _edge_pcm(self, text: str) -> bytes:
    communicate = edge_tts.Communicate(text, self._settings.tts_voice)

    with tempfile.TemporaryDirectory() as tmp:
      mp3_path = Path(tmp) / "speech.mp3"
      wav_path = Path(tmp) / "speech.wav"

      await communicate.save(str(mp3_path))
      await asyncio.to_thread(_ffmpeg_mp3_to_pcm_wav, mp3_path, wav_path)
      return _read_wav_pcm_mono16(wav_path)


def _ffmpeg_mp3_to_pcm_wav(mp3_path: Path, wav_path: Path) -> None:
  import shutil
  import subprocess

  ffmpeg = shutil.which("ffmpeg")
  if not ffmpeg:
    raise RuntimeError("ffmpeg required for edge TTS pipeline")
  subprocess.run(
    [
      ffmpeg,
      "-y",
      "-i",
      str(mp3_path),
      "-ac",
      "1",
      "-ar",
      "16000",
      "-f",
      "wav",
      str(wav_path),
    ],
    check=True,
    capture_output=True,
  )


def _read_wav_pcm_mono16(path: Path) -> bytes:
  import wave

  with wave.open(str(path), "rb") as wf:
    if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
      raise ValueError("Expected mono 16-bit WAV")
    return wf.readframes(wf.getnframes())


def _pcm_to_opus_frames(pcm: bytes, sample_rate: int, frame_duration_ms: int) -> list[bytes]:
  import opuslib

  frame_size = int(sample_rate * frame_duration_ms / 1000)
  encoder = opuslib.Encoder(sample_rate, 1, opuslib.APPLICATION_VOIP)
  frames: list[bytes] = []
  samples = len(pcm) // 2
  pcm_samples = struct.unpack(f"<{samples}h", pcm)

  offset = 0
  while offset < samples:
    chunk = pcm_samples[offset : offset + frame_size]
    if len(chunk) < frame_size:
      chunk = chunk + (0,) * (frame_size - len(chunk))
    frame_bytes = struct.pack(f"<{frame_size}h", *chunk)
    packet = encoder.encode(frame_bytes, frame_size)
    frames.append(packet)
    offset += frame_size
  return frames


def _mock_opus_frames(settings: Settings) -> list[bytes]:
  # Short silence-like frames for protocol testing without ffmpeg/opus deps failing
  import opuslib

  sample_rate = settings.opus_sample_rate
  frame_size = int(sample_rate * settings.opus_frame_duration_ms / 1000)
  encoder = opuslib.Encoder(sample_rate, 1, opuslib.APPLICATION_VOIP)
  silence = struct.pack(f"<{frame_size}h", *([0] * frame_size))
  return [encoder.encode(silence, frame_size) for _ in range(5)]
