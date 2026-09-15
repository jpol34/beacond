"""Read TPMS readings from a running rtl_433 process, or replay a fixture file."""
from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Iterator

logger = logging.getLogger(__name__)


class Rtl433Source:
    """Launches `rtl_433 -F json` and yields decoded readings as they arrive."""

    def __init__(self, frequency: str = "315M"):
        self.frequency = frequency
        self._proc: subprocess.Popen | None = None

    def __enter__(self) -> Rtl433Source:
        self._proc = subprocess.Popen(
            ["rtl_433", "-f", self.frequency, "-F", "json"],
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
