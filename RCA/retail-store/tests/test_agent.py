import json

import pytest

from rca.experiments import agent
from rca.experiments.query import project


def program(**changes):
    q = dict(read=["orders"], select="highest", when="different", emit=["eta"])
    return {**q, **changes}


@pytest.mark.parametrize("change", [
    {"read": ["fixture"]}, {"read": ["expected"]}, {"read": ["results", "orders"]},
    {"read": ["../../.env"]}, {"read": ["__class__"]}, {"emit": ["Thursday"]},
    {"emit": ["eta", "eval"]}, {"emit": ["eta"] * 100}, {"select": "open"},
    {"when": "always"}, {"stage": "Review"}, {"replace": "sms"}, {"source": "ack_version"},
    {"emit": [{"eta": "Friday"}]}, {"read": ["https://invalid"]}, {"when": "timeout"},
])
def test_reject_untrusted_programs(change):
    with pytest.raises(ValueError):
        project("Draft", program(**change), [dict(eta="Thursday")])


def test_projection_tracks_runtime_and_does_not_expose_other_fields():
    rows = [dict(eta="Tuesday", revision=1), dict(eta="Monday", revision=4, secret="private")]
    assert project("Draft", program(), rows) == dict(eta="Monday")
    rows[1]["eta"] = "Saturday"
    assert project("Draft", program(), rows) == dict(eta="Saturday")
    assert project("Draft", program(), []) == {}
    with pytest.raises(ValueError):
        agent.validate("Tool request", program())


def test_scope_and_guard():
    q = program(read=["commits"], select="last", emit=["value", "version"])
    with pytest.raises(ValueError):
        agent.validate("Tool request", q)
    q = program(when="older", emit=["status", "eta", "revision"])
    rows = [dict(status="shipped", eta="Friday", revision=2)]
    assert not project("Tool result", q, rows, revision=3)
    assert project("Tool result", q, rows, revision=1) == rows[0]
    q = program(when="timeout")
    assert not project("Tool error", q, rows)
    assert project("Tool error", q, rows, timeout=True) == {"eta": "Friday"}


def test_future_and_cross_turn_evidence_excluded():
    events = {f"E{i}": dict(stage=stage, path=f"turns[{turn}].timeline[{i}]", value=value)
              for i, (stage, turn, value) in enumerate([
                  ("Tool result", 0, {"result":"Order 1234"}), ("Open orders", 1, {}),
                  ("Draft", 1, {}), ("Memory write", 1, {})])}
    assert agent.capabilities(events, "E2") == ["history", "orders"]


def test_compile_retries_safely_and_freezes_proposal(tmp_path, monkeypatch):
    src = tmp_path / "step3_fault_localization" / "sample"
    src.mkdir(parents=True)
    agent.run.save(src/"execution_01.json", {"events": {
        "E1":dict(stage="Open orders",path="turns[0].timeline[0]"),
        "E2":dict(stage="Draft",path="turns[0].timeline[1]")}, "expected":"secret"})
    out = tmp_path / "step4_iterative_experiments" / "sample"
    out.mkdir(parents=True)
    agent.run.save(out/"manifest.json", {"source_run":tmp_path.name})
    folder = out/"execution_01"/"attempt_1"
    folder.mkdir(parents=True)
    path = folder/"proposal.json"
    agent.run.save(path, dict(stage="Draft", proposal="Use the loaded estimate.", location="E2",
                              reason="secret"))
    responses = iter([program(emit=["hardcoded"]), program(), {}, program(), dict(gap="")])

    def ask(prompt, data, *args):
        assert "secret" not in json.dumps(data)
        assert "hardcoded" not in json.dumps(data)
        return json.dumps(next(responses))

    monkeypatch.setattr(agent, "ask", ask)
    agent.compile_one(path, None, None)
    assert agent.read(folder/"correction.json")["program"] == program()
    attempts = agent.read(folder/"compilation.json")
    assert len(attempts) == 3
    assert attempts[1]["error"] == "Invalid review response"
    agent.run.save(path, dict(proposal="another idea"))
    with pytest.raises(ValueError):
        agent.compile_one(path, None, None)


@pytest.mark.parametrize("response", [None, [], {"gap": None}, {"gap": False}])
def test_invalid_review_is_retryable(monkeypatch, response):
    monkeypatch.setattr(agent, "ask", lambda *args: json.dumps(response))
    with pytest.raises(ValueError, match="Invalid review response"):
        agent.critique({"stage": "Draft", "proposal": "Check estimate"}, program(), None, None)


def test_no_effect_retries_without_passing_scores(tmp_path, monkeypatch):
    from rca.experiments import capture

    folder = tmp_path/"attempt_1"
    folder.mkdir()
    original = dict(program=program(), stage="Draft")
    for name, data in (("proposal", {"proposal":"Check estimate"}), ("correction", original),
                       ("compilation", [{"response":"first"}])):
        capture.write(folder/(name+".json"), data)
    calls = []

    def run(job):
        calls.append(job)
        ops = [dict(before="x", after="y")] if len(calls) > 1 else []
        capture.write(folder/"audit.json", dict(operations=ops))
        capture.write(folder/"workflow.json", dict(expected="secret"))

    def repair(path, model, key, *, retry):
        assert retry and path == folder/"proposal.json"
        capture.write(folder/"correction.json", dict(original, program=program(select="last")))

    monkeypatch.setattr(capture, "capture", run)
    monkeypatch.setattr(capture, "compile_one", repair)
    monkeypatch.setattr(capture.judge, "settings", lambda: ("model","key"))
    capture.replay((folder, 4, original, 0))
    assert len(calls) == 2 and calls[-1][2]["program"]["select"] == "last"
    assert (folder/"implementation_trials/1/audit.json").exists()
