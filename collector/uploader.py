"""Batch events and POST them to the ingest API."""
from __future__ import annotations

import time

import requests


class Uploader:
    def __init__(self, api_url: str, api_key: str, batch_size: int = 50):
        self.events_url = f"{api_url.rstrip('/')}/events"
        self.headers = {"x-api-key": api_key}
        self.batch_size = batch_size
        self._buffer: list[dict] = []

    def add(self, event: dict) -> None:
        if event.get("ts") is None:
            event["ts"] = int(time.time())
        self._buffer.append(event)
        if len(self._buffer) >= self.batch_size:
            self.flush()

    def flush(self) -> None:
        if not self._buffer:
            return
        batch, self._buffer = self._buffer, []
        resp = requests.post(
            self.events_url,
            json={"events": batch},
            headers=self.headers,
            timeout=10,
        )
        resp.raise_for_status()
