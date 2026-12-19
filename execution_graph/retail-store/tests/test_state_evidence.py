import asyncio
from unittest.mock import AsyncMock

import pytest

from state_evidence import Snapshot, recall, save


@pytest.mark.asyncio
async def test_legacy_repeated_and_concurrent_writes():
    events = []
    barrier = asyncio.Barrier(2)
    persisted = []

    async def commit(key, raw):
        await barrier.wait()
        persisted.append(raw)

    store = AsyncMock()
    store.get.return_value = "email"
    store.set.side_effect = commit

    def emit(name, **fields):
        events.append((name, fields))

    args = (store, "customer", "channel")
    assert Snapshot.parse("email") == Snapshot("email", None)
    await asyncio.gather(*(save(*args, "email", emit) for _ in range(2)))
    commits = [fields for name, fields in events if name == "retail.memory_write"]
    assert len({c["version"] for c in commits}) == 2
    assert all(c["observed_before"] == {"value": "email", "version": None} for c in commits)
    assert {c["version"] for c in commits} == {Snapshot.parse(raw).version for raw in persisted}
    store.get.return_value = persisted[-1]
    assert await recall(*args, emit, select=lambda x: x, transform=lambda x: x) == "email"
    assert events[-1][1]["version"] == Snapshot.parse(persisted[-1]).version


@pytest.mark.asyncio
async def test_failed_write_has_no_acknowledged_version():
    events = []
    store = AsyncMock()
    store.get.side_effect = TimeoutError
    store.set.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        await save(store, "a", "key", "sms", lambda name, **fields: events.append((name, fields)))
    assert [name for name, _ in events] == [
        "retail.memory_write_attempt", "retail.memory_snapshot_error", "retail.memory_write_failed"]
    assert len({fields["write_id"] for _, fields in events}) == 1
    assert events[-1][1]["observed_before"] is None
    assert events[-1][1]["commit_status"] == "unknown"
