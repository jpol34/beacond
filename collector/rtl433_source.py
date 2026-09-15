"""Read rtl_433 readings from a running rtl_433 process, or replay a fixture file."""
from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Iterator, Sequence

logger = logging.getLogger(__name__)

DEFAULT_FREQUENCIES = ("315M", "433.92M")
DEFAULT_HOP_INTERVAL_SECONDS = 60


class Rtl433Source:
    """Launches `rtl_433 -F json` and yields decoded readings as they arrive.

    Hops across `frequencies` every `hop_interval_seconds`, so a single
    dongle can capture multiple ISM-band protocols (e.g. TPMS at 315MHz and
    weather stations/doorbells/remotes at 433.92MHz) instead of being locked
    to one band.
    """

    def __init__(
        self,
        frequencies: Sequence[str] = DEFAULT_FREQUENCIES,
        hop_interval_seconds: int = DEFAULT_HOP_INTERVAL_SECONDS,
    ):
        self.frequencies = frequencies
        self.hop_interval_seconds = hop_interval_seconds
        self._proc: subprocess.Popen | None = None

    def __enter__(self) -> Rtl433Source:
        cmd = ["rtl_433"]
        for frequency in self.frequencies:
            cmd += ["-f", frequency]
        cmd += ["-H", str(self.hop_interval_seconds), "-F", "json"]
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            text=True,
        )
        return self

    def __exit__(self, *exc):
        if self._proc:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()

    def readings(self) -> Iterator[dict]:
        assert self._proc and self._proc.stdout
        for line in self._proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                logger.warning(
                    "Dropping malformed rtl_433 JSON line (truncated): %r",
                    line[:200],
                )
                continue


class Rtl433ReplaySource:
    """Reads newline-delimited JSON from a fixture file, for local testing."""

    def __init__(self, fixture_path: str):
        self.fixture_path = fixture_path

    def readings(self) -> Iterator[dict]:
        with open(self.fixture_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                yield json.loads(line)
