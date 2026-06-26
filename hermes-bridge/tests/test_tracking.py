from stackchan_hermes_bridge.tracking import (
  TrackRateLimiter,
  normalized_to_head_angles,
)


def test_normalized_center() -> None:
  yaw, pitch = normalized_to_head_angles(0.0, -1.0)
  assert yaw == 0
  assert pitch == 0


def test_normalized_right_up() -> None:
  yaw, pitch = normalized_to_head_angles(1.0, 1.0)
  assert yaw == 45
  assert pitch == 45


def test_normalized_left() -> None:
  yaw, pitch = normalized_to_head_angles(-1.0, 0.0)
  assert yaw == -45
  assert 20 <= pitch <= 25


def test_rate_limiter() -> None:
  limiter = TrackRateLimiter(max_hz=10.0)
  assert limiter.should_send() is True
  assert limiter.should_send() is False
  limiter.reset()
  assert limiter.should_send() is True
