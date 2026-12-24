"""Build a readable investigation and a machine-readable trial ledger."""
import json
from .paths import HERE, RULE_TRIALS, RUNS
from .retail import generate

def title(name):
    return name.replace("_", " ").capitalize()


def section(name, report):
    intro = report.get("gap") or report.get("decision") or " ".join(f["description"] for f in report["findings"])
    conclusion = report.get("summary")
    if not conclusion:
        conclusion = " ".join(
            f"{'+'.join(t['changes'])} first changed {t['first_change'] or 'no step'}. "
            f"Remaining findings include {', '.join(t['findings']) or 'none'}."
            for t in report["trials"][1:] if not t.get("error")
        ) or "Control only. No intervention was evaluated."
    plans, runs = report["proposals"], report["trials"]
    yield f"## {title(name)}"
    yield f"**{report['outcome'].capitalize()}** · {intro} [Inspect the original graph](../root_cause_inference/demo/{name}.json)"
    yield "### 1. What should change?"
    if not plans and not report.get("pending"):
        yield "Hold changes until the evidence gap is resolved." if report["gap"] else "Control only. No executable correction selected."
    for key, p in plans.items():
        ids = ", ".join(p["hypotheses"]).upper()
        yield f"**{key}** · {p['purpose']} · {ids}<br>\n{p['action']} **Prediction** · {p['prediction']}"
        if "rationale" in p:
            yield f"{p['rationale']} Evidence · {', '.join(p['nodes'])}. {p['verification']}"
    for p in report.get("pending", []):
        yield f"**Untested proposal** · {p['action']} {p['verification']} **Limit** · {p['limitation']}"
    if len(plans) > 1 and report.get("combination"):
        yield report["combination"]
    yield "### 2. What happened in the fixture?"
    if report["gap"]:
        yield "Testing blocked. " + report["gap"]
        yield "### 3. Which steps changed?"
        yield "No valid comparison. There is no evidence of improvement or deterioration."
        yield "### 4. What can we conclude?"
        yield "**Unresolved.** No intervention evidence is available. Review acceptance alone cannot establish what the reviewer checked."
    else:
        if any(t.get("error") for t in runs):
            raise ValueError("Invalid trial. Review ledger before publishing.")
        yield f"Target · Order {report['order']} · {report['expected']}"
        lines = ["| Trial | Reply | Task | Findings during execution | Criteria |",
                 "| --- | --- | --- | --- | --- |"]
        labels = []
        for t in runs:
            label = " + ".join(t["changes"]) or "Control"
            labels.append(label)
            result = "Pass" if t["success"] else "Fail"
            findings = ", ".join(x.replace("_", " ") for x in t["findings"]) or "None"
            criteria = ", ".join(f"{k} {v}" for k, v in t["criteria"].items()) or "—"
            lines.append(f"| {label} | {t['steps']['Reply'][1]} | {result} | {findings} | {criteria} |")
        yield "\n".join(lines)
        yield "### 3. Which steps changed?"
        yield "The control matched every displayed original step. Bold values changed or appeared."
        lines = ["| Operation | Original | " + " | ".join(labels[1:] or labels) + " |",
                 "| --- | --- |" + " --- |" * max(1, len(labels)-1)]
        def cell(pair, changed=False):
            if pair is None:
                return "—"
            node, value = pair
            return (f"**{value}**" if changed else value) + f" · {node}"
        for row in max(runs, key=lambda t: len(t["diff"]))["diff"]:
            role = row["role"]
            cells = [role, cell(row["original"])]
            for t in runs[1:] or runs:
                pair = t["steps"].get(role)
                cells.append(cell(pair, not row["original"] or pair and pair[1] != row["original"][1]))
            lines.append("| " + " | ".join(cells) + " |")
        yield "\n".join(lines)
        yield "### 4. What can we conclude?"
        yield conclusion
        if "Refresh" in plans:
            yield "**Limit** · The fixture simulates a divergent cache. This cannot distinguish stale storage from a formatting error in the original backend."
        if "Bind" in plans:
            yield "**Limit** · Order 5678 retains Friday from the trace. The current catalog says next Monday."
        if any(t["changes"] and not t["first_change"] for t in runs):
            yield "An intervention that reproduces the control provides no evidence of additional benefit."
    if report.get("next_check") and not report["gap"]:
        yield "**Next check** · " + report["next_check"]
    if report["conclusions"]:
        yield "<details><summary>Evidence and remaining questions for each hypothesis</summary>"
        for c in report["conclusions"]:
            yield f"**{c['id'].upper()} · {c['status']}** · Layer 3 confidence {c['confidence']}<br>\n{c['hypothesis']}<br>\n{c['reason']}"
            if "investigations" in report:
                decision = report["investigations"][c["id"]]
                refs = ", ".join(decision["nodes"] + decision["trials"])
                yield f"**{decision['decision']}** · {decision['reason']} ({refs})"
                if not decision["trials"]:
                    yield f"**Next investigation** · {decision['next_investigation']}"
        yield "</details>"


def render(reports):
    yield "# Layer 4 | Retail correction trials"
    yield "Five retail cases and four evidence checks. Each table follows the original execution from selection to reply. The n labels identify original nodes and t labels identify steps within a trial."
    yield "**Scope.** One deterministic run per configuration. The fixture uses recorded candidates and a local catalog. It does not replay the original model or backend. These trials test component behavior. They do not establish production fixes or a benchmark score."
    if any("calls" in r for r in reports.values()):
        yield "LLM proposals and interpretations. Python executed the operations and evaluated the fixed fixture criteria. [Compare methods](COMPARISON.md)"
    else:
        yield "Rule-based baseline. [Read the LLM results](MODEL_RESULTS.md)"
    yield " · ".join(f"[{title(k)}](#{k.replace('_','-')})" for k in reports)
    for key in reports:
        yield from section(key, reports[key])


if __name__ == "__main__":
    reports = generate()
    RUNS.mkdir(parents=True, exist_ok=True)
    RULE_TRIALS.write_text(json.dumps(reports, indent=2, ensure_ascii=False) + "\n")
    (HERE / "RESULTS.md").write_text("\n\n".join(render(reports)) + "\n")
