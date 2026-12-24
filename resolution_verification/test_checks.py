import json
from collections import Counter
from copy import deepcopy

import pytest

from corrective_action.experiments import assess, trials
from corrective_action.paths import HERE, MODEL_TRIALS
from corrective_action.retail import FIXTURE, RULES
from .checks import FIX, MITIGATION, UNKNOWN, regression, resolve
from .run import RESULT, score


@pytest.fixture
def report():
    before = json.loads((HERE/"tests/draft.json").read_text())
    plans = {k: dict(version=1, target=RULES[k][2]) for k in ("Ground", "Check")}
    records = trials("test", plans, before,
                     lambda ops: FIXTURE["execute"]("order 1234", before, ops),
                     lambda path: assess(path, "1234", "Thursday"))
    for t in records:
        t["criteria"] = {k:"met" for k in t["changes"]}
    records[-1]["criteria"]["Check"] = "untested"
    return dict(case="test", original=before, proposals=plans, trials=records,
                order="1234", expected="Thursday", gap=None)


def test_credit_only_exercised_mechanisms(report):
    fix, catch, both = [resolve(report, t) for t in report["trials"][1:]]
    assert [fix["status"], catch["status"], both["status"]] == [FIX, MITIGATION, FIX]
    assert both["corrected"] == ["generation"]
    assert catch["remaining"] == ["generation"]


@pytest.mark.parametrize("fault", ["version", "error", "missing", "duplicate", "control"])
def test_invalid_trial(report, fault):
    t = report["trials"][1]
    if fault == "missing":
        del t["steps"]["Delivery"]
    elif fault == "duplicate":
        t["steps"]["Delivery"][0] = t["steps"]["Reply"][0]
    elif fault == "control":
        report["trials"][0]["success"] = True
    else:
        t[fault] = 2
    assert resolve(report, t)["status"] == UNKNOWN


def test_separate_regression(report):
    trial = report["trials"][1]
    before = trial["steps"]
    after = deepcopy(before)
    after["Draft 1"][1] = after["Reply"][1] = "Monday"
    assert regression(before, after, "1234", "Thursday")["status"] == "failed"
    assert resolve(report, trial)["status"] == FIX
    assert regression(after, after, "1234", "Thursday")["reason"] == "Existing failure remains"


def test_keep_untested_in_denominator():
    key = {"missing":dict(outcome="failed", faults=["generation"])}
    assert score({}, {}, key)["missing"] == dict(fixed=False, supported=False, mitigated=False)


@pytest.mark.skipif(not RESULT.exists(), reason="Local evidence absent")
def test_measured():
    ledger = json.loads(RESULT.read_text())
    rows = ledger["matrix"]
    assert len({(x["target"],tuple(x["changes"])) for x in rows}) == 55
    assert Counter(x["status"] for x in rows) == {"passed":35,"skipped":20}
    assert sum(x.get("source") == "new" for x in rows) == 27
    assert sum(x["fixed"] for x in ledger["scores"].values()) == 3
    reports = json.loads(MODEL_TRIALS.read_text())
    recovery = ledger["cases"][reports["review_recovery"]["case"]]
    assert any(r["status"] == "No added benefit" for r in recovery["resolutions"])


def test_requested_environment_and_coverage():
    from .experiment import execute, fixture_runs
    spec = dict(environment="agent", operations=["Ground"], inputs="different days",
                minimum_runs=2, vary=["day"], checks=["draft_day","reply_day"])
    plan = dict(spec=spec, next_experiment="Check varied days")
    assert execute(plan, {"fixture":fixture_runs})["status"] == "Pending"
    spec["environment"] = "fixture"
    result = execute(plan, {"fixture":fixture_runs})
    assert result["status"] == "Passed" and len(result["attempts"]) >= 2
    spec["minimum_runs"] = 10
    assert execute(plan, {"fixture":fixture_runs})["status"] == "Pending"
    spec["minimum_runs"] = 2
    spec["vary"] = ["format"]
    assert execute(plan, {"fixture":fixture_runs})["status"] == "Pending"


@pytest.mark.skipif(not RESULT.exists(), reason="Local evidence absent")
def test_visual_coverage():
    ledger = json.loads(RESULT.read_text())
    reports = json.loads(MODEL_TRIALS.read_text())
    visible = set()
    for name, report in reports.items():
        uid = report["case"]
        result = ledger["cases"][uid]
        html = (HERE/"reports"/(name+".html")).read_text().split('id="verification"')[1]
        assert html.count("data-check=") == len(result["checks"])
        assert result["experiment"]["status"] in html
        for i in result["checks"]:
            visible.add(i)
        for trial in result["resolutions"]:
            assert trial["id"] in html
            visible.update(i for i,r in enumerate(ledger["matrix"]) if r.get("source")==trial["id"])
    assert visible == set(range(len(ledger["matrix"])))


def test_followup_budget_and_repeat(report, monkeypatch):
    from . import investigate as loop
    choices = []
    def respond(client, path, uid, stage, prompt, schema, evidence):
        if stage == "findings":
            return schema(finding="Wrong draft", uncertainty="Unknown reason"), {"model":"test"}
        choices.append(len(evidence["history"]))
        return schema(operation="Ground", reason="Check new orders"), {}
    monkeypatch.setattr(loop,"request",respond)
    report["case"] = "test"
    exp = dict(plan=dict(next_experiment="Test",cause="Draft",uncertainty="Why"),status="Pending")
    resolutions = [resolve(report,t) for t in report["trials"][1:]]
    result = loop.investigate(None, report, exp, resolutions, [], 0)
    assert not choices and "budget" in result["stop"]
    result = loop.investigate(None, report, exp, resolutions, [], 3)
    assert choices == [0,1] and len(result["history"]) == 1
    assert result["selected"] == "test/Ground"
    assert result["history"][0]["status"] == "Passed"
    assert len(result["history"][0]["attempts"]) == 2
    failures = [dict(changes=r["changes"],status="failed") for r in resolutions]
    assert loop.investigate(None,report,exp,resolutions,failures,0)["selected"] is None


def test_visible_summary():
    for page in (HERE/"reports").glob("*.html"):
        if page.stem == "index":
            continue
        html = page.read_text().split('id="verification">')[1]
        visible, history = html.split('<details class="history">')
        assert "Next check" not in html
        assert "Final causal findings" in history.split("</details>")[-1]
        assert "data-check=" not in visible
        assert visible.count('class="flow verify"') <= 1
        assert "Simulation only" in visible or "Verified solution" not in visible
        if "Verified solution" in visible:
            assert visible.count('class="node') > 0
            assert "Successful mitigation" not in visible
