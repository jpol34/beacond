import os
import sys
import threading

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


def test_add_from_multiple_threads_is_safe_and_flushes_once_at_threshold(monkeypatch):
    calls = []
    calls_lock = threading.Lock()

    def fake_post(url, json, headers, timeout):
        with calls_lock:
            calls.append(json["events"])
        return _FakeResponse(200)

    monkeypatch.setattr(requests, "post", fake_post)

    uploader = Uploader("http://api.example", "key", batch_size=50)
    n_threads = 10
    events_per_thread = 20

    def worker(thread_idx):
        for i in range(events_per_thread):
            uploader.add(
                {
                    "source_type": "wifi",
                    "identifier": f"{thread_idx:02x}:{i:02x}",
                    "ts": 1,
                }
            )

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    uploader.flush()  # catch whatever didn't hit the batch-size threshold

    total_posted = sum(len(batch) for batch in calls)
    assert total_posted == n_threads * events_per_thread
    # No batch should ever exceed batch_size -- proves the buffer swap under
    # the lock never lets two threads flush overlapping/duplicated slices.
    assert all(len(batch) <= uploader.batch_size for batch in calls)


def test_flush_does_not_hold_lock_during_post(monkeypatch):
    post_started = threading.Event()
    release_post = threading.Event()

    def fake_post(url, json, headers, timeout):
        post_started.set()
        release_post.wait(timeout=5)
        return _FakeResponse(200)

    monkeypatch.setattr(requests, "post", fake_post)

    # A high batch_size means the second add() below stays well under the
    # auto-flush threshold and returns immediately -- isolating "does add()
    # block on the lock" from "does add() also do its own slow network call".
    uploader = Uploader("http://api.example", "key", batch_size=100)
    uploader.add({"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa", "ts": 1})

    # Manually flush in a thread; its fake POST blocks until released below.
    flushing_thread = threading.Thread(target=uploader.flush)
    flushing_thread.start()
    assert post_started.wait(timeout=5), "flush never started its POST"

    # While that POST is "in flight" (not holding the buffer lock), a second
    # add() from another thread must not block.
    second_add_done = threading.Event()

    def second_add():
        uploader.add({"source_type": "wifi", "identifier": "bb:bb:bb:bb:bb:bb", "ts": 2})
        second_add_done.set()

    second_thread = threading.Thread(target=second_add)
    second_thread.start()
    second_thread.join(timeout=5)
    assert second_add_done.is_set(), "add() blocked while a flush's POST was in flight"

    release_post.set()
    flushing_thread.join(timeout=5)
