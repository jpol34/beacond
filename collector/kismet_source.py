"""Pull device records from a running Kismet instance, or replay a fixture file."""
from __future__ import annotations

import json
import time
from typing import Iterator

import requests


class KismetSource:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.auth = (username, password)
        self._last_ts = 0

    def poll(self) -> list[dict]:
        """Return devices seen since the last poll."""
        url = f"{self.base_url}/devices/last-time/{self._last_ts}/devices.json"
        resp = requests.get(url, auth=self.auth, timeout=10)
        resp.raise_for_status()
        self._last_ts = int(time.time())
        return resp.json()


class KismetReplaySource:
    """Reads a JSON array fixture file once, for local testing without hardware."""

    def __init__(self, fixture_path: str):
        self.fixture_path = fixture_path
        self._served = False

    def poll(self) -> list[dict]:
        if self._served:
            return []
        self._served = True
        with open(self.fixture_path) as f:
            return json.load(f)
