"""Paired descriptive measures for the same blinded inputs."""
import json
from .paths import HERE, RULE_TRIALS
from .report import render, title


def usage(rows):
    fields = ["prompt_tokens", "completion_tokens", "estimated_cost"]
    totals = [sum(x["usage"][field] for x in rows)
              if all(x["usage"].get(field) is not None for x in rows) else None for field in fields]
    return f"{len(rows)} calls · {totals[0]} input tokens · {totals[1]} output tokens · " + (
        f"${totals[2]:.6f} estimated" if totals[2] is not None else "cost unavailable"
    ) + f" · {sum(x['seconds'] for x in rows):.2f} s summed API latency"


def metrics(reports):
    failed = [r for r in reports.values() if r["outcome"] == "failed"]
    single = [t for r in failed for t in r["trials"] if len(t["changes"]) == 1]
    def passed(r):
        return any(t["changes"] and t["success"] for t in r["trials"])
    return [
        sum(passed(r) for r in failed),
        sum(t["success"] is True for t in single),
        sum("met" in t["criteria"].values() for t in single),
        sum(len(r["proposals"]) for r in reports.values()),
        sum(len(r.get("pending", [])) for r in reports.values()),
        sum(bool(r["gap"]) and not r["trials"] for r in reports.values()),
        sum(bool(r.get("pending") or r["proposals"]) for r in reports.values() if r["gap"]),
        sum("rejected." in c["reason"] for r in reports.values() for c in r["conclusions"]),
    ]


def compare(base, model, calls):
    if base.keys() != model.keys() or any(base[k]["case"] != model[k]["case"] for k in base):
        raise ValueError("Unpaired inputs")
    final = [c for r in model.values() for c in r["calls"]]
    yield "# Correction design comparison"
    yield f"Model · {final[0]['model']}  \nFinal decisions · {usage(final)}  \nAll requests including superseded interpretations · {usage(calls)}"
    yield "Rules use no inference calls. Both methods use the same local execution and assessment code. Times exclude local processing."
    labels = ["Failed cases with a passing intervention", "Passing isolated interventions on failures",
              "Isolated interventions meeting their fixture criteria on failures", "Executable proposals across nine cases",
              "Untested proposals", "Evidence gaps where execution was withheld", "Gap cases with proposed changes",
              "Model support or contradiction claims downgraded by validation"]
    rows = ["| Measure | Rules | LLM |", "| --- | ---: | ---: |"]
    for label, a, b in zip(labels, metrics(base), metrics(model), strict=True):
        rows.append(f"| {label} | {a} | {b} |")
    yield "\n".join(rows)
    rows = ["| Case | Rules | Model | Untested ideas |", "| --- | --- | --- | ---: |"]
    for name, r in model.items():
        rows.append(f"| [{title(name)}](MODEL_RESULTS.md#{name.replace('_','-')}) | "
                    f"{', '.join(base[name]['proposals']) or '—'} | {', '.join(r['proposals']) or '—'} | {len(r['pending'])} |")
    yield "\n".join(rows)
    yield "A proposal counts as executable only when mapped to a fixture operation. The criteria measure that operation. Valid node and hypothesis IDs establish traceability. They do not guarantee semantic agreement. A blocked trial earns no causal credit. These cases share a fixture and do not establish general superiority."


def publish(reports, path):
    base = json.loads(RULE_TRIALS.read_text())
    calls = list(map(json.loads, path.read_text().splitlines()))
    (HERE / "MODEL_RESULTS.md").write_text("\n\n".join(render(reports))+"\n")
    (HERE / "COMPARISON.md").write_text("\n\n".join(compare(base, reports, calls))+"\n")
