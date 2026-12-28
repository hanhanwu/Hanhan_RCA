import pytest

from rca.experiments.evaluate import verified_recovery


@pytest.fixture
def replay():
    def event(stage, **value):
        return dict(path="turns[0].timeline[0]", stage=stage, value=value)

    text = "Order 42 is shipped and expected Monday. Record revision 3."
    events = dict(
        E1=event("Open orders", value=["Order 42 (lamp): shipped, expected Monday. Record revision 3."]),
        E2=event("Tool request", tool_call_id="lookup", arguments={"order_id":"42"}),
        E3=event("Tool error", tool_call_id="lookup", timed_out=True, error_type="TimeoutError"),
        E4=event("Model input", tool_messages=[dict(tool_call_id="lookup", content=text)]))
    result = dict(errors={"E3": ["Execution error"]}, regression=True, unsupported=False, unverifiable=[])
    judgments = [dict(criterion=name, status="pass") for name in
                 ("intent_understanding", "response_correctness", "recovery")]
    checks = dict(judge=[dict(judgments=judgments)], deterministic=[dict(checks=[])])
    action = dict(stage="Tool error", relation="orders", before="Timeout", after=text,
                  evidence=dict(id="42", eta="Monday", status="shipped", revision=3))
    return result, events, checks, [action]


def test_verified_recovery_preserves_error(replay):
    assert verified_recovery(*replay) == dict(error="E3", source="E1", fallback="E4")
    assert replay[0]["errors"] == {"E3": ["Execution error"]}


@pytest.mark.parametrize("problem", ["control", "unverified", "extra_error", "same_event_error",
                                     "wrong_order", "wrong_call", "revision", "missing_fallback",
                                     "future", "no_recovery", "not_timeout", "wrong_source"])
def test_correct_reply_alone_is_insufficient(replay, problem):
    result, events, checks, actions = replay
    if problem == "control":
        result["regression"] = False
    elif problem == "unverified":
        result["unverifiable"].append("unknown")
    elif problem == "extra_error":
        result["errors"]["E4"] = ["Bad input"]
    elif problem == "same_event_error":
        checks["deterministic"][0]["checks"].append(dict(check="memory", status="fail"))
    elif problem == "wrong_order":
        events["E2"]["value"]["arguments"]["order_id"] = "43"
    elif problem == "wrong_call":
        events["E4"]["value"]["tool_messages"][0]["tool_call_id"] = "different"
    elif problem == "revision":
        actions[0]["evidence"]["revision"] = 2
    elif problem == "missing_fallback":
        events["E4"]["value"]["tool_messages"] = []
    elif problem == "future":
        events["E5"] = events.pop("E1")
    elif problem == "no_recovery":
        checks["judge"][0]["judgments"].pop()
    elif problem == "not_timeout":
        events["E3"]["value"]["timed_out"] = False
    elif problem == "wrong_source":
        actions[0]["relation"] = "history"
    assert verified_recovery(*replay) is None
