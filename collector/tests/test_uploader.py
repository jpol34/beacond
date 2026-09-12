import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import requests
from uploader import Uploader


class _FakeResponse:
    def __init__(self, status_code=200):
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}")


def test_flush_sends_batched_events_with_idempotency_key(monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append(json)
        return _FakeResponse(200)

    monkeypatch.setattr(requests, "post", fake_post)

    uploader = Uploader("http://api.example", "key", batch_size=10)
    uploader.add({"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa", "ts": 1})
    uploader.flush()

    assert len(calls) == 1
    expected_event = {"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa", "ts": 1}
    assert calls[0]["events"] == [expected_event]
    assert calls[0]["idempotency_key"]


def test_flush_retries_on_failure_then_succeeds(monkeypatch):
    attempts = []

    def fake_post(url, json, headers, timeout):
        attempts.append(json["idempotency_key"])
        if len(attempts) < 3:
            raise requests.ConnectionError("boom")
        return _FakeResponse(200)

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr("uploader.time.sleep", lambda _: None)

    uploader = Uploader("http://api.example", "key", batch_size=10, max_retries=3)
    uploader.add({"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa", "ts": 1})
    uploader.flush()

    assert len(attempts) == 3
    # Every retry of the same batch must reuse the same idempotency key.
    assert len(set(attempts)) == 1


def test_flush_gives_up_after_max_retries_without_raising(monkeypatch):
    attempts = []

    def fake_post(url, json, headers, timeout):
        attempts.append(1)
        raise requests.ConnectionError("boom")

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr("uploader.time.sleep", lambda _: None)

    uploader = Uploader("http://api.example", "key", batch_size=10, max_retries=2)
    uploader.add({"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa", "ts": 1})
    uploader.flush()  # should not raise

    assert len(attempts) == 3  # initial attempt + 2 retries
    assert uploader._buffer == []  # batch is dropped, not left buffered forever
