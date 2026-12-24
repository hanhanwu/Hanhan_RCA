"""Compare a historical snapshot with the published model export, after inference."""
from collections import Counter
import json
from .causal_graph import indexed
from .ranking_report import ROOT, SCENARIOS


def priority(row):
    return str(row["rank"]) if row["rank"] else row["decision"]


def compare():
    old = indexed(ROOT / "layer3-step4.jsonl")
    table = ["| Case | Prior order | DeepSeek order | Changed priority or decision |",
             "| --- | --- | --- | --- |"]
    details, counts = [], Counter()
    for name in SCENARIOS:
        doc = json.loads((ROOT / "demo" / f"{name}-ranking.json").read_text())
        previous = old.pop(doc["case"])["rankings"]
        current = doc["rankings"]
        def order(rows):
            return " → ".join(r["hypothesis_id"].upper() for r in rows if r["rank"]) or "—"
        before = {r["hypothesis_id"]: r for r in previous}
        changes = []
        rows = []
        for r in current:
            key = r["hypothesis_id"]
            prior = before.pop(key)
            if prior["hypothesis"] != r["hypothesis"]:
                raise ValueError("Hypothesis text changed")
            counts["total"] += 1
            counts[r["decision"]] += 1
            if priority(prior) != priority(r):
                changes.append(key.upper())
            counts["confidence"] += prior["confidence"] != r["confidence"]
            rows.append(f"| {key.upper()} | {priority(prior)} | {priority(r)} | "
                        f"{prior['confidence']} → {r['confidence']} | {r['hypothesis']} |")
        if before:
            raise ValueError("Missing hypotheses")
        counts["changed"] += len(changes)
        table.append(f"| [{name}](demo/{name}.html) | {order(previous)} | {order(current)} | "
                     f"{', '.join(changes) or '—'} |")
        if rows:
            details.append(f"## {name}\n\n[Reasons and cited observations](demo/{name}-ranking.json)\n\n"
                           "| ID | Prior | DeepSeek | Confidence | Hypothesis |\n"
                           "| --- | --- | --- | --- | --- |\n" + "\n".join(rows))
    if old:
        raise ValueError("Missing cases")
    return "\n\n".join(["# Hypothesis ranking comparison",
        "The earlier local review is used only for comparison. Arrows show investigation order within a case. "
        "An empty order means no hypothesis received a numeric priority. The baseline had no hypotheses.",
        f"DeepSeek changed the priority or decision for {counts['changed']} of {counts['total']} hypotheses. "
        f"Confidence changed for {counts['confidence']}. The model ranked {counts['retained']}, left "
        f"{counts['unresolved']} unresolved and rejected {counts['rejected']}. "
        "These are differences in judgment. Agreement alone cannot establish accuracy.",
        "\n".join(table),
        "## Reading the results",
        "The earlier assessment and DeepSeek prioritize the same starting points for the three failed cases. "
        "The wrong-order case warrants review. DeepSeek placed H2 second with low confidence, even though "
        "the model request, tool request and dispatch all show 5678. Those observations do not show a substitution. "
        "For an uncaptured handoff, missing input evidence cannot establish either delivery or loss. "
        "The tables preserve the original model decisions, including these uncertainties.", *details]) + "\n"


if __name__ == "__main__":
    (ROOT / "RANKING_COMPARISON.md").write_text(compare())
