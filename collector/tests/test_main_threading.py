import os
import sys
import threading
import time

import pytest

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


class FlakyKismetSource:
    """Raises on the first poll(), then behaves like FakeKismetSource -- used
    to prove a transient/control-flow error doesn't kill the Kismet-poll thread.
    """

    def __init__(self, devices):
        self.devices = devices
        self.poll_calls = 0

    def poll(self):
        self.poll_calls += 1
        if self.poll_calls == 1:
            raise RuntimeError("simulated transient Kismet error")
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


def test_kismet_loop_survives_a_poll_error(monkeypatch):
    monkeypatch.setattr(main, "normalize_kismet_device", lambda d: d)
    monkeypatch.setattr(main, "normalize_rtl433_reading", lambda r: r)

    kismet = FlakyKismetSource(devices=[{"id": "kismet-device"}])
    rtl433 = FakeRtl433Source(readings=[])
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
        rtl433.close()
        for thread in threads:
            thread.join(timeout=2)

    # The first poll() raised, but the kismet-poll thread kept running and
    # later polls succeeded and were uploaded.
    assert kismet.poll_calls > 1
    assert {"id": "kismet-device"} in uploader.events
    kismet_thread = next(t for t in threads if t.name == "kismet-poll")
    assert not kismet_thread.is_alive()  # exited cleanly via stop_event, not a crash


def test_rtl433_loop_survives_a_bad_reading(monkeypatch):
    good_reading = {"id": "tpms-good"}
    bad_reading = {"id": "tpms-bad"}

    def flaky_normalize(reading):
        if reading is bad_reading:
            raise ValueError("simulated normalization failure")
        return reading

    monkeypatch.setattr(main, "normalize_rtl433_reading", flaky_normalize)
    monkeypatch.setattr(main, "normalize_kismet_device", lambda d: d)

    kismet = FakeKismetSource(devices=[])
    rtl433 = FakeRtl433Source(readings=[bad_reading, good_reading])
    uploader = FakeUploader()
    stop_event = threading.Event()

    threads = main.start_live_threads(
        kismet,
        rtl433,
        uploader,
        stop_event,
        kismet_interval_seconds=0.05,
        flush_interval_seconds=0.05,
    )
    try:
        time.sleep(0.1)
    finally:
        stop_event.set()
        rtl433.close()
        for thread in threads:
            thread.join(timeout=2)

    # The bad reading was dropped, but the good one that followed it in the
    # same stream was still processed -- the thread didn't die on the bad item.
    assert good_reading in uploader.events
    assert bad_reading not in uploader.events


def test_check_threads_alive_ignores_death_during_graceful_shutdown():
    stop_event = threading.Event()
    finished = threading.Event()

    def short_lived():
        finished.set()

    thread = threading.Thread(target=short_lived, name="short-lived", daemon=True)
    thread.start()
    finished.wait(timeout=2)
    thread.join(timeout=2)
    assert not thread.is_alive()

    # A graceful shutdown was requested, so a joined/finished thread is not a failure.
    stop_event.set()
    assert main.check_threads_alive([thread], stop_event) == []


def test_check_threads_alive_flags_unexpected_death():
    stop_event = threading.Event()
    finished = threading.Event()

    def short_lived():
        finished.set()

    thread = threading.Thread(target=short_lived, name="short-lived", daemon=True)
    thread.start()
    finished.wait(timeout=2)
    thread.join(timeout=2)
    assert not thread.is_alive()

    # No shutdown was requested, so a dead thread is treated as an unexpected failure.
    assert main.check_threads_alive([thread], stop_event) == [thread]


def test_run_watchdog_exits_on_unexpected_thread_death():
    stop_event = threading.Event()
    finished = threading.Event()

    def short_lived():
        finished.set()

    thread = threading.Thread(target=short_lived, name="short-lived", daemon=True)
    thread.start()
    finished.wait(timeout=2)
    thread.join(timeout=2)

    with pytest.raises(SystemExit) as excinfo:
        main.run_watchdog([thread], stop_event, poll_interval_seconds=0.01)
    assert excinfo.value.code == 1


def test_run_watchdog_does_not_exit_on_graceful_shutdown():
    stop_event = threading.Event()
    finished = threading.Event()

    def short_lived():
        finished.set()
        stop_event.set()

    thread = threading.Thread(target=short_lived, name="short-lived", daemon=True)
    thread.start()

    # Should return normally (no SystemExit) once stop_event is set, even
    # though the thread has also finished by then.
    main.run_watchdog([thread], stop_event, poll_interval_seconds=0.01)
    finished.wait(timeout=2)
    thread.join(timeout=2)
