"""Unit tests for `Broadcaster` in isolation -- no FastAPI app, no DB.

See `tests/conftest.py`'s `client` fixture docstring for why an end-to-end
"POST via TestClient, assert a concurrent stream subscriber receives it"
test doesn't fit this repo's test infra: the session-scoped DB fixture never
runs the app's startup event, so `Broadcaster.bind_loop()` is never called
under it. Real end-to-end SSE delivery is verified manually instead (see the
PR description); this file proves the `Broadcaster` primitive itself is
correct, and `test_events_db.py` proves `ingest_events()` calls it with the
right shapes.
"""

import asyncio

import pytest
from sse import Broadcaster

pytestmark = pytest.mark.asyncio


async def test_subscribe_then_publish_delivers():
    b = Broadcaster()
    b.bind_loop(asyncio.get_running_loop())
    q = b.subscribe()

    b.publish("sighting", {"identifier": "aa:bb"})

    event_type, data = await asyncio.wait_for(q.get(), timeout=1)
    assert event_type == "sighting"
    assert data == {"identifier": "aa:bb"}


async def test_publish_before_any_subscriber_is_a_noop():
    b = Broadcaster()
    b.bind_loop(asyncio.get_running_loop())

    # No subscribers yet -- must not raise or hang.
    b.publish("sighting", {"identifier": "aa:bb"})
    await asyncio.sleep(0)


async def test_publish_before_bind_loop_is_a_noop():
    b = Broadcaster()
    q = b.subscribe()

    # bind_loop() hasn't been called -- publish() has nowhere to dispatch to.
    b.publish("sighting", {"identifier": "aa:bb"})

    assert q.empty()


async def test_multiple_subscribers_each_receive_the_event():
    b = Broadcaster()
    b.bind_loop(asyncio.get_running_loop())
    q1 = b.subscribe()
    q2 = b.subscribe()

    b.publish("stats", {"total_devices": 3})

    for q in (q1, q2):
        event_type, data = await asyncio.wait_for(q.get(), timeout=1)
        assert event_type == "stats"
        assert data == {"total_devices": 3}


async def test_unsubscribe_stops_delivery():
    b = Broadcaster()
    b.bind_loop(asyncio.get_running_loop())
    q = b.subscribe()
    b.unsubscribe(q)

    b.publish("sighting", {"identifier": "aa:bb"})
    await asyncio.sleep(0)

    assert q.empty()


async def test_full_queue_drops_oldest_rather_than_blocking():
    b = Broadcaster()
    b.bind_loop(asyncio.get_running_loop())
    q = b.subscribe(maxsize=2)

    b.publish("sighting", {"identifier": "one"})
    b.publish("sighting", {"identifier": "two"})
    b.publish("sighting", {"identifier": "three"})
    await asyncio.sleep(0)

    assert q.qsize() == 2
    first = q.get_nowait()
    second = q.get_nowait()
    assert first == ("sighting", {"identifier": "two"})
    assert second == ("sighting", {"identifier": "three"})
