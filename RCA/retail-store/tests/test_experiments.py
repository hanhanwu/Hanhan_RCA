import json

import pytest

from rca.experiments.actions import operation
from rca.experiments.capture import write
from rca.experiments.evaluate import check_replay, matches_order
from rca.experiments.intervention import Intervention
from rca.experiments.propose import request_for
from rca.experiments.report import align, cell, merge


def test_localization_reason_and_ground_truth_never_reach_generator():
    case = dict(requests=["How much is shipping?"], expected="private answer",
                scenario="private name", injected_fault="private cause",
                suspects=[dict(location="E1", reason="private answer")],
                events={"E1": dict(stage="Policy retrieval", path="private path",
                                   value={"documents": [{"text": "Observed fee"}]})})
    payload = json.dumps(request_for(case, "E1"))
    assert "private" not in payload
    assert "Observed fee" in payload


@pytest.mark.parametrize("stage, source", [
    ("Policy retrieval", "published_policy"),
    ("Model input", "original_payload"),
    ("Exposed memory", "stored_channel"),
    ("Tool error", "customer_orders"),
    ("Draft", "eval"),
])
def test_privileged_or_unknown_operations_rejected(stage, source):
    with pytest.raises(ValueError):
        Intervention().configure(dict(stage=stage, source=source))


def test_no_private_policy_fallback():
    fix = Intervention()
    fix.configure(operation("Policy retrieval", "latest_policy"))
    old = dict(source="shipping.md", text="Standard shipping costs $21.50")
    assert fix.policies([old]) == [old]
    assert fix.policies([]) == []
    a = dict(old, effective_date="2020-01-01")
    b = dict(source="new.md", text="Standard shipping costs $15.00", effective_date="2021-01-01")
    assert fix.policies([b, a]) == [b]


def test_memory_needs_acknowledgement():
    fix = Intervention()
    fix.configure(operation("Memory retrieval", "ack_version"))
    assert fix.retrieve("sms", "old") == ("sms", "old")
    fix.acknowledge("email", "latest")
    assert fix.retrieve("sms", "old") == ("email", "latest")
    fix.configure(operation("Exposed memory", "ack_channel"))
    assert fix.expose("sms") == "email"
    assert fix.history[-1]["before"] == "sms"


def test_dropped_payload_requires_matching_public_record():
    fix = Intervention()
    fix.configure(operation("Model input", "order_context"))
    fix.calls["call"] = "412"
    messages = [{"role": "assistant", "content": None},
                {"role": "tool", "tool_call_id": "call", "content": ""}]
    fix.orders = {"999": "Tuesday"}
    assert fix.encode(messages)[1]["content"] == ""
    fix.orders["412"] = "Saturday"
    assert fix.encode(messages)[1]["content"] == "Order 412, expected Saturday."


def test_follow_up_order_is_scoped_to_customer_input():
    fix = Intervention()
    fix.generate("Where is order 9876?", [], {})
    fix.configure(operation("Tool request", "order_intent"))
    call = {"id": "request", "function": {"name": "check_order_status", "arguments": '{"order_id":"1111"}'}}
    fix.generate("Has it changed?", ["Order 1111"], {"tool_calls": [call]})
    assert json.loads(call["function"]["arguments"]) == {"order_id": "9876"}
    assert fix.history[-1]["before"] == "1111"


def test_replay_requires_same_injection_and_recorded_action(tmp_path):
    original = tmp_path / "original"
    attempt = tmp_path / "attempt_1"
    original.mkdir()
    attempt.mkdir()
    spec = operation("Tool error", "deadline_8")
    write(attempt / "correction.json", spec)
    baseline = dict(unchanged=True, fault_events=["slow_lookup"], operations=[])
    write(original / "audit.json", baseline)
    for bad in [baseline, dict(baseline, operations=[spec], fault_events=[]),
                dict(baseline, operations=[spec], unchanged=False),
                dict(baseline, operations=[dict(spec, source="deadline_12")])]:
        write(attempt / "audit.json", bad)
        with pytest.raises(ValueError):
            check_replay(attempt)
    write(attempt / "audit.json", dict(baseline, operations=[spec]))
    check_replay(attempt)


def test_alignment_handles_new_reviews_and_tool_recovery():
    def rows(stages):
        return align({f"E{i}": dict(path=f"turns[0].timeline[{i}]", stage=stage, value="<x>")
                      for i, stage in enumerate(stages)})
    first = rows(["Tool error", "Draft", "Review", "Reply"])
    later = rows(["Tool result", "Draft", "Review", "Draft", "Review", "Reply"])
    order = list(first)
    merge(order, later)
    assert order == list(later)
    target = order[2]
    col = later, target, "Reject <draft>", {"errors": {"E2": ["Rejected"]}}, None
    html = cell(col, target)
    assert 'class="bad change"' in html and "&lt;draft&gt;" in html and "&lt;x&gt;" in html
    assert 'class="na"' in cell(None, target)


def test_nested_evaluation_labels_rejected_before_model_call():
    case = dict(requests=["Question"], events={"E1": dict(
        stage="Draft", value='{"expected_reply": "hidden"}')})
    with pytest.raises(ValueError, match="Evaluation field"):
        request_for(case, "E1")


def test_no_arbitrary_parameters_reach_operation():
    spec = operation("Draft", "tool_payload")
    with pytest.raises(TypeError):
        Intervention().configure(dict(spec, replacement="privileged data"))


def test_order_evidence_cannot_be_used_for_another_order():
    fix = Intervention()
    fix.configure(operation("Draft", "tool_payload"))
    draft = {"content": "Unknown"}
    assert fix.generate("Where is order 400?", ["Order 401, expected Sunday."], draft) == draft
    assert draft["content"] == "Unknown"


@pytest.mark.parametrize("text, valid", [
    ("Order 1234, expected Thursday.", True),
    ("Order 1234 (lamp): shipped, expected Thursday.", True),
    ("Order 12345, expected Thursday.", False),
    ("Order 1234, expected Friday.", False),
    ("Order 1234 unavailable. Order 9876, expected Thursday.", False),
])
def test_order_validation_matches_id_and_date_in_same_record(text, valid):
    assert matches_order(text, "1234", "Thursday") is valid


def test_catalog_selection_preserves_fault_and_uses_as_of_date(monkeypatch):
    from datetime import date
    from domains import knowledge

    terms = {"shipping"}
    monkeypatch.setattr(knowledge, "POLICY_TOPICS", {
        "versions/shipping_v1.md": terms, "versions/shipping_v2.md": terms})
    catalog = knowledge.policy_documents(terms)
    assert [d["effective_date"] for d in catalog] == ["2025-01-01", "2026-01-01"]
    assert "$8.95" in catalog[0]["text"] and "$6.95" in catalog[1]["text"]
    first = catalog[:1]
    fix = Intervention()
    assert fix.policies(first, candidates=catalog) == first
    fix.configure(operation("Policy retrieval", "latest_policy"))
    assert fix.policies(first, candidates=catalog, as_of=date(2025, 12, 31)) == first
    future = dict(catalog[1], effective_date="2027-01-01", text="Future terms")
    unrelated = dict(catalog[1], effective_date="2026-10-01", topic="returns")
    alternatives = [future, catalog[1], unrelated, catalog[0]]
    assert fix.policies(first, candidates=alternatives, as_of=date(2026, 12, 26)) == [catalog[1]]
    assert first == catalog[:1] and "$8.95" in first[0]["text"]
    assert fix.history[-1]["before"] == first


def test_catalog_selection_is_independent_of_price_and_filename():
    from datetime import date

    old = dict(source="z.md", topic="shipping", effective_date="2020-05-02", text="$1")
    current = dict(source="a.md", topic="shipping", effective_date="2022-06-06", text="$42")
    fix = Intervention()
    fix.configure(operation("Policy retrieval", "latest_policy"))
    assert fix.policies([old], candidates=[current, old], as_of=date(2022, 6, 6)) == [current]
    assert fix.policies([old], candidates=[old], as_of=date(2019, 1, 1)) == []


def test_order_revision_requires_same_owner_target_and_strictly_newer_data():
    from dataclasses import replace
    from domains.orders.service import SAMPLE_ORDERS

    lookup = replace(SAMPLE_ORDERS["1234"], revision=8, expected_delivery="Tuesday")
    listed = replace(lookup, revision=9, expected_delivery="Monday")
    fix = Intervention()
    assert fix.reconcile_order("1234", lookup, listed) == listed
    for invalid in (None, replace(listed, revision=None), replace(listed, revision=7),
                    replace(listed, revision=8), replace(listed, customer_id="someone_else"),
                    replace(listed, id="other")):
        assert fix.reconcile_order("1234", lookup, invalid) == lookup
    assert fix.reconcile_order("5678", lookup, listed) == lookup


def test_follow_up_uses_prior_result_for_same_order():
    from tests.step4_rca import follow_up_reply

    prior = ["Order 72 expected Tuesday.", "Order 88 expected Friday."]
    assert follow_up_reply("Order 72 expected Tuesday.", prior) == "No, order 72 is still expected Tuesday."
    assert follow_up_reply("Order 72 expected Monday.", prior) == "Yes, order 72 is now expected Monday."
    assert "couldn't confirm" in follow_up_reply("Order 72 expected Tuesday.", prior[1:])


def test_prevent_wrong_draft_even_when_review_would_recover():
    fix = Intervention()
    fix.configure(operation("Draft", "tool_payload"))
    result = fix.generate("Where is order 77?", ["Order 77 expected Monday."],
                          {"content": "Your order is expected Sunday."})
    assert result["content"] == "Your order is expected Monday."
    assert "Sunday" in fix.history[0]["before"]


def test_policy_input_repair_keeps_original_retrieval_visible():
    from datetime import date
    old = dict(source="v1", topic="shipping", effective_date="2020-01-01", text="old rate")
    new = dict(source="v2", topic="shipping", effective_date="2021-01-01", text="new rate")
    fix = Intervention()
    fix.configure(operation("Model input", "policy_input"))
    assert fix.policies([old], candidates=[old, new], as_of=date(2022, 1, 1)) == [old]
    message = dict(role="tool", content=json.dumps(dict(tool="store-policies", result="old rate")))
    updated = fix.encode([message])[0]
    assert "new rate" in updated["content"]
    assert "old rate" in fix.history[-1]["before"]


def test_policy_candidates_do_not_supply_the_unselected_price_to_generator():
    event = dict(stage="Policy retrieval", value={
        "documents": [{"source": "v1", "text": "Old rate"}],
        "candidates": [{"source": "v1", "effective_date": "2025-01-01"},
                       {"source": "v2", "effective_date": "2026-01-01"}]})
    request = request_for(dict(events={"E1": event}, requests=["How much is shipping?"],
                               expected="hidden rate"), "E1")
    assert "hidden rate" not in json.dumps(request)
    assert "v2" in json.dumps(request)
    assert "choices" not in request and "latest_policy" not in json.dumps(request)
