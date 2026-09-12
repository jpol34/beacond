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
import time

from dotenv import load_dotenv
from kismet_source import KismetReplaySource, KismetSource
from normalize import normalize_kismet_device, normalize_rtl433_reading
from rtl433_source import Rtl433ReplaySource, Rtl433Source
from uploader import Uploader

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

POLL_INTERVAL_SECONDS = int(os.environ.get("POLL_INTERVAL_SECONDS", "10"))
TPMS_FREQUENCY = os.environ.get("TPMS_FREQUENCY", "315M")
UPLOAD_BATCH_SIZE = int(os.environ.get("UPLOAD_BATCH_SIZE", "50"))


def run(kismet_source, rtl433_source, uploader: Uploader) -> None:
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
        with Rtl433Source(frequency=TPMS_FREQUENCY) as rtl433:
            while True:
                run(kismet, rtl433, uploader)
                time.sleep(POLL_INTERVAL_SECONDS)
    else:
        kismet = KismetReplaySource(args.replay_kismet) if args.replay_kismet else None
        rtl433 = Rtl433ReplaySource(args.replay_rtl433) if args.replay_rtl433 else None
        run(kismet, rtl433, uploader)
        print(f"Replay complete: uploaded batch(es), {len(uploader._buffer)} events still buffered")


if __name__ == "__main__":
    main()
