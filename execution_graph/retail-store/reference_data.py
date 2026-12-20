"""Resolve independent snapshots at the execution time, never from trace values."""

import json
from datetime import datetime


def instant(value):
    if not isinstance(value, str):
        raise ValueError("Expected an ISO timestamp")
    time = datetime.fromisoformat(value)
    if time.tzinfo is None:
        raise ValueError("Reference times require a timezone")
    return time


def validate(records):
    if not isinstance(records, list):
        raise ValueError("Expected a list of references")
    for row in records:
        if not isinstance(row, dict) or "value" not in row:
            raise ValueError("Expected a reference with a value")
        required = {"key", "source", "version", "snapshot", "effective_from"}
        if row.keys() - required - {"effective_until", "value"}:
            raise ValueError("Unexpected reference fields")
        for field in required:
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Invalid reference {field}")
        start = instant(row["effective_from"])
        if row.get("effective_until") is not None and instant(row["effective_until"]) <= start:
            raise ValueError("Empty reference interval")
    return records


def resolve(records, key, execution_time):
    if not execution_time:
        return {"status": "unavailable", "references": []}
    time = instant(execution_time)
    matches = [
        row for row in validate(records)
        if row["key"] == key and instant(row["effective_from"]) <= time
        and (row.get("effective_until") is None or time < instant(row["effective_until"]))
    ]
    values = {json.dumps(row["value"], sort_keys=True) for row in matches}
    status = "conflicting" if len(values) > 1 else "available" if matches else "unavailable"
    return {"status": status, "references": matches}
