"""Refresh the Step 4 section of PLAN_V1.md from the exported scenario files."""
import json
from pathlib import Path
from textwrap import indent

ROOT = Path(__file__).resolve().parent
PLAN = ROOT.parent / "CONTEXT/PLAN_V1.md"
SCENARIOS = ("baseline", "wrong_order", "wrong_backend_result", "wrong_draft", "review_recovery",
             "missing_reference", "conflicting_references", "uncaptured_handoff", "empty_payload")


def section():
    docs = [json.loads((ROOT / "demo" / f"{name}-ranking.json").read_text()) for name in SCENARIOS]
    total = sum(len(doc["rankings"]) for doc in docs)
    lines = ["<details>", f"<summary><strong>Step 4 results — {len(docs)} scenarios · "
             f"{total} hypotheses</strong></summary>", "",
             "[Compare DeepSeek with the earlier local review](../root_cause_inference/RANKING_COMPARISON.md)", "",
             "Diagnostic priority sets the investigation order across all roles in a scenario. "
             "Unresolved and rejected alternatives remain unnumbered.", "",
             "| Scenario | Interactive | Image | Ranking data |", "| --- | --- | --- | --- |"]
    for name, doc in zip(SCENARIOS, docs):
        if doc["scenario"] != name:
            raise ValueError(f"Scenario mismatch for {name}")
        path = "../root_cause_inference/demo/" + name
        lines.append(f"| {name} | [Open]({path}.html) | [Preview]({path}.png) | [JSON]({path}-ranking.json) |")
    return indent("\n".join(lines + ["", "</details>"]), "   ")


if __name__ == "__main__":
    text = PLAN.read_text()
    start = text.index("\n\n", text.index("4. ✅ **[Rank alternatives")) + 2
    end = text.index("### Layer 4", start)
    PLAN.write_text(text[:start] + section() + "\n\n" + text[end:])
