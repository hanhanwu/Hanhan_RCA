import json
from types import SimpleNamespace

import pytest

from rca import localize
from rca.experiments import decision, propose
from rca.experiments.actions import ACTIONS
from rca.experiments.translate import translate
from rca.model_input import messages_for


@pytest.mark.parametrize("private", [
    "ack_version", ACTIONS["latest_policy"], "def retrieve(self):", "stale_memory",
    {"scenario_name": "private"}, {"exception.stacktrace": "source"},
    '{"injected_fault": "x"}', {"source_code": "pass"},
])
def test_private_history_rejected(private):
    with pytest.raises(ValueError):
        messages_for("rank", {"history": [private]}, localization=True)


def test_outbound_calls(monkeypatch, tmp_path):
    import litellm

    sent = []

    def capture(**args):
        sent.append(args["messages"])
        payload = dict(action="Check the prior customer request", reason="Different IDs")
        return SimpleNamespace(usage=SimpleNamespace(model_dump=lambda: {}),
                               choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))])

    monkeypatch.setattr(litellm, "completion", capture)
    case = dict(events={"E1": dict(stage="Tool request", value="built-in:check_order_status")},
                suspects=[dict(location="E1", reason="confidential", evidence=["E1"])],
                requests=["delivery date?"], expected="confidential",
                findings=[dict(reason="Different IDs")], candidates={"E1": ["order_intent"]})
    path = tmp_path / "proposal.json"
    prior = dict(attempts={"I1A1": dict(passed=False, correction=dict(proposal="previous idea"))})
    propose.propose((path, propose.request_for(case, "E1", prior)), "model", "key")
    text = json.dumps(sent[0])
    assert "Different IDs" in text and "previous idea" in text and "order status lookup" in text
    assert all(word not in text for word in ("confidential", "choices", "check_order_status", *ACTIONS))
    assert "source" not in json.loads(path.read_text())
    with pytest.raises(ValueError):
        decision.summarize({"expected": "secret"}, "model", "key")
    with pytest.raises(ValueError):
        localize._completion({"attempts": {"prior": "ack_version"}}, "model", "key", localize.REVISIT)
    assert len(sent) == 1


def test_translator_declines_unknown_or_privileged_changes():
    assert translate("Tool error", "Use the open orders fallback") is None
    assert translate("Model input", "Use the original uncorrupted policy with the latest date") is None
    assert translate("Memory retrieval", "ack_version") is None
    assert translate("Draft", "No change") is None
    assert translate("Draft", "Do not use the tool result") is None
    assert translate("Review", "Reject a draft inconsistent with the tool result") == "tool_payload"
    assert translate("Tool request", "Use the order ID in the customer request") == "order_intent"


@pytest.mark.parametrize("field", ["expected", "code", "choices", "function", "action"])
def test_nested_private_fields_rejected(field):
    with pytest.raises(ValueError):
        messages_for("test", {"events": [{"value": json.dumps({field: "private"})}]})


def test_unsupported_replay_must_preserve_injection_and_have_no_actions(tmp_path):
    from rca.experiments.evaluate import check_replay

    original, attempt = tmp_path / "original", tmp_path / "attempt_1"
    original.mkdir()
    attempt.mkdir()
    audit = dict(unchanged=True, fault_events=["fault"], operations=[])
    decision.write(original / "audit.json", audit)
    decision.write(attempt / "correction.json", {"source": None})
    decision.write(attempt / "audit.json", audit)
    check_replay(attempt)
    for invalid in (dict(audit, fault_events=[]), dict(audit, operations=[{}])):
        decision.write(attempt / "audit.json", invalid)
        with pytest.raises(ValueError):
            check_replay(attempt)
