"""beacond collector: normalizes Kismet + rtl_433 output and uploads to the ingest API.

Usage:
    python main.py --live                          # real Kismet + rtl_433 on the Pi
    python main.py --replay-kismet fixtures/kismet_sample.json \\
                    --replay-rtl433 fixtures/rtl433_sample.jsonl   # local testing, no hardware
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import threading

from dotenv import load_dotenv
from kismet_source import KismetReplaySource, KismetSource
from normalize import normalize_kismet_device, normalize_rtl433_reading
from rtl433_source import Rtl433ReplaySource, Rtl433Source
from uploader import Uploader

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

KISMET_POLL_INTERVAL_SECONDS = int(os.environ.get("KISMET_POLL_INTERVAL_SECONDS", "3"))
FLUSH_INTERVAL_SECONDS = int(os.environ.get("FLUSH_INTERVAL_SECONDS", "2"))
TPMS_FREQUENCY = os.environ.get("TPMS_FREQUENCY", "315M")
UPLOAD_BATCH_SIZE = int(os.environ.get("UPLOAD_BATCH_SIZE", "50"))


def run(kismet_source, rtl433_source, uploader: Uploader) -> None:
    """One-shot sequential pass: poll Kismet, drain rtl_433, flush. Used by replay mode,
    where both sources are bounded/finite. Not used by --live (see run_live) since a live
    rtl_433 stream never ends, which would starve Kismet polling forever if run sequentially.
    """
    if kismet_source:
        for device in kismet_source.poll():
            event = normalize_kismet_device(device)
            if event:
                uploader.add(event)

    if rtl433_source:
        for reading in rtl433_source.readings():
            event = normalize_rtl433_reading(reading)
            if event:
                uploader.add(event)

    uploader.flush()


def _kismet_loop(
    kismet_source, uploader: Uploader, stop_event: threading.Event, interval_seconds: float
) -> None:
    while not stop_event.is_set():
        for device in kismet_source.poll():
            event = normalize_kismet_device(device)
            if event:
                uploader.add(event)
        stop_event.wait(interval_seconds)


def _rtl433_loop(rtl433_source, uploader: Uploader) -> None:
    for reading in rtl433_source.readings():
        event = normalize_rtl433_reading(reading)
        if event:
            uploader.add(event)


def _flush_loop(uploader: Uploader, stop_event: threading.Event, interval_seconds: float) -> None:
    while not stop_event.is_set():
        stop_event.wait(interval_seconds)
        uploader.flush()


def start_live_threads(
    kismet_source,
    rtl433_source,
    uploader: Uploader,
    stop_event: threading.Event,
    kismet_interval_seconds: float,
    flush_interval_seconds: float,
) -> list[threading.Thread]:
    """Start the Kismet-poll, rtl_433-read, and periodic-flush threads. Returns them
    started but not joined -- the caller is responsible for joining after stop_event fires.
    """
    threads = [
        threading.Thread(
            target=_kismet_loop,
            args=(kismet_source, uploader, stop_event, kismet_interval_seconds),
            name="kismet-poll",
            daemon=True,
        ),
        threading.Thread(
            target=_rtl433_loop,
            args=(rtl433_source, uploader),
            name="rtl433-read",
            daemon=True,
        ),
        threading.Thread(
            target=_flush_loop,
            args=(uploader, stop_event, flush_interval_seconds),
            name="flush-timer",
            daemon=True,
        ),
    ]
    for thread in threads:
        thread.start()
    return threads


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="poll real Kismet/rtl_433")
    parser.add_argument("--replay-kismet", help="path to a Kismet devices.json fixture")
    parser.add_argument("--replay-rtl433", help="path to an rtl_433 JSONL fixture")
    args = parser.parse_args()

    api_url = os.environ["INGEST_API_URL"]
    api_key = os.environ["INGEST_COLLECTOR_KEY"]
    uploader = Uploader(api_url, api_key, batch_size=UPLOAD_BATCH_SIZE)

    if args.live:
        kismet = KismetSource(
            base_url=os.environ.get("KISMET_URL", "http://localhost:2501"),
            username=os.environ["KISMET_USER"],
            password=os.environ["KISMET_PASS"],
        )
        stop_event = threading.Event()

        def _handle_signal(signum, frame):
            logger.info("Received signal %d, shutting down", signum)
            stop_event.set()

        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)

        with Rtl433Source(frequency=TPMS_FREQUENCY) as rtl433:
            threads = start_live_threads(
                kismet, rtl433, uploader, stop_event,
                KISMET_POLL_INTERVAL_SECONDS, FLUSH_INTERVAL_SECONDS,
            )
            stop_event.wait()
            # Exiting this `with` block terminates the rtl_433 subprocess, which closes
            # its stdout and unblocks the rtl433-read thread's blocking readline loop.
        for thread in threads:
            thread.join(timeout=10)
        uploader.flush()
    else:
        kismet = KismetReplaySource(args.replay_kismet) if args.replay_kismet else None
        rtl433 = Rtl433ReplaySource(args.replay_rtl433) if args.replay_rtl433 else None
        run(kismet, rtl433, uploader)
        print(f"Replay complete: uploaded batch(es), {len(uploader._buffer)} events still buffered")


if __name__ == "__main__":
    main()
