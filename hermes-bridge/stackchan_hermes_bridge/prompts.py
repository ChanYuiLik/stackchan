"""Optional voice-channel tagging for Hermes (persona lives in the agent profile)."""

from __future__ import annotations


def wrap_voice_message(user_text: str, session_id: str | None = None) -> str:
  """Minimal context for Hermes: raw user speech + which robot session is active."""
  text = (user_text or "").strip()
  if not session_id:
    return text
  return f"[stackchan_voice session_id={session_id}]\n{text}"


def wrap_user_prompt(user_text: str, extra_system: str | None = None) -> str:
  """Deprecated alias — use wrap_voice_message; persona is in ~/.hermes/profiles/<profile>."""
  return wrap_voice_message(user_text)
