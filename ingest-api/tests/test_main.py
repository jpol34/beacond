import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/db")
os.environ.setdefault("INGEST_API_KEY", "admin-test-key")
os.environ.setdefault("INGEST_COLLECTOR_KEY", "collector-test-key")

import main
import pytest

# Auth tests (require_write_key/require_read_key) moved to test_auth_db.py --
# they need a real DB now that keys are resolved from the api_keys table.


def test_event_rejects_oversized_extra():
    with pytest.raises(Exception):  # noqa: B017 -- pydantic ValidationError
        main.Event(source_type="wifi", identifier="AA:BB:CC:DD:EE:FF", extra={"x": "a" * 5000})


def test_event_accepts_normal_extra():
    event = main.Event(source_type="wifi", identifier="AA:BB:CC:DD:EE:FF", extra={"name": "test"})
    assert event.extra == {"name": "test"}


def test_event_batch_rejects_oversized_batch():
    events = [
        {"source_type": "wifi", "identifier": f"AA:BB:CC:DD:EE:{i:02X}"}
        for i in range(main.MAX_BATCH_SIZE + 1)
    ]
    with pytest.raises(Exception):  # noqa: B017 -- pydantic ValidationError
        main.EventBatch(events=events)


def test_event_batch_accepts_max_size_batch():
    events = [
        {"source_type": "wifi", "identifier": f"AA:BB:CC:DD:EE:{i:02X}"}
        for i in range(main.MAX_BATCH_SIZE)
    ]
    batch = main.EventBatch(events=events)
    assert len(batch.events) == main.MAX_BATCH_SIZE
