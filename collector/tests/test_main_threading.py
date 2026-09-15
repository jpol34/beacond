import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main


class FakeKismetSource:
    """Returns the same fixture devices on every poll -- tracks call count so
    the test can assert the live-mode loop actually re-polls on a schedule,
    rather than only once.
    """

    def __init__(self, devices):
        self.devices = devices
        self.poll_calls = 0

    def poll(self):
        self.poll_calls += 1
        return self.devices


class FakeRtl433Source:
    """Simulates a live rtl_433 subprocess: yields fixture readings, then
    blocks (like a real Popen stdout pipe blocking on read) until `close()`
    is called (like the subprocess being terminated and its stdout closing).
    """

    def __init__(self, readings):
        self._readings = readings
        self._closed = threading.Event()

    def readings(self):
        yield from self._readings
        self._closed.wait()

    def close(self):
        self._closed.set()


class FakeUploader:
    def __init__(self):
        self.events = []
        self.flush_count = 0
        self._lock = threading.Lock()

    def add(self, event):
        with self._lock:
            self.events.append(event)

    def flush(self):
        with self._lock:
            self.flush_count += 1


def test_live_threads_repoll_kismet_and_interleave_with_rtl433(monkeypatch):
    # Identity normalizers so the fakes' raw dicts pass straight through.
    monkeypatch.setattr(main, "normalize_kismet_device", lambda d: d)
    monkeypatch.setattr(main, "normalize_rtl433_reading", lambda r: r)

    kismet = FakeKismetSource(devices=[{"id": "kismet-device"}])
    rtl433 = FakeRtl433Source(readings=[{"id": "tpms-reading"}])
    uploader = FakeUploader()
    stop_event = threading.Event()

    threads = main.start_live_threads(
        kismet,
        rtl433,
        uploader,
        stop_event,
        kismet_interval_seconds=0.02,
        flush_interval_seconds=0.03,
    )
    try:
        time.sleep(0.2)
    finally:
        stop_event.set()
        rtl433.close()  # unblocks the rtl433-read thread's blocking wait
        for thread in threads:
            thread.join(timeout=2)

    # Regression test for the original bug: Kismet must be polled repeatedly,
    # not just once, while rtl_433 readings are also being processed.
    assert kismet.poll_calls > 1
    assert {"id": "kismet-device"} in uploader.events
    assert {"id": "tpms-reading"} in uploader.events
    # The flush timer must fire independently of the batch-size threshold.
    assert uploader.flush_count > 0
