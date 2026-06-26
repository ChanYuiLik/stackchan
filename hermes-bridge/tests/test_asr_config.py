import pytest

from stackchan_hermes_bridge.asr import (
  AsrEngine,
  is_likely_whisper_prompt_hallucination,
  sanitize_whisper_transcript,
)
from stackchan_hermes_bridge.config import Settings

OLD_PROMPT = (
  "以下係香港廣東話口語，請用繁體中文輸出。"
  "常見詞：興奮、開心、傷心、望住我、整個樣。"
)
NEW_PROMPT = "廣東話口語。你叫咩名。你好。今日天氣點呀。"


def test_whisper_initial_prompt_from_settings() -> None:
  settings = Settings(
    _env_file=None,
    asr_whisper_initial_prompt="以下係香港廣東話口語",
  )
  engine = AsrEngine(settings)
  assert engine._whisper_initial_prompt() == "以下係香港廣東話口語"


def test_whisper_initial_prompt_empty_becomes_none() -> None:
  settings = Settings(_env_file=None, asr_whisper_initial_prompt="   ")
  engine = AsrEngine(settings)
  assert engine._whisper_initial_prompt() is None


@pytest.mark.asyncio
async def test_groq_requires_api_key() -> None:
  settings = Settings(_env_file=None, asr_backend="groq_whisper", groq_api_key="")
  engine = AsrEngine(settings)
  with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
    await engine.transcribe_pcm(b"\x00\x00" * 1600, 16000)


def test_default_whisper_model_is_small() -> None:
  settings = Settings(_env_file=None)
  assert settings.asr_whisper_model == "small"


def test_detects_legacy_prompt_hallucination() -> None:
  assert is_likely_whisper_prompt_hallucination("請用繁體中文輸出。", OLD_PROMPT)
  assert is_likely_whisper_prompt_hallucination(
    "請用繁體中文輸出：興奮、開心、望住我、整個樣。",
    OLD_PROMPT,
  )


def test_keeps_real_cantonese_question() -> None:
  assert not is_likely_whisper_prompt_hallucination("你叫咩名", NEW_PROMPT)
  assert not is_likely_whisper_prompt_hallucination("你叫咩名呀？", NEW_PROMPT)


def test_sanitize_discards_hallucination() -> None:
  assert sanitize_whisper_transcript("請用繁體中文輸出。", OLD_PROMPT) == ""
  assert sanitize_whisper_transcript("你叫咩名", NEW_PROMPT) == "你叫咩名"
