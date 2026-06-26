from stackchan_hermes_bridge.hermes_client import _extract_response_text, _parse_hermes_stdout
from stackchan_hermes_bridge.prompts import wrap_voice_message


def test_extract_openai_choices() -> None:
  data = {
    "choices": [{"message": {"role": "assistant", "content": "你好"}}],
  }
  assert _extract_response_text(data) == "你好"


def test_extract_responses_output() -> None:
  data = {
    "output": [
      {
        "type": "message",
        "content": [{"type": "output_text", "text": "好呀"}],
      }
    ]
  }
  assert _extract_response_text(data) == "好呀"


def test_parse_hermes_stdout_uses_cantonese_not_acronym_tail() -> None:
  raw = (
    "I am J.A.R.V.I.S. at your service.\n\n"
    "J.A.R.V.I.S.\n\n"
    "我係 Peter Parker，有咩可以幫到你？\n"
  )
  parsed = _parse_hermes_stdout(raw)
  assert "Peter Parker" in parsed
  assert parsed != "J.A.R.V.I.S."


def test_wrap_voice_message_includes_session() -> None:
  prompt = wrap_voice_message("你叫咩名", "sess-123")
  assert "stackchan_voice" in prompt
  assert "sess-123" in prompt
  assert "你叫咩名" in prompt
