import json

import pytest

from rca.experiments import decision, propose, report


@pytest.fixture
def case(monkeypatch):
    events = {f"E{i}": dict(stage=stage, path=f"turns[0].timeline[{i}]", value="observed")
              for i, stage in enumerate(["Policy retrieval", "Model input", "Review", "Draft"], 1)}
    suspects = [dict(rank=i, location=f"E{i}", reason="hidden reason") for i in range(1, 4)]
    operations = ["policy_search", "policy_input", "require_version"]

    def observe(folder):
        data = dict(events=events, passed=False)
        if folder.name != "original":
            rank = int(folder.name[-1])
            data.update(passed=(folder / "won").exists(),
                        correction=dict(location=f"E{rank}", source=operations[rank-1]))
        return data

    monkeypatch.setattr(decision, "observations", observe)
    monkeypatch.setattr(decision.judge, "settings", lambda: ("model", "key"))
    return dict(requests=["Shipping cost?"], events=events, suspects=suspects, expected="hidden answer")


def test_success_summary_and_cache(case, tmp_path, monkeypatch):
    calls = []

    def summarize(data, *args):
        calls.append(data)
        assert "hidden" not in json.dumps(data)
        return dict(root_cause="Old <version>", solution="Check dates.")

    monkeypatch.setattr(decision, "summarize", summarize)
    for rank in (1, 3):
        folder = tmp_path / f"attempt_{rank}"
        folder.mkdir()
        (folder / "won").touch()
        decision.write(folder / "correction.json", dict(proposal=f"Fix {rank}", reason="Check <date>"))
    result = decision.decide(tmp_path, case)
    assert result["winning_attempts"] == ["I1A1", "I1A3"]
    assert decision.decide(tmp_path, case) == result and len(calls) == 1
    label, html = report.outcome(result, ["1", "3"], case, 1, tmp_path)
    assert label == "Attempts 1 and 3 passed"
    assert html.count("<li>") == 3 and "&lt;version&gt;" in html
    assert html.index("Fix 1") < html.index("Fix 3") < html.index("Root cause")
    assert html.count("<details><summary>Reason</summary>") == 2 and "&lt;date&gt;" in html
    assert not (tmp_path / "iteration_02").exists()


def test_relocalize_all_history(case, tmp_path, monkeypatch):
    calls = []

    def complete(data, *args):
        calls.append(data)
        ids = ["E1", "E3", "E4"] if len(calls) > 1 else ["E1", "E2", "E3"]
        return json.dumps(dict(suspects=[dict(location=e, reason="check", evidence=[e, "I1A2:E3"])
                                         for e in ids]))

    monkeypatch.setattr(decision.localize, "_completion", complete)
    result = decision.decide(tmp_path, case)
    assert len(calls) == 2
    assert result["candidates"]["E1"] == ["latest_policy"]
    assert [s["rank"] for s in result["suspects"]] == [1, 2, 3]
    assert not list((tmp_path / "iteration_02").glob("attempt_*"))
    next_case = decision.iteration_source(tmp_path, case, 2)
    request = propose.request_for(next_case, "E1")
    assert "hidden" not in json.dumps(request)
    assert list(request["choices"]) == ["latest_policy"]
    history, rankings = decision.history(tmp_path, case, 2)
    assert len(rankings) == 2 and len(history["attempts"]) == 6
    assert "I2A3" in history["attempts"] and "I1A1" in history["attempts"]


def test_controls_incomplete_and_exhausted(case, tmp_path):
    for n in (0, 2):
        assert decision.decide(tmp_path, dict(case, suspects=case["suspects"][:n])) is None
    del case["events"]["E4"]
    result = decision.decide(tmp_path, case)
    assert result["status"] == "exhausted"
    assert decision.iteration_source(tmp_path, case, 2) is None


def test_inline_reason():
    assert report.proposal_html({"proposal": "Check dates."}) == "Check dates."
    html = report.proposal_html({"proposal": "Check dates, since versions differ."})
    assert html.startswith("Check dates<details>") and "since versions differ." in html
