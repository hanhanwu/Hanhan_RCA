"""Versioned string state for async key/value stores with an event sink."""

import asyncio
import json
from dataclasses import asdict, dataclass
from uuid import uuid4

from rca.verification import runtime


@dataclass(frozen=True)
class Snapshot:
    value: str | None
    version: str | None = None

    @classmethod
    def parse(cls, raw):
        if raw is None or not raw.startswith("{"):
            return cls(raw)
        try:
            data = json.loads(raw)
        except ValueError:
            return cls(None)
        value, version = data.get("value"), data.get("version")
        if isinstance(value, str) and isinstance(version, str) and version:
            return cls(value, version)
        return cls(None)


async def save(store, customer_id, key, value, emit):
    """One acknowledged set persists the value and its opaque write ID together."""
    after = Snapshot(value, uuid4().hex)
    fields = dict(scope="customer", customer_id=customer_id, key=key,
                  write_id=after.version, value=value)
    emit("retail.memory_write_attempt", **fields)
    try:
        before = Snapshot.parse(await store.get(key))
    except Exception as error:
        emit("retail.memory_snapshot_error", **fields, error_type=type(error).__name__)
        before = None
    fields["observed_before"] = asdict(before) if before else None
    try:
        await store.set(key, json.dumps(asdict(after)))
    except (Exception, asyncio.CancelledError) as error:
        emit("retail.memory_write_failed", **fields, error_type=type(error).__name__,
             commit_status="unknown")
        raise
    runtime.active.acknowledge(customer_id, key, after)
    emit("retail.memory_write", **fields, version=after.version, commit_status="acknowledged")


async def recall(store, customer_id, key, emit, *, select, transform):
    stored = Snapshot.parse(await store.get(key))
    retrieved = runtime.active.memory("Memory retrieval", customer_id, key, stored, select(stored))
    exposed = transform(retrieved.value)
    # A versioned exposure must carry its own version, preserving the independent read event.
    if not isinstance(exposed, Snapshot):
        exposed = Snapshot(exposed, retrieved.version)
    exposed = runtime.active.memory("Exposed memory", customer_id, key, stored, exposed)
    value = exposed.value
    emit("retail.memory_read", scope="customer", customer_id=customer_id, key=key,
         storage=asdict(stored), retrieved=asdict(retrieved),
         version=exposed.version, value=value)
    return value
