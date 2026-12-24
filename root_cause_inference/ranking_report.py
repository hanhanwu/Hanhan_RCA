"""Refresh the Step 4 section of PLAN.md from the exported scenario files."""
import json
from html import escape
from pathlib import Path
from textwrap import indent

ROOT = Path(__file__).resolve().parent
PLAN = ROOT.parent / "CONTEXT/PLAN.md"
SCENARIOS = ("baseline", "wrong_order", "wrong_backend_result", "wrong_draft", "review_recovery",
             "missing_reference", "conflicting_references", "uncaptured_handoff", "empty_payload")


def bullets(lines):
    return "<ul>" + "".join(f"<li>{escape(line.replace(';', '.'))}</li>" for line in lines) + "</ul>"


def table(doc):
    rows = ["<table>", "<tr><th>Priority</th><th>Hypothesis</th><th>Role</th>"
            "<th>Evidence in workflow order</th><th>Ranking reasons</th></tr>"]
    for r in doc["rankings"]:
        label = f'#{r["rank"]}' if r["rank"] else r["decision"].capitalize()
        evidence = bullets(f'{e["node_id"]} · {e["direction"].capitalize()} — {e["observation"]}'
                           for e in r["evidence"])
        rows.extend(["<tr>", f'<td><strong>{label}</strong></td>',
                     f'<td><strong>{escape(r["hypothesis_id"].upper())}</strong> {escape(r["hypothesis"])}</td>',
                     f'<td>{escape(r["role"])}</td>', f"<td>{evidence}</td>",
                     f'<td>{bullets(r["reasons"])}</td>', "</tr>"])
    if not doc["rankings"]:
        rows.append('<tr><td colspan="5">Successful workflow. No findings or hypotheses to rank.</td></tr>')
    return "\n".join(rows + ["</table>"])


def section():
    docs = [json.loads((ROOT / "demo" / f"{name}-ranking.json").read_text()) for name in SCENARIOS]
    rows = [r for doc in docs for r in doc["rankings"]]
    lines = ["<details>", f"<summary><strong>Step 4 results — {len(docs)} scenarios · "
             f"{len(rows)} hypotheses</strong></summary>", "",
             "[Compare DeepSeek with the earlier local review](../root_cause_inference/RANKING_COMPARISON.md)", "",
             "Diagnostic priority sets the investigation order across all roles in a scenario. "
             "Unresolved and rejected alternatives remain unnumbered.", "",
             "| Scenario | Interactive | Image | Ranking data |", "| --- | --- | --- | --- |"]
    for name in SCENARIOS:
        path = "../root_cause_inference/demo/" + name
        lines.append(f"| {name} | [Open]({path}.html) | [Preview]({path}.png) | [JSON]({path}-ranking.json) |")
    for name, doc in zip(SCENARIOS, docs):
        if doc["scenario"] != name:
            raise ValueError("Scenario mismatch")
        lines.extend(["", "<details>", f"<summary><strong>{name} — Ranked hypotheses</strong></summary>",
                      "", table(doc), "", "</details>"])
    return indent("\n".join(lines + ["", "</details>"]), "   ")


if __name__ == "__main__":
    text = PLAN.read_text()
    start = text.index("\n\n", text.index("4. ✅ **[Rank alternatives")) + 2
    end = text.index("### Layer 4", start)
    PLAN.write_text(text[:start] + section() + "\n\n" + text[end:])
