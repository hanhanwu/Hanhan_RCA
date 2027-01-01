"""Apply a frozen projection to pre-authorized, single-customer application data."""
from datetime import date

from ..experiments.query import project, validate


def apply(spec, current, rows, *, as_of=None, order_id=None):
    """Caller supplies only the requested relation, scoped to this account and task."""
    stage, program = spec["stage"], spec["program"]
    validate(stage, program)
    source = program["read"][0]
    if source == "catalog":
        if not as_of or not current.get("topic"):
            return current
        rows = [r for r in rows if r["document"].get("topic") == current["topic"]
                and r["document"].get("effective_date")
                and date.fromisoformat(r["document"]["effective_date"]) <= as_of]
    if source in {"orders", "results", "history"}:
        if not order_id:
            return current
        rows = [r for r in rows if r.get("id") == order_id]
    if source == "commits":
        rows = [r for r in rows if r.get("acknowledged") is True and r.get("version")]
    if stage == "Tool result":
        if current["id"] != order_id:
            return current
        row = project(stage, program, rows, revision=current["revision"])
        if not row or row["revision"] <= current["revision"]:
            return current
        return {**current, **row}
    row = project(stage, program, rows, empty=not current)
    if not row:
        return current
    if stage == "Policy retrieval":
        return row["document"]
    if stage in {"Exposed memory", "Memory retrieval"}:
        return {**current, **row}
    field = {"Tool request": "id", "Model input": "result", "Draft": "eta"}[stage]
    return row[field]
