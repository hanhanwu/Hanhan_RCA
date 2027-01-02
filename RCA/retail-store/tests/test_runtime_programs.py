from dataclasses import replace
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from domains.orders.service import Order
from rca import runs
from rca.verification import runtime
from rca.verification.react import requested, result_row
from state_evidence import Snapshot
from tests.test_verification import specification

POLICY = specification("Policy retrieval", "catalog", "newest", "document citation")
LOOKUP = specification("Tool result", "orders", "highest", "id status eta revision conflict")
READ = specification("Memory retrieval", "commits", "last", "value version citation")
EXPOSE = specification("Exposed memory", "commits", "last", "value version citation")


def test_duplicate_and_conflicting_versions():
    assert len(runtime.Runtime([LOOKUP, LOOKUP]).programs) == 1
    conflict = dict(LOOKUP, program=dict(LOOKUP["program"], when="older"))
    with pytest.raises(ValueError, match="Conflicting"):
        runtime.Runtime([LOOKUP, conflict])


def test_no_unreleased_program_in_prod(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "RELEASE", tmp_path / "absent.json")
    monkeypatch.setattr(runtime, "active", runtime.Runtime())
    path = tmp_path / "programs.json"
    runs.write(path, [POLICY])
    runtime.configure(path, "sandbox")
    assert "Policy retrieval" in runtime.active.programs
    for role in ("prod", None):
        with pytest.raises(ValueError, match="sandbox"):
            runtime.configure(path, role)
        assert not runtime.active.programs


def test_policy_scope_and_noop():
    plain = {"source": "unversioned"}
    old = dict(topic="returns", effective_date="2025-01-01")
    current = dict(topic="returns", effective_date="2025-03-01")
    future = dict(topic="returns", effective_date="2027-03-01")
    other = dict(topic="shipping", effective_date="2025-04-01")
    docs = [plain, old, current, future, other]
    today = date(2026, 1, 1)
    assert runtime.Runtime().policies(docs, docs, today) is docs
    assert runtime.Runtime([POLICY]).policies([plain, old], docs, today) == [plain, current]


@pytest.mark.parametrize("spec", [READ, EXPOSE])
def test_only_same_customer_key_and_persisted_write(spec):
    active = runtime.Runtime([spec])
    saved, old = Snapshot("sms", "2"), Snapshot("email", "1")
    active.acknowledge("customer", "channel", saved)
    assert active.memory(spec["stage"], "customer", "channel", saved, old) == saved
    for customer, key, stored in [
        ("other", "channel", saved), ("customer", "other", saved),
        ("customer", "channel", Snapshot("sms", "3")),
    ]:
        assert active.memory(spec["stage"], customer, key, stored, old) == old


async def test_approved_order_only_and_latest_revision():
    original = Order("22", "c", "item", "shipped", "Tuesday", 42, revision=2)
    recent = replace(original, expected_delivery="Thursday", revision=3)
    service = AsyncMock()
    service.list_for_customer.return_value = [
        replace(original, customer_id="other", revision=9),
        replace(original, id="other", revision=8), recent,
    ]
    args = (service, "c", "22", original)
    assert await runtime.Runtime().reconcile(*args) is original
    service.list_for_customer.assert_not_called()
    assert await runtime.Runtime([LOOKUP]).reconcile(*args) == recent
    service.list_for_customer.return_value = [replace(original, revision=1)]
    assert await runtime.Runtime([LOOKUP]).reconcile(*args) == original


def test_order_resolution_requires_unambiguous_customer_input():
    assert requested(["Where is order 567?", "Where is order #643?"]) == "643"
    assert requested(["Where is order 567?", "What about that order?"]) == "567"
    assert requested(["Where is order 567?", "What about the other one?"]) is None
    assert requested(["Order 567 and 643"]) is None
    assert requested(["Order 567 and order 643"]) is None
    assert requested([]) is None


def test_ignore_failed_and_unrelated_tool_messages():
    part = SimpleNamespace(name="check_order_status", is_error=False,
                           content="Order 80 (lamp, $25.00): shipped, expected Monday.")
    assert result_row(part)["eta"] == "Monday"
    part.is_error = True
    assert result_row(part) is None
    part.is_error = False
    part.name = "another_tool"
    assert result_row(part) is None


def test_regression_classification():
    from rca.verification.application import compare
    failed = dict(reply=False, errors=["lookup"], faults=["bad"], adapter_used=False)
    passed = dict(failed, reply=True, errors=[])
    assert compare(failed, passed, True) == "repaired"
    assert compare(passed, passed, True) == "review"
    assert compare(failed, dict(passed, faults=[]), True) == "review"
    assert compare(failed, dict(passed, adapter_used=True), True) == "review"
    assert compare(failed, failed, False) == "existing_failure"
    assert compare(passed, failed, False) == "regression"
    assert compare(passed, passed, False) == "healthy"


def test_packaged_programs_cannot_be_overridden(tmp_path, monkeypatch):
    path = tmp_path / "programs.json"
    runs.write(path, [POLICY])
    monkeypatch.setattr(runtime, "RELEASE", path)
    monkeypatch.setattr(runtime, "active", runtime.Runtime())
    for role in ("prod", "sandbox"):
        runtime.configure(None, role)
        assert runtime.active.programs == {"Policy retrieval": POLICY}
        with pytest.raises(ValueError):
            runtime.configure(path, role)
    runtime.configure(None, None)
    assert not runtime.active.programs
