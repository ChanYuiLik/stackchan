from stackchan_hermes_bridge.expressions import (
  detect_expression_from_text,
  normalize_expression_name,
)


def test_normalize_expression_aliases() -> None:
  assert normalize_expression_name("excited") == "excited"
  assert normalize_expression_name("興奮") == "excited"
  assert normalize_expression_name("開心") == "happy"


def test_detect_cantonese_excited() -> None:
  assert detect_expression_from_text("整個興奮樣") == "excited"
  assert detect_expression_from_text("make an exciting face") == "excited"


def test_detect_sad() -> None:
  assert detect_expression_from_text("我好傷心") == "sad"
