import json
import re
from html import escape
from struct import unpack

import pytest

from .paths import MODEL_TRIALS
from .narrative import CACHE, Brief, original, validate, workflow
from .visual import OUT, LABEL, build, tone


def test_published_pages():
    pages = set(OUT.glob("*.html"))
    assert OUT/"index.html" in pages
    for path in pages:
        name = path.stem
        html = (OUT/f"{name}.html").read_text()
        for href in re.findall(r'href="([^"]+)"', html):
            assert (OUT/href.split("#")[0]).is_file()
        png = (OUT/f"{name}.png").read_bytes()
        assert png.startswith(b"\x89PNG")
        width, height = unpack(">II", png[16:24])
        assert width == 1240 and height >= 600


@pytest.mark.skipif(not (MODEL_TRIALS.exists() and CACHE.exists() and CACHE.with_name("report-index.json").exists()), reason="Local report data absent")
def test_visual_reports():
    reports = json.loads(MODEL_TRIALS.read_text())
    pages = dict(build())
    assert set(pages) == set(reports) | {"index"}
    for name, html in pages.items():
        assert html == (OUT/f"{name}.html").read_text()
        if name == "index":
            continue
        r = reports[name]
        assert html.count("<h2>") == 5
        assert "Next action" not in html
        assert re.findall(r"<dt>(.*?)</dt>", html) == [
            "Recommended solution", "Remaining uncertainty", "Next experiment"]
        assert len(set(re.findall(r"<dd>(.+?)</dd>", html, re.S))) == 3
        assert html.count('class="hyp"') == len(r["conclusions"])
        for c in r["conclusions"]:
            assert escape(c["hypothesis"]) in html
            decision = r["investigations"][c["id"]]
            assert decision["decision"] in html
            assert (escape(decision["reason"]) in html) == (not decision["trials"])
            assert escape(decision["next_investigation"]) not in html
            assert "Evidence ·" not in html and "Next —" not in html
            assert c["status"].replace("Supported at component level", "Component supported") in html
        if r["gap"]:
            assert "No trials" in html and " change\"" not in html
        flow = html.split('class="flow"')[1].split("</div>")[0]
        for steps in [original(name, r, *workflow(name))] + [t["steps"] for t in r["trials"][1:]]:
            for role in LABEL:
                if role in steps:
                    node, value = steps[role]
                    assert f'title="{LABEL[role]} · {node}"' in flow
                    assert value in flow
        assert flow.count(' change"') == sum(len(t["changes"]) for t in r["trials"])
    assert pages["wrong_draft"].count("One test for H1 and H2") == 2
    for name in ("wrong_draft", "review_recovery"):
        for label in ("Copy lookup date", "Verify draft date", "Copy and verify date"):
            assert f"<b>{label}</b>" in pages[name]
    for html in pages.values():
        assert "Ground + Check" not in html
        assert "Blue outline · intervention" not in html


@pytest.mark.skipif(not MODEL_TRIALS.exists(), reason="Local model trials absent")
def test_avoid_false_certainty():
    reports = json.loads(MODEL_TRIALS.read_text())
    for name in ["uncaptured_handoff", "empty_payload", "missing_reference", "conflicting_references"]:
        r = reports[name]
        steps = original(name, r, *workflow(name))
        assert tone("Review 1", steps, r) == ""
        assert tone("Draft 1", steps, r) == ""
    r = reports["wrong_draft"]
    check = next(t for t in r["trials"] if t["changes"] == ["Check"])
    assert tone("Draft 1", check["steps"], r) == "bad"
    assert tone("Review 1", check["steps"], r) == "good"
    assert tone("Review 1", r["original"], r) == "bad"


def test_report_contract():
    data = dict(nodes=[dict(id="n3")], original={"Delivery": ["n3", "Monday"]},
                trials=[dict(id="simulation", success=False)],
                hypotheses=[dict(id="h7", status="Unresolved", tested=[])])
    brief = Brief(heading="Order", observation="Monday", question="Why?", cause="Unknown",
                  recommended_solution="Check source", remaining_uncertainty="Which source?",
                  next_experiment="Compare dates.", evidence=["n3"], outcomes={"simulation": False},
                  captions=[dict(id="h7", focus="Delivery", label="Old estimate", check="Check date",
                                 status="Unresolved", tested=[])])
    assert validate(brief, data) == brief
    for update in [dict(next_experiment=brief.recommended_solution), dict(evidence=["n4"]), dict(outcomes={"simulation": True}),
                   dict(captions=[]), dict(captions=brief.captions*2)]:
        with pytest.raises(ValueError):
            validate(brief.model_copy(update=update), data)
    for update in [dict(id="h2"), dict(focus="Missing"), dict(tested=["Ground"]),
                   dict(status="Supported at component level")]:
        bad = brief.captions[0].model_copy(update=update)
        with pytest.raises(ValueError):
            validate(brief.model_copy(update={"captions": [bad]}), data)


def test_new_incident_and_offline_replay(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from .narrative import generate_brief
    path = tmp_path / "report-responses.jsonl"
    data = dict(original={"Delivery": ["n1", "Tuesday"]}, nodes=[dict(id="n1")],
                trials=[], hypotheses=[])
    brief = Brief(heading="Tuesday", observation="The lookup returned Tuesday.",
                  question="What is known?", cause="No error found.", recommended_solution="Keep this test.",
                  remaining_uncertainty="Other dates unknown.", next_experiment="Try another date.",
                  evidence=["n1"], captions=[], outcomes={})
    client = Mock(model="test")
    client.complete.return_value = {"choices": [{"message": {"content": brief.model_dump_json()}}]}
    report = {"case": "new"}
    assert generate_brief(client, report, data, path) == brief
    assert generate_brief(None, report, data, path) == brief
    client.complete.assert_called_once()
    with pytest.raises(ValueError, match="No validated report"):
        generate_brief(None, report, dict(data, outcome="changed"), path)
    monkeypatch.setattr("corrective_action.narrative.PROMPT", "Updated report instructions")
    with pytest.raises(ValueError, match="No validated report"):
        generate_brief(None, report, data, path)
