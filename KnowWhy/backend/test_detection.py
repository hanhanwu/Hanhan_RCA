from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from . import detection as pipeline
from .detection import runs


@pytest.mark.parametrize("invalid", [False, True])
def test_pipeline_order_and_validation(tmp_path, monkeypatch, invalid):
    # Avoid starting servers or billing DeepInfra. Force the first scenario to
    # finish after another one has already reached the judge.
    judged = Event()
    seen = []

    def capture(output, number):
        if number == 1:
            assert judged.wait(timeout=5)
        name = f"execution_{number:02}"
        case = pipeline.SCENARIOS[number - 1]
        turns = [
            {"turn_id": i + 1, "task": turn.prompt} for i, turn in enumerate(case.turns)
        ]
        if invalid and number == 1:
            turns[0]["expected_reply"] = "must never reach the judge"
        runs.write(
            output / "executions" / f"{name}.json",
            {"execution_id": name, "turns": turns},
        )
        return name, ["verified"] * len(turns)

    def evaluate(output, name, turns, model, key):
        seen.append(name)
        judged.set()
        return []

    monkeypatch.setattr(
        pipeline,
        "ProcessPoolExecutor",
        lambda **kwargs: ThreadPoolExecutor(max_workers=4),
    )
    monkeypatch.setattr(pipeline, "capture_one", capture)
    monkeypatch.setattr(pipeline, "evaluate", evaluate)
    monkeypatch.setattr(pipeline.judge, "settings", lambda: ("test", "test"))
    root = runs.create(tmp_path)
    if invalid:
        with pytest.raises(ValueError, match="Evaluation field"):
            pipeline.pipeline(root, lambda message: None)
        assert "execution_01" not in seen
        assert not runs.read(root / runs.DETECTION / "manifest.json")["complete"]
    else:
        pipeline.pipeline(root, lambda message: None)
        from rca.detection.run import load

        records = load(root / runs.CAPTURE)
        assert list(records) == sorted(seen)
        assert len(records) == len(pipeline.SCENARIOS)
        assert seen[0] != "execution_01"
        assert runs.read(root / runs.DETECTION / "manifest.json")["complete"]


@pytest.mark.parametrize("reply", ["corrected", "regression"])
def test_deployed_reply_is_evidence_not_a_fixture_constant(reply):
    from types import SimpleNamespace

    observed = SimpleNamespace(
        final_response=[reply],
        timeline=[
            dict(name="retail.message_reviewed", attributes=dict(draft=reply, passed=True)),
            dict(name="retail.messages_emitted", attributes=dict(messages=[reply])),
        ],
    )
    pipeline.verify_response(observed, "execution_05")
    observed.final_response = ["untraced"]
    with pytest.raises(ValueError, match="Inconsistent response trace"):
        pipeline.verify_response(observed, "execution_05")


def test_deployed_capture_checks_recorded_faults(tmp_path, monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace

    output = tmp_path / runs.CAPTURE
    output.mkdir()
    runs.write(tmp_path / "baseline-programs.json", [{}])
    runs.write(tmp_path / "baseline-faults.json", {"execution_01": ["missing"]})
    monkeypatch.setattr(pipeline, "SCENARIOS", [SimpleNamespace(name="test", turns=[])])

    @contextmanager
    def server(*args, **kwargs):
        yield None, None

    monkeypatch.setattr(pipeline, "capture_server", server)
    with pytest.raises(ValueError, match="Fault injection mismatch"):
        pipeline.capture_one(output, 1)
