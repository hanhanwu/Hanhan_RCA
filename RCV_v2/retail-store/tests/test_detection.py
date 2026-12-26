import json

import pytest

from rca.detection import judge, run
from rca.detection.checks import detect


def turn(number, *rows):
    return dict(turn_id=number, task="Where is order 1234?", final_response=["Thursday"],
                timeline=[dict(name=n, attributes=a) for n, a in rows])


def test_isolation(tmp_path):
    run.save(tmp_path / "ground_truth.json", {"secret": "excluded"})
    run.save(tmp_path / "manifest.json", dict(schema_version=4, complete=True,
             executions=[dict(file="executions/execution_01.json", turns=1)]))
    (tmp_path / "executions").mkdir()
    path = tmp_path / "executions/execution_01.json"
    t = turn(1, ("retail.memory_read", {"customer_id": "private", "key": "channel"}))
    run.save(path, dict(execution_id=path.stem, turns=[t]))
    data = judge.evidence(run.load(tmp_path)[path.stem])
    assert "private" not in str(data) and "excluded" not in str(data)
    t["timeline"][0]["attributes"]["nested"] = json.dumps({"expected_reply": "hidden"})
    run.save(path, dict(execution_id=path.stem, turns=[t]))
    with pytest.raises(ValueError, match="Evaluation field"):
        run.load(tmp_path)


def test_judge_contract():
    turns = [turn(1), turn(2)]
    data = judge.evidence(turns)
    result = {"turns": [dict(turn_id=i+1, judgments=[
        dict(criterion=c, status="pass", reason="Verified.", evidence=[f"turns[{i}].task"])
        for c in judge.CRITERIA]) for i in range(2)]}
    assert judge.validate(json.dumps(result), turns, data) == result["turns"]
    for bad in ("turns[1].task", "turns[0].timeline[99]", "ground_truth.json"):
        result["turns"][0]["judgments"][0]["evidence"] = [bad]
        with pytest.raises(ValueError, match="Invalid evidence"):
            judge.validate(json.dumps(result), turns, data)


def test_checks():
    common = dict(customer_id="a", key="channel")
    call = dict(tool_name="check_order_status", tool_call_id="abc", arguments={"order_id": "5678"})
    first = turn(1, ("retail.memory_write", dict(**common, value="sms", version="2",
                                                commit_status="acknowledged")))
    second = turn(2, ("retail.memory_read", dict(**common, value="email", version="1")),
                  ("tool.called", call), ("tool.result", dict(**call, result="Friday")),
                  ("retail.message_reviewed", dict(draft="Friday", passed=False)),
                  ("retail.message_reviewed", dict(draft="Thursday", passed=True)),
                  ("retail.messages_emitted", dict(messages=["Thursday"])))
    second["timeline"].append(dict(name="retail.llm.completion",
                                   tool_messages=[dict(tool_call_id="abc", content="")]))
    checks = detect([first, second])[1]["checks"]
    assert {c["check"] for c in checks if c["status"] == "fail"} == {
        "order_id_consistency", "memory_consistency", "response_eta", "draft_review", "model_tool_payload"}
    assert any(c["check"] == "draft_correction" and c["status"] == "pass" for c in checks)
    assert checks[0]["evidence"] == ["turns[0].timeline[0]", "turns[1].timeline[0]"]


@pytest.mark.parametrize("task,status", [("Where is order 1234?", "no_need"),
                                         ("How much is shipping?", "not_applicable")])
def test_policy_status_with_empty_retrieval(task, status):
    turns = [turn(1, ("retail.policy_retrieval", {"documents": []}))]
    turns[0]["task"] = task
    data = judge.evidence(turns)
    items = [dict(criterion=c, status=status if c == "policy_compliance" else "pass",
                  reason="Test verdict", evidence=["turns[0].task"]) for c in judge.CRITERIA]
    result = {"turns": [dict(turn_id=1, judgments=items)]}
    wire = json.dumps(result).replace('"not_applicable"', '"missing_policy"')
    assert judge.validate(wire, turns, data) == result["turns"]
    if status == "not_applicable":
        with pytest.raises(ValueError, match="missing_policy"):
            judge.validate(json.dumps(result), turns, data)
    result = json.loads(wire)
    items = result["turns"][0]["judgments"]
    next(j for j in items if j["criterion"] == "recovery")["status"] = "no_need"
    with pytest.raises(ValueError, match="reserved"):
        judge.validate(json.dumps(result), turns, data)
