"""Independent stage-level reproductions. Expected values never enter a correction program."""
from datetime import date

from .program import apply


def case(stage):
    if stage == "Policy retrieval":
        docs = [dict(topic=t, effective_date=d) for t, d in [
            ("returns", "2025-04-10"), ("returns", "2024-11-10"),
            ("returns", "2026-01-01"), ("shipping", "2025-05-10")]]
        return docs[1], docs[0], [dict(document=d) for d in docs], dict(as_of=date(2025, 6, 1))
    if stage in {"Memory retrieval", "Exposed memory"}:
        stale = dict(value="sms", version="v1")
        saved = dict(value="email", version="v2")
        return stale, saved, [dict(saved, acknowledged=True), dict(stale, acknowledged=False)], {}
    if stage == "Tool request":
        return "310", "512", [dict(id="310"), dict(id="512")], {}
    scope = dict(order_id="512")
    if stage == "Tool result":
        old = dict(id="512", revision=3, eta="Tuesday", status="processing")
        newer = dict(id="512", revision=4, eta="Monday", status="shipped")
        return old, newer, [newer, old, dict(old, id="310", revision=8)], scope
    if stage in {"Draft", "Model input"}:
        rows = [dict(id="512", result="Dispatched on Monday", eta="Monday"),
                dict(id="310", result="Delivered", eta="Friday")]
        if stage == "Draft":
            return "Wednesday", "Monday", rows, scope
        return "", "Dispatched on Monday", rows, scope
    raise ValueError("No independent reproduction for this stage")


def probe(spec):
    faulty, expected, rows, scope = case(spec["stage"])
    return dict(corrects_fault=faulty != expected and apply(spec, faulty, rows, **scope) == expected,
                preserves_healthy=apply(spec, expected, rows, **scope) == expected,
                missing_evidence=apply(spec, faulty, [], **scope) == faulty)
