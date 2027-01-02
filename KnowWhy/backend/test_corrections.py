from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from . import corrections as step
from .corrections import runs


def test_frozen_proposal(tmp_path):
    proposal = tmp_path / "proposal.json"
    runs.write(proposal, {"proposal": "first"})
    meta = {"frozen": {}}
    step.freeze(tmp_path, meta, [proposal])
    runs.write(proposal, {"proposal": "changed"})
    with pytest.raises(ValueError, match="frozen"):
        step.freeze(tmp_path, meta, [proposal])


@pytest.mark.parametrize("fail_audit", [True, False])
def test_parallel_replays_wait_for_checks(tmp_path, monkeypatch, fail_audit):
    root = tmp_path / "execution_02"
    paths = [root / f"attempt_{i}" for i in (1, 2)]
    for path in paths:
        path.mkdir(parents=True)
    jobs = [(path, 2, {"program": True}, 0) for path in paths]
    requests = [(path / "proposal.json", {}) for path in paths]
    source = {"expected": "good"}
    meta = {"iteration": 1, "frozen": {}, "retry": None}
    monkeypatch.setattr(step, "plans", lambda *_: [(2, source, requests)])
    monkeypatch.setattr(
        step, "ProcessPoolExecutor", lambda **kw: ThreadPoolExecutor(max_workers=4)
    )
    monkeypatch.setattr(step.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(step.capture, "jobs", lambda *args, **kwargs: iter(jobs))
    monkeypatch.setattr(
        step.propose, "propose", lambda item, *_: runs.write(item[0], item[1])
    )

    def compile_program(path, *_):
        assert len(runs.read(tmp_path / "manifest.json")["frozen"]) == 2
        runs.write(path.parent / "correction.json", {"program": True})

    monkeypatch.setattr(step, "compile_one", compile_program)
    overlap = Barrier(2, timeout=5)
    control = Event()
    audited = set()
    assessed = set()
    scored = []

    def replay(job):
        folder = job[0]
        if folder in paths:
            overlap.wait()
            runs.write(
                folder / "workflow.json",
                {"actual": "good" if folder == paths[0] else "bad"},
            )
        elif folder.name == "regression":
            control.set()

    def audit(path, *_):
        if path.parent == paths[0]:
            assert control.wait(timeout=5)
        if fail_audit and path.parent.name == "regression":
            raise ValueError("control audit failed")
        audited.add(path.parent)

    def score(path, *_):
        assert path in audited
        if path in paths:
            assert path in assessed
            assert root / "original" in scored
        if path == paths[0]:
            assert path / "regression" in audited
        scored.append(path)

    monkeypatch.setattr(step.capture, "replay", replay)
    monkeypatch.setattr(step.audit, "audit", audit)
    monkeypatch.setattr(step.fidelity, "assess", lambda path, *_: assessed.add(path))
    monkeypatch.setattr(step.report, "column", score)

    def run():
        step.execute(tmp_path, meta, "model", "test", lambda *args, **kwargs: None)

    if fail_audit:
        with pytest.raises(ValueError, match="control audit failed"):
            run()
        assert paths[0] not in scored
    else:
        run()
        assert scored[0] == root / "original"
        assert sorted(scored[1:]) == paths
        assert paths[1] / "regression" not in audited


def test_retry_only_targets_selected_scenario(tmp_path, monkeypatch):
    out = tmp_path / "out"
    for name in ("execution_02", "execution_03"):
        runs.write(
            tmp_path / (name + ".json"), {"suspects": [{"location": "a", "rank": 1}]}
        )
    monkeypatch.setattr(runs, "rankings", lambda _: tmp_path)
    monkeypatch.setattr(step, "history", lambda *_: ({}, []))
    monkeypatch.setattr(step, "iteration_source", lambda root, source, i: source)
    monkeypatch.setattr(step.propose, "request_for", lambda *_: {})
    meta = {
        "protocol": step.PROTOCOL,
        "iteration": 2,
        "scope": "all",
        "retry": "execution_03",
    }
    groups = list(step.plans(out, meta))
    assert [n for n, _, _ in groups] == [3]
    assert not (out / "execution_02").exists()
