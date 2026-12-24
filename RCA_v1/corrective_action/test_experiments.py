import json
import pytest
from .experiments import trials, removals, assess
from .paths import BUNDLE, DATA, HERE, MODEL_TRIALS, RANKINGS, RESPONSES, RULE_TRIALS
from .retail import generate, FIXTURE, investigate
from .report import render


def local_files(*files):
    return pytest.mark.skipif(any(not f.is_file() for f in files), reason="Local benchmark data absent")


@pytest.fixture
def draft():
    return json.loads((HERE / "tests/draft.json").read_text())


def ledger():
    return json.loads(RULE_TRIALS.read_text())


def test_independent_corrections(draft, monkeypatch):
    monkeypatch.setitem(FIXTURE, "observe", lambda _: draft)
    monkeypatch.setattr("corrective_action.retail.gap", lambda _: None)
    case = {"request": "Where is my order 1234?", "reference": {"references": [
        {"key": "order/1234/expected_delivery", "value": "Thursday"}]}}
    findings = [{"category": category, "finding_id": category}
                for category in ("generation", "verification")]
    ranks = [dict(hypothesis_id=role, finding_ids=[f["category"]], role=role, rank=i)
             for i, (role, f) in enumerate(zip(["origin", "safeguard"], findings), 1)]
    from .retail import propose
    data = investigate("sample", case, {"assessment": {"outcome": "failed"}, "findings": findings},
                       ranks, selected=propose(findings, ranks))
    control, ground, check, both = data["trials"]
    assert not control["success"]
    assert ground["first_change"] == "Draft 1" and ground["findings"] == []
    assert check["first_change"] == "Review 1" and check["findings"] == ["generation"]
    assert check["steps"]["Draft 2"][1] == "Thursday"
    assert both["criteria"]["Check"] == "untested"
    assert len(data["removals"]) == 2 and all(x["success_without"] for x in data["removals"])


def test_ablation():
    def run(changes):
        return {"Lookup": ["t1", "A" in changes], "Delivery": ["t2", "B" in changes]}

    def score(steps):
        return dict(success=all(v for _, v in steps.values()))

    records = trials("joint", "ABC", run([]), run, score)
    assert len(records) == 8
    assert [t["changes"] for t in records if t["success"]] == [["A", "B"], ["A", "B", "C"]]
    assert [d["status"] for d in records[1]["diff"]] == ["changed", "unchanged"]
    assert [d["status"] for d in records[2]["diff"]] == ["unchanged", "changed"]
    assert [x["success_without"] for x in removals(records)[-3:]] == [False, False, True]
    assert all(x["success_without"] is None for x in removals(records[-1:]))
    partial = trials("partial", "AC", run([]), run, score)
    assert len(partial) == 4 and not any(t["success"] for t in partial)


def test_invalid_evidence(draft):
    before = draft
    for bad in ({}, {**before, "Review 1": ["t6", "Reject"]}):
        records = trials("invalid", ["X"], before, lambda _: bad,
                         lambda steps: assess(steps, "1234", "Thursday"))
        assert len(records) == 1 and records[0]["success"] is None
    with pytest.raises(ValueError, match="Ambiguous"):
        FIXTURE["observe"]({"graph": {"nodes": [
            dict(event="tool.called", arguments={"order_id": "2"}, id="t1")] * 2}})


@local_files(RULE_TRIALS)
def test_report():
    reports = ledger()
    assert len(reports) == 9
    assert sum(len(r["trials"]) for r in reports.values()) == 10
    assert sum(bool(r["gap"]) for r in reports.values()) == 4
    assert all(not r["trials"] for r in reports.values() if r["gap"])
    assert "\n\n".join(render(reports)) + "\n" == (HERE / "RESULTS.md").read_text()


@local_files(RANKINGS, DATA / "cases.json", BUNDLE / "private/key.json", RULE_TRIALS)
def test_regenerate():
    saved, fresh = ledger(), generate()
    for docs in (saved, fresh):
        for r in docs.values():
            for t in r["trials"]:
                del t["seconds"]
    assert saved == fresh


@local_files(MODEL_TRIALS, RESPONSES, RULE_TRIALS)
def test_model_outputs():
    from .comparison import compare
    model = json.loads(MODEL_TRIALS.read_text())
    calls = list(map(json.loads, RESPONSES.read_text().splitlines()))
    assert "\n\n".join(compare(ledger(), model, calls)) + "\n" == (HERE / "COMPARISON.md").read_text()
    assert "\n\n".join(render(model)) + "\n" == (HERE / "MODEL_RESULTS.md").read_text()
    for r in model.values():
        stages = ["design", "design-review", "attribution"] if r["conclusions"] else ["design", "attribution"]
        assert [call["stage"] for call in r["calls"]] == stages
        assert r["investigations"].keys() == {c["id"] for c in r["conclusions"]}
        for item in r["investigations"].values():
            assert bool(item["trials"]) == (item["decision"] == "Tested")
            assert item["reason"] and item["next_investigation"] and item["nodes"]
        if r["gap"]:
            assert not r["trials"] and not r["proposals"]
            assert all(c["status"] != "Supported at component level" for c in r["conclusions"])
    assert not {"Check", "Ground"}.intersection(model["wrong_order"]["proposals"])
    assert "Check" not in model["wrong_backend_result"]["proposals"]
    assert model["review_recovery"]["trials"][1]["eliminated"] == ["generation"]


def test_model_rejects_bad_evidence():
    from .model import Analysis, Design, select, validate
    design = Design.model_validate(dict(decision="Test", combination="None", proposals=[
        dict(operation="Ground", purpose="underlying fix", hypotheses=["h1"], nodes=["missing"],
             action="Copy date", rationale="Date differs", prediction="Match", verification="Compare")]))
    with pytest.raises(ValueError, match="Unknown evidence"):
        select(design, {"graph": {"nodes": []}}, [])
    verdict = Analysis.model_validate(dict(summary="Test", next_check="Check", conclusions=[
        dict(id="h1", reason="Claim", status="Supported at component level", trials=["fabricated"])]))
    ranks = [dict(hypothesis_id="h1", hypothesis="Test", confidence="low")]
    with pytest.raises(ValueError, match="citation"):
        validate(verdict, ranks, {"trials": []})
    verdict.conclusions[0].trials.clear()
    assert validate(verdict, ranks, {"trials": []})[0]["status"] == "Unresolved"


@local_files(RANKINGS, DATA / "cases.json", BUNDLE / "private/key.json", MODEL_TRIALS, RESPONSES)
def test_model_replay(monkeypatch):
    from . import retail
    from .model import run
    monkeypatch.setattr(retail, "propose", lambda *_: pytest.fail("Rule fallback"))
    fresh = run(None, RESPONSES)
    saved = json.loads(MODEL_TRIALS.read_text())
    for docs in (fresh, saved):
        for report in docs.values():
            for trial in report["trials"]:
                del trial["seconds"]
    assert fresh == saved
