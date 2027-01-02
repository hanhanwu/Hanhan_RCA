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


def test_pack_and_verify_checkpoints(tmp_path):
    from rca import jsonl

    for folder in ("executions", "anomalies", "traces"):
        (tmp_path / folder).mkdir()
    name = "ref_00_00"
    turn = dict(raw_trace=f"traces/{name}_1.json", turn_id=1, trace_id="abc")
    execution = dict(execution_id=name, turns=[turn])
    runs.write(tmp_path / f"executions/{name}.json", execution)
    runs.write(tmp_path / f"anomalies/{name}.json", dict(execution_id=name, anomalies=[]))
    runs.write(tmp_path / turn["raw_trace"], ["first\nsecond", "☀"])
    with pytest.raises(ValueError, match="count"):
        reference.consolidate(tmp_path, [name], 2)
    files = reference.consolidate(tmp_path, [name], 1)
    assert list(jsonl.read(tmp_path / "executions.jsonl")) == [execution]
    assert list(jsonl.read(tmp_path / "traces.jsonl")) == [
        dict(**turn, execution_id=name, spans=runs.read(tmp_path / turn["raw_trace"]))]
    assert all(path.exists() for path in files)
    reference.cleanup(files)
    assert len(list(tmp_path.iterdir())) == 3


def test_failed_verification_preserves_destination(tmp_path):
    from rca import jsonl

    path = tmp_path / "data.jsonl"
    path.write_text("{}\n")
    source = iter([[{"id": 1}], [{"id": 2}]])
    with pytest.raises(ValueError, match="verification"):
        jsonl.write(path, lambda: next(source))
    assert path.read_text() == "{}\n"
    assert list(tmp_path.iterdir()) == [path]
