from collections import Counter

import pytest

from rca import reference, runs
from tests.reference_scenarios import cases, settings
from tests.test_trace_compare import lookup


def test_reference_design():
    counts = Counter()
    ids = set()
    for i in range(15):
        batch = settings(i)
        assert len(set(batch["days"])) == 2
        ids.update(batch["orders"])
        for case in cases(i):
            counts["recovered" if case.recovery else "failed" if case.origin else "healthy"] += 1
    assert counts == {"healthy": 75, "recovered": 75, "failed": 150}
    assert len(ids) == 30 and not ids.intersection({"1234", "5678"})


def test_origin_validation_independent_of_feature_extraction(monkeypatch):
    monkeypatch.setattr(reference.anomalies, "extract", lambda _: pytest.fail("label leakage"))
    case = next(c for c in cases(1) if c.family == "argument" and c.recovery)
    batch = settings(1)
    trace = lookup(order=batch["orders"][1])
    assert reference.origins(case, trace, batch) == ["E2"]
    with pytest.raises(ValueError, match="intervention"):
        reference.origins(case, lookup(order=batch["orders"][0]), batch)


def test_mismatched_reference_rejected(tmp_path):
    (tmp_path / "executions").mkdir()
    runs.write(tmp_path / "executions/ref_00_00.json", dict(execution_id="execution_01", turns=[]))
    with pytest.raises(ValueError, match="mismatch"):
        reference.finalize(tmp_path)
    assert not (tmp_path / "manifest.json").exists()
