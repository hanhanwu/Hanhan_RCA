from copy import deepcopy

import pytest

from rca import localize, metrics, runs
from rca.trace_compare import METHOD, benchmark, rank


def trace(*pairs, task="Where is order 42?"):
    events = {f"E{i}": dict(stage=stage, value=value, path=f"turns[0].timeline[{i}]")
              for i, (stage, value) in enumerate(pairs, 1)}
    return dict(events=events, requests=[task], actual="")


def lookup(order="42", cid="a", day="Monday", content="Monday", draft="Monday"):
    return trace(("Request", {"content": "Where is order 42?"}),
                 ("Tool request", dict(tool_name="lookup", tool_call_id=cid, arguments=dict(order_id=order))),
                 ("Tool result", dict(tool_call_id=cid, result=f"Order {order} expected {day}. Record revision 1.")),
                 ("Model input", dict(tool_messages=[dict(tool_call_id=cid, content=content)])),
                 ("Draft", draft), ("Review", dict(passed=True)), ("Reply", dict(messages=[draft])))


def test_internal_propagation_and_control():
    assert rank(lookup()) == []
    case = lookup(content="", draft="No estimate")
    result = rank(case)
    assert [s["location"] for s in result] == ["E4", "E5", "E6"]
    assert result[0]["score"] == 1.
    for s in result:
        assert s["location"] in s["evidence"] and set(s["evidence"]) <= case["events"].keys()
    assert rank(dict(case, expected="secret", failed=False, findings=[{"status": "pass"}])) == result
    assert rank(lookup(draft="Friday"))[0]["location"] == "E5"


def test_corrected_draft_is_not_ranked():
    case = lookup()
    case["events"]["E5"]["value"] = "Friday"
    case["events"]["E6"]["value"]["passed"] = False
    case["events"].pop("E7")
    for i, (stage, value) in enumerate([("Draft", "Monday"), ("Review", dict(passed=True)),
                                        ("Reply", dict(messages=["Monday"]))], 7):
        case["events"][f"E{i}"] = dict(stage=stage, value=value, path=f"turns[0].timeline[{i}]")
    assert rank(case) == []


def test_history_is_optional_and_matches_state_and_task():
    success = lookup(cid="old")
    current = lookup(cid="new")
    assert not rank(current, [success])
    del current["events"]["E4"]
    assert not rank(current)
    result = rank(current, [success])
    assert result[0]["location"] == "E3" and "handoff" in result[0]["reason"]
    assert not rank(current, [dict(success, requests=["Cancel order 42"])])
    different = deepcopy(success)
    different["events"]["E9"] = dict(stage="Open orders", value={"value": []}, path="turns[0].timeline[9]")
    assert not rank(current, [different])


def test_follow_up_and_entity_ambiguity():
    case = lookup(order="73")
    assert rank(case)[0]["location"] == "E2"
    for row in case["events"].values():
        row["path"] = row["path"].replace("turns[0]", "turns[1]")
    case["events"] = {"E0": dict(path="turns[0].timeline[0]", stage="Request", value={}), **case["events"]}
    case["requests"].append("What happened to that order?")
    assert rank(case)[0]["location"] == "E2"
    case["requests"][0] = "Compare order 42 and order 73"
    assert not rank(case)


def test_policy_revision_and_execution_errors():
    policy = dict(documents=[dict(effective_date="2025-01-01", source="old")], as_of="2026-01-01",
                  candidates=[dict(effective_date="2027-01-01")])
    assert not rank(trace(("Policy retrieval", policy)))
    policy["candidates"].append(dict(effective_date="2025-12-01"))
    assert rank(trace(("Policy retrieval", policy)))[0]["location"] == "E1"
    case = lookup()
    case["events"]["E1"].update(stage="Open orders", value={"value": ["Order 42. Record revision 2."]})
    assert rank(case)[0]["location"] == "E3"
    case["events"]["E3"].update(stage="Tool error", value={"tool_call_id": "a", "error_details": "Timeout"})
    assert rank(case)[0]["reason"] == "Timeout"
    del case["events"]["E3"]
    assert rank(case)[0]["location"] == "E2"


@pytest.mark.parametrize("stale,first", [(True, "E2"), (False, "E3")])
def test_memory_stage(stale, first):
    current = dict(version=2, value="sms")
    old = dict(version=1, value="email")
    case = trace(("Memory storage", current), ("Memory retrieval", old if stale else current),
                 ("Exposed memory", dict(old, key="channel", scope="customer")))
    for row in case["events"].values():
        row["path"] = "turns[0].timeline[0]"
    assert rank(case)[0]["location"] == first


def test_benchmark_labels_do_not_change_rankings(tmp_path, monkeypatch):
    monkeypatch.setattr("rca.trace_compare.run.load", lambda _: {"execution_01": []})
    monkeypatch.setattr(localize, "observations", lambda _: lookup(draft="Friday"))
    outputs = []
    for expected in ("", "Monday"):
        root = runs.create(tmp_path)
        source = root / runs.CAPTURE
        source.mkdir()
        runs.write(source / "ground_truth.json", {"execution_01": {"turns": [{"expected_reply": expected}]}})
        out = benchmark(root)
        assert "Model 2 · Trace comparison" in (out / "report.html").read_text()
        assert runs.read(out / "metrics.json")["summary"]["api_calls"] == 0
        outputs.append(runs.read(out / "execution_01.json"))
        with pytest.raises(ValueError):
            benchmark(root, [source / "ground_truth.json"])
    assert outputs[0]["failed"] != outputs[1]["failed"]
    assert outputs[0]["suspects"] == outputs[1]["suspects"]


def test_first_attempt_requires_independent_results(tmp_path):
    root = runs.create(tmp_path)
    case = dict(lookup(), failed=True, expected="Tuesday", suspects=[dict(location="E5")])
    for method in (METHOD, runs.LLM):
        folder = root / runs.LOCALIZATION / method
        folder.mkdir(parents=True)
        runs.write(folder / "manifest.json", dict(complete=True, executions=["x"]))
        runs.write(folder / "x.json", case)
    attempt = root / runs.EXPERIMENTS / runs.LLM / "x" / "attempt_1"
    attempt.mkdir(parents=True)
    runs.write(attempt / "proposal.json", dict(location="E5"))
    runs.write(attempt / "result.json", dict(outcome="passed"))
    assert metrics.compare(root, METHOD)["top1_pass_rate"] is None
    own = root / runs.EXPERIMENTS / METHOD / "x" / "attempt_1"
    own.mkdir(parents=True)
    runs.write(own / "proposal.json", dict(location="E5"))
    runs.write(own / "result.json", dict(outcome="recovered"))
    assert metrics.compare(root, METHOD)["top1_pass_rate"] == 0
    assert metrics.compare(root, runs.LLM)["top1_pass_rate"] == 1
