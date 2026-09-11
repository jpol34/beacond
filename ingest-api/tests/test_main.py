import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/db")
os.environ.setdefault("INGEST_API_KEY", "admin-test-key")
os.environ.setdefault("INGEST_COLLECTOR_KEY", "collector-test-key")

import main
import pytest
from fastapi import HTTPException


def test_require_write_key_accepts_admin_key():
    main.require_write_key(x_api_key="admin-test-key")


def test_require_write_key_accepts_collector_key():
    main.require_write_key(x_api_key="collector-test-key")


def test_require_write_key_rejects_wrong_key():
    with pytest.raises(HTTPException) as exc:
        main.require_write_key(x_api_key="wrong-key")
    assert exc.value.status_code == 401


def test_require_write_key_rejects_missing_key():
    with pytest.raises(HTTPException):
        main.require_write_key(x_api_key=None)


def test_require_read_key_accepts_admin_key():
    main.require_read_key(x_api_key="admin-test-key")


def test_require_read_key_rejects_collector_key():
    """The collector key is write-only -- a compromised Pi can't read history."""
    with pytest.raises(HTTPException) as exc:
        main.require_read_key(x_api_key="collector-test-key")
    assert exc.value.status_code == 401


def test_matches_rejects_missing_candidate_even_if_expected_is_empty():
    """A blank/unset secret must never be satisfiable by a missing header."""
    assert main._matches(None, "") is False
    assert main._matches("", "") is False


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
