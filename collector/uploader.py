"""Batch events and POST them to the ingest API."""
from __future__ import annotations

import logging
import threading
import time
import uuid

import requests

logger = logging.getLogger(__name__)


class Uploader:
    def __init__(
        self,
        api_url: str,
        api_key: str,
        batch_size: int = 50,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
    ):
        self.events_url = f"{api_url.rstrip('/')}/events"
        self.headers = {"x-api-key": api_key}
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self._buffer: list[dict] = []
        self._lock = threading.Lock()

    def add(self, event: dict) -> None:
        if event.get("ts") is None:
            event["ts"] = int(time.time())
        with self._lock:
            self._buffer.append(event)
            should_flush = len(self._buffer) >= self.batch_size
        if should_flush:
            self.flush()

    def flush(self) -> None:
        with self._lock:
            if not self._buffer:
                return
            batch, self._buffer = self._buffer, []
        # One key per batch, reused across every retry attempt of that same
        # batch so a retried send doesn't get double-ingested server-side.
        idempotency_key = str(uuid.uuid4())

        attempt = 0
        while True:
            attempt += 1
            try:
                resp = requests.post(
                    self.events_url,
                    json={"events": batch, "idempotency_key": idempotency_key},
                    headers=self.headers,
                    timeout=10,
                )
                resp.raise_for_status()
                return
            except requests.RequestException:
                if attempt > self.max_retries:
                    logger.exception(
                        "Failed to upload batch of %d events after %d attempts; dropping it",
                        len(batch),
                        attempt,
                    )
                    return
                delay = self.backoff_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "Upload attempt %d/%d failed, retrying in %.1fs",
                    attempt,
                    self.max_retries,
                    delay,
                )
                time.sleep(delay)
