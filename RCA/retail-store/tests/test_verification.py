from datetime import date

import pytest

from rca import runs
from rca.experiments.agent import digest
from rca.verification import run
from rca.verification.probes import probe
from rca.verification.program import apply
from tests.test_candidates import attempt


def specification(stage, relation, selector, fields):
    return dict(stage=stage, program=dict(read=[relation], select=selector, when="different",
                                          emit=fields.split()))


@pytest.mark.parametrize("spec", [
    specification("Policy retrieval", "catalog", "newest", "document citation"),
    specification("Exposed memory", "commits", "last", "value version citation"),
    specification("Memory retrieval", "commits", "last", "value version citation"),
    specification("Tool request", "requests", "last", "id"),
    specification("Tool result", "orders", "highest", "id status eta revision conflict"),
    specification("Model input", "results", "last", "result"),
    specification("Draft", "results", "last", "eta"),
])
def test_independent_program_checks(spec):
    before = digest(spec)
    assert all(probe(spec).values())
    assert digest(spec) == before


def test_wrong_relation_and_literals_blocked():
    with pytest.raises(ValueError):
        probe(specification("Tool request", "catalog", "newest", "document"))
    spec = specification("Tool request", "requests", "last", "id")
    spec["program"]["literal"] = "512"
    with pytest.raises(ValueError):
        probe(spec)


def test_no_matching_data_keeps_original():
    spec = specification("Policy retrieval", "catalog", "newest", "document")
    current = {"topic": "returns"}
    rows = [dict(document=dict(topic="shipping", effective_date="2022-01-01"))]
    assert apply(spec, current, rows, as_of=date(2026, 1, 1)) == current
    spec = specification("Draft", "results", "last", "eta")
    assert apply(spec, "original", [{"id": "12", "eta": "Friday"}], order_id="34") == "original"


def test_ineligible_attempt_never_replays(tmp_path):
    attempt(tmp_path, outcome="recovered")
    with pytest.raises(ValueError, match="passing"):
        run.verify(tmp_path, "execution_02/attempt_1")
    assert not (tmp_path / runs.VERIFICATION).exists()


@pytest.mark.parametrize("healthy", [True, False])
def test_verification_is_append_only_and_benchmark_only(tmp_path, monkeypatch, healthy):
    source = attempt(tmp_path)
    selected = "execution_02/attempt_1"
    runs.write(tmp_path / "manifest.json", {})
    fix = runs.read(source / "correction.json")
    spec = specification("Policy retrieval", "catalog", "newest", "document")
    fix.update(spec)
    runs.write(source / "correction.json", fix)
    runs.write(source / "audit.json", dict(fault_events=["wrong"], operations=[{"stage": fix["stage"]}]))
    monkeypatch.setattr(run, "check_replay", lambda path: None)
    monkeypatch.setattr(run, "jobs", lambda root, iteration: [(source, 2, fix, 0)])
    seen = []

    def replay(path, n, program, target, faults):
        seen.append((n, program))
        return {"workflow": healthy or n == 2}

    monkeypatch.setattr(run, "replay", replay)
    first = run.verify(tmp_path, selected)
    assert seen == [(2, spec), (1, spec)]
    assert runs.read(first / "program.json") == spec
    meta = runs.read(first / "manifest.json")
    assert meta["program_digest"] == digest(spec)
    assert meta["status"] == ("benchmark_passed" if healthy else "needs_review")
    assert not meta["release_eligible"]
    assert first != run.verify(tmp_path, selected)
    assert runs.read(first / "manifest.json") == meta


@pytest.mark.parametrize("faults,after,expected", [
    (["wrong"], "512", True),
    (["wrong"], "310", False),
    ([], "512", False),
    ([], "310", True),
])
def test_replay_requires_real_change_only_on_injected_run(tmp_path, faults, after, expected, monkeypatch):
    spec = specification("Tool request", "requests", "last", "id")
    op = dict(stage="Tool request", relation="requests", source="query", before="310", after=after)
    runs.write(tmp_path / "audit.json", dict(operations=[op], unchanged=True, fault_events=faults))
    runs.write(tmp_path / "workflow.json", dict(actual="same", expected="same"))
    runs.write(tmp_path / "execution.json", dict(turns=[{}]))
    monkeypatch.setattr(run, "detect", lambda turns: [])
    assert run.score(tmp_path, spec, faults)["intervention"] is expected
