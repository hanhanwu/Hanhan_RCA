"""Finite query interpreter. Input is plain data, outputs are projections, never literals."""
from .agent import validate


def project(stage, program, rows, *, empty=False, timeout=False, revision=None):
    validate(stage, program)
    guard = program["when"]
    if not rows or (guard == "empty" and not empty) or (guard == "timeout" and not timeout):
        return {}
    if program["select"] == "highest":
        row = max(rows, key=lambda r: r.get("revision") or 0)
    elif program["select"] == "newest":
        row = max(rows, key=lambda r: r["document"]["effective_date"])
    else:
        row = rows[-1]
    if guard == "older" and (revision is None or (row.get("revision") or 0) <= revision):
        return {}
    return {k: row[k] for k in program["emit"] if k in row and row[k] is not None}
