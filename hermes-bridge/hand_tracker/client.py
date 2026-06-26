"""HTTP client for hermes-bridge /stackchan/track endpoints."""

from __future__ import annotations

import os
from typing import Any

import requests


class StackChanTrackClient:
  def __init__(
    self,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout_s: float = 2.0,
  ) -> None:
    self._base = (base_url or os.environ.get("STACKCHAN_BRIDGE_URL", "http://127.0.0.1:8765")).rstrip(
      "/"
    )
    self._key = api_key or os.environ.get("STACKCHAN_BRIDGE_KEY", os.environ.get("BRIDGE_TOKEN", ""))
    self._timeout = timeout_s

  def _headers(self) -> dict[str, str]:
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if self._key:
      headers["Authorization"] = f"Bearer {self._key}"
    return headers

  def status(self) -> dict[str, Any]:
    resp = requests.get(f"{self._base}/stackchan/status", headers=self._headers(), timeout=self._timeout)
    resp.raise_for_status()
    return resp.json()

  def track(self, x: float, y: float, speed: int = 300) -> dict[str, Any]:
    resp = requests.post(
      f"{self._base}/stackchan/track",
      json={"x": x, "y": y, "speed": speed},
      headers=self._headers(),
      timeout=self._timeout,
    )
    if resp.status_code == 429:
      return {"ok": False, "rate_limited": True}
    resp.raise_for_status()
    return resp.json()

  def track_stop(self) -> dict[str, Any]:
    resp = requests.post(
      f"{self._base}/stackchan/track/stop",
      json={},
      headers=self._headers(),
      timeout=self._timeout,
    )
    resp.raise_for_status()
    return resp.json()
