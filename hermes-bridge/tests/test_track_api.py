from unittest.mock import AsyncMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from stackchan_hermes_bridge.config import Settings
from stackchan_hermes_bridge.robot import RobotController
from stackchan_hermes_bridge.server import create_app
from stackchan_hermes_bridge.tracking import TrackRateLimiter


@pytest.fixture
def settings() -> Settings:
  return Settings(
    _env_file=None,
    bridge_token="test-token",
    track_max_hz=100.0,
  )


@pytest.mark.asyncio
async def test_stackchan_track_maps_and_calls_robot(settings: Settings) -> None:
  app = create_app(settings)
  robot = app["robot"]
  robot.look_at_normalized = AsyncMock(
    return_value={"yaw": 20, "pitch": 30, "speed": 300, "result": True}
  )
  app["track_limiter"] = TrackRateLimiter(max_hz=1000.0)

  server = TestServer(app)
  client = TestClient(server)
  await client.start_server()
  try:
    async with client.post(
      "/stackchan/track",
      json={"x": 0.5, "y": 0.0, "speed": 300},
      headers={"Authorization": "Bearer test-token"},
    ) as resp:
      assert resp.status == 200
      data = await resp.json()
      assert data["ok"] is True
      assert data["result"]["yaw"] == 20
    robot.look_at_normalized.assert_awaited_once()
    args, kwargs = robot.look_at_normalized.await_args
    assert args[0] == 0.5 or kwargs.get("x") == 0.5
  finally:
    await client.close()


@pytest.mark.asyncio
async def test_stackchan_track_rate_limit(settings: Settings) -> None:
  app = create_app(settings)
  app["track_limiter"] = TrackRateLimiter(max_hz=0.5)
  robot = app["robot"]
  robot.look_at_normalized = AsyncMock(return_value={"yaw": 0, "pitch": 0})

  server = TestServer(app)
  client = TestClient(server)
  await client.start_server()
  try:
    headers = {"Authorization": "Bearer test-token"}
    async with client.post(
      "/stackchan/track",
      json={"x": 0.0, "y": 0.0},
      headers=headers,
    ) as resp:
      assert resp.status == 200
    async with client.post(
      "/stackchan/track",
      json={"x": 0.1, "y": 0.0},
      headers=headers,
    ) as resp:
      assert resp.status == 429
  finally:
    await client.close()


@pytest.mark.asyncio
async def test_stackchan_track_stop(settings: Settings) -> None:
  app = create_app(settings)
  robot = app["robot"]
  robot.look_center = AsyncMock(return_value=True)

  server = TestServer(app)
  client = TestClient(server)
  await client.start_server()
  try:
    async with client.post(
      "/stackchan/track/stop",
      json={},
      headers={"Authorization": "Bearer test-token"},
    ) as resp:
      assert resp.status == 200
      assert (await resp.json())["ok"] is True
    robot.look_center.assert_awaited_once()
  finally:
    await client.close()
