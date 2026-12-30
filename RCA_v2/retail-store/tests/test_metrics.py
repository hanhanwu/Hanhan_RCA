import sys
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import litellm
import pytest

from rca import localize, metrics, runs
from rca.detection import run, judge, checks


def response(**usage):
    return SimpleNamespace(usage=SimpleNamespace(model_dump=lambda: usage))


def test_cost_priority_and_missing_values(monkeypatch):
    monkeypatch.setenv("RCA_PRICES_USD_PER_MILLION", '{"m":{"input":2,"output":4}}')
    tokens = dict(prompt_tokens=100, completion_tokens=20)
    assert metrics.charge(tokens, "m") == (0.00028, "configured")
    assert metrics.charge(dict(tokens, cost_usd=0), "m") == (0, "cost_usd")
    assert metrics.charge(dict(tokens, estimated_cost=0.01), "other") == (0.01, "estimated_cost")
    assert metrics.charge(tokens, "other")[0] is None
    assert metrics.charge({}, "m")[0] is None


def test_failed_call_and_resume(tmp_path, monkeypatch):
    step = runs.create(tmp_path) / runs.DETECTION
    step.mkdir()

    def fail(**kwargs):
        raise TimeoutError

    monkeypatch.setattr(litellm, "completion", fail)
    with pytest.raises(TimeoutError), metrics.measure(step, "execution_01", "judge"):
        metrics.completion(model="m")
    monkeypatch.setattr(litellm, "completion", lambda **kw: response(cost_usd=0.01))
    with metrics.measure(step, "execution_01", "judge"):
        metrics.completion(model="m")
    row = runs.read(step / "metrics.json")["executions"]["execution_01"]
    assert row["api_calls"] == 2 and row["cost_usd"] is None
    assert row["operations"][0]["status"] == "interrupted"


def test_parallel_attempts(tmp_path):
    out = runs.create(tmp_path) / runs.EXPERIMENTS / runs.LLM
    out.mkdir(parents=True)

    @metrics.experiment(lambda path: path)
    def capture(path):
        metrics.fixture(dict(model_calls=2, input_tokens=3, output_tokens=1))

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(capture, [out / "execution_02" / f"attempt_{i}" for i in (1, 2, 3)] * 3))
    row = runs.read(out / "metrics.json")["executions"]["execution_02"]
    assert row["fixture_calls"] == 18 and row["cost_usd"] == 0 and row["api_calls"] == 0
    assert row["attempts"]["attempt_2"]["input_tokens"] == 9


def test_run_comparison(tmp_path, monkeypatch):
    root = runs.create(tmp_path)
    source = root / runs.CAPTURE
    source.mkdir()
    runs.write(source / "manifest.json", {"complete": True})
    records = {f"execution_{i}": [dict(task="order", final_response=[str(i)], timeline=[], turn_id=1)]
               for i in range(4)}
    runs.write(source / "ground_truth.json", {k: dict(turns=[dict(expected_reply="0")]) for k in records})
    monkeypatch.setattr(run, "load", lambda path: records)
    monkeypatch.setattr(judge, "settings", lambda: ("m", "private"))
    monkeypatch.setattr(checks, "detect", lambda turns: [])
    monkeypatch.setattr(litellm, "completion", lambda **kw: response(
        prompt_tokens=1, completion_tokens=2, estimated_cost=kw["price"]))

    def detect(turns, model, key, usage):
        metrics.completion(model=model, price=9 if turns[0]["final_response"] == ["0"] else 1)
        return []

    def analyze(data, model, key):
        metrics.completion(model=model, price=2)
        return [] if data["actual"] == "3" else [dict(location="E1", rank=1)]

    monkeypatch.setattr(judge, "judge", detect)
    monkeypatch.setattr(localize, "analyze", analyze)
    monkeypatch.setattr(localize, "prepare", lambda turns, expected: dict(
        expected=expected, actual=turns[0]["final_response"][0], events={"E1": {"stage": "Draft"}}))
    clock = iter(range(100))
    monkeypatch.setattr(metrics, "perf_counter", lambda: next(clock))
    monkeypatch.setattr(sys, "argv", ["detect", str(root)])
    run.main()
    monkeypatch.setattr(sys, "argv", ["localize", str(root / runs.DETECTION / "manifest.json")])
    localize.main()
    assert runs.latest(runs.LOCALIZATION + "/" + runs.LLM, tmp_path) == root / runs.LOCALIZATION / runs.LLM
    assert metrics.compare(root, runs.LLM)["top1_pass_rate"] is None
    out = root / runs.EXPERIMENTS / runs.LLM
    for name, outcome in (("execution_1", "passed"), ("execution_2", "recovered")):
        path = out / name / "attempt_1"
        path.mkdir(parents=True)
        with metrics.measure(out, name, "attempt_1/test"):
            runs.write(path / "proposal.json", dict(location="E1"))
            runs.write(path / "result.json", dict(outcome=outcome))
            metrics.completion(model="m", price=50)
    result = runs.read(root / "metrics.json")["comparison"][runs.LLM]
    assert result == dict(failed_executions=3, top1_passes=1, top1_pass_rate=1/3,
                          top3_passes=1, top3_pass_rate=1/3, avg_cost_usd=2, avg_latency_seconds=3)
    assert "private" not in (root / "metrics.json").read_text()
    with pytest.raises(ValueError):
        localize.main()
    fresh = runs.reuse(root)
    assert (fresh / runs.CAPTURE).exists() and not (fresh / runs.DETECTION).exists()


def test_resume_capture_keeps_verified_scenarios(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from rca import run as capture

    step = runs.create(tmp_path) / runs.CAPTURE
    cases = capture.SCENARIOS[:2]
    monkeypatch.setattr(capture, "SCENARIOS", cases)
    monkeypatch.setattr(capture, "capture_server", lambda *a, **kw: nullcontext((None, None)))
    monkeypatch.setattr(capture, "verify_turn", lambda *a: None)
    monkeypatch.setattr(capture, "turn_spans", lambda *a, **kw: [
        dict(context=dict(span_id="1", trace_id="a"), name="test", events=[])])
    responses = iter([cases[0].turns[0].reply, None, cases[1].turns[0].reply])

    def send(*args, **kwargs):
        text = next(responses)
        if text is None:
            raise TimeoutError
        return "session", [dict(kind="message", source="ai_agent", data=dict(message=text))]

    monkeypatch.setattr(capture, "send_turn", send)
    with pytest.raises(TimeoutError):
        capture.capture(step)
    capture.capture(step, resume=True)
    assert runs.read(step / "manifest.json")["complete"]
    rows = runs.read(step / "metrics.json")["executions"]
    assert len(rows["execution_01"]["operations"]) == 1
    assert [op["status"] for op in rows["execution_02"]["operations"]] == ["interrupted", "complete"]
    with pytest.raises(ValueError):
        capture.capture(step, resume=True)


def test_initial_ranks_count_once_and_pending_results_stay_unknown(tmp_path):
    root = runs.create(tmp_path)
    src = root / runs.LOCALIZATION / runs.LLM
    src.mkdir(parents=True)
    outcomes = {"a": ["passed", "failed", "passed"], "b": ["failed", "passed"],
                "c": ["recovered", "failed", "passed"], "d": ["failed"], "e": []}
    runs.write(src / "manifest.json", dict(complete=True, executions=list(outcomes)))
    trials = root / runs.EXPERIMENTS / runs.LLM
    for name, row in outcomes.items():
        suspects = [dict(location=f"E{i}", rank=i) for i in range(1, len(row)+1)]
        runs.write(src / f"{name}.json", dict(failed=True, suspects=suspects))
        for suspect, outcome in zip(suspects, row):
            folder = trials / name / f"attempt_{suspect['rank']}"
            folder.mkdir(parents=True)
            runs.write(folder / "proposal.json", suspect)
            if (name, suspect["rank"]) != ("c", 3):
                runs.write(folder / "result.json", dict(outcome=outcome))
    later = trials / "d" / "iteration_02" / "attempt_1"
    later.mkdir(parents=True)
    runs.write(later / "result.json", dict(outcome="passed"))
    partial = metrics.compare(root, runs.LLM)
    assert partial["top1_pass_rate"] == 1/5 and partial["top3_pass_rate"] is None
    last = trials / "c" / "attempt_3"
    runs.write(last / "result.json", dict(outcome="passed"))
    final = metrics.compare(root, runs.LLM)
    assert final["top1_pass_rate"] == 1/5 and final["top3_pass_rate"] == 3/5
    runs.write(last / "proposal.json", dict(location="E1"))
    with pytest.raises(ValueError, match="Attempt 3 changed location"):
        metrics.compare(root, runs.LLM)
