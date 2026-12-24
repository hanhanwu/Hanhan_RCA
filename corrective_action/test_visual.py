import json
import re
from html import escape
from struct import unpack

import pytest

from .paths import MODEL_TRIALS
from .visual import OUT, LABEL, build, original, tone


def test_published_pages():
    from .briefs import BRIEFS
    for name in [*BRIEFS, "index"]:
        html = (OUT/f"{name}.html").read_text()
        for href in re.findall(r'href="([^"]+)"', html):
            assert (OUT/href.split("#")[0]).is_file()
        png = (OUT/f"{name}.png").read_bytes()
        assert png.startswith(b"\x89PNG")
        width, height = unpack(">II", png[16:24])
        assert width == 1240 and height >= 600


@pytest.mark.skipif(not MODEL_TRIALS.exists(), reason="Local model trials absent")
def test_visual_reports():
    reports = json.loads(MODEL_TRIALS.read_text())
    pages = dict(build())
    assert set(pages) == set(reports) | {"index"}
    for name, html in pages.items():
        assert html == (OUT/f"{name}.html").read_text()
        if name == "index":
            continue
        r = reports[name]
        assert html.count("<h2>") == 3
        assert html.count('class="hyp"') == len(r["conclusions"])
        for c in r["conclusions"]:
            assert escape(c["hypothesis"]) in html
            assert c["status"].replace("Supported at component level", "Component supported") in html
        if r["gap"]:
            assert "No trials" in html and " change\"" not in html
        flow = html.split('class="flow"')[1].split("</div>")[0]
        for steps in [original(name, r)] + [t["steps"] for t in r["trials"][1:]]:
            for role in LABEL:
                if role in steps:
                    node, value = steps[role]
                    assert f'title="{LABEL[role]} · {node}"' in flow
                    assert value in flow
        assert flow.count(' change"') == sum(len(t["changes"]) for t in r["trials"])
    assert pages["wrong_draft"].count("Ground · shared") == 2


@pytest.mark.skipif(not MODEL_TRIALS.exists(), reason="Local model trials absent")
def test_avoid_false_certainty():
    reports = json.loads(MODEL_TRIALS.read_text())
    for name in ["uncaptured_handoff", "empty_payload", "missing_reference", "conflicting_references"]:
        r = reports[name]
        steps = original(name, r)
        assert tone("Review 1", steps, r) == ""
        assert tone("Draft 1", steps, r) == ""
    r = reports["wrong_draft"]
    check = next(t for t in r["trials"] if t["changes"] == ["Check"])
    assert tone("Draft 1", check["steps"], r) == "bad"
    assert tone("Review 1", check["steps"], r) == "good"
    assert tone("Review 1", r["original"], r) == "bad"
