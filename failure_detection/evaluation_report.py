"""Offline scoring. Only this phase receives private targets."""
import json
from itertools import combinations

from .evaluation import STAGES, digest
from .schemas import AssessedTurn, ExplainedExpectations, ExplanationReview, FindingSet


def inspect_turn(record, target, case):
    stages = record["stages"]
    if not stages or list(stages) != list(STAGES[:len(stages)]):
        raise ValueError("Invalid stage sequence")
    last = list(stages)[-1]
    error = stages[last].get("evaluation_error")
    if not error and last != "review":
        raise ValueError("Missing stage without an evaluation error")
    valid = {k: v for k, v in stages.items() if "evaluation_error" not in v}
    if len(valid) != len(stages) - bool(error):
        raise ValueError("Stages continued after error")
    row = dict(trial=record["trial"], name=target["name"], expected=target,
               error=dict(stage=last, message=error) if error else None,
               checks={}, faults=None, verdict=None, review=None, citations=0)
    previous = {}
    for stage, schema in (("extract", ExplainedExpectations), ("detect", FindingSet),
                          ("assess", AssessedTurn)):
        if stage not in valid:
            break
        fields = {k: valid[stage][k] for k in schema.model_fields}
        if any(fields[k] != v for k, v in previous.items()):
            raise ValueError("Upstream records changed")
        result = schema.model_validate(fields)
        result.validate_evidence(case)
        previous = fields
        row["citations"] = len(list(result.citations()))
        if stage == "detect":
            row["checks"] = {j.judgment_id: j.decision for j in result.judgments}
            row["faults"] = sorted({f.category for f in result.findings if f.status == "detected"})
        if stage == "assess":
            row["verdict"] = result.prediction(case)
    if "review" in valid:
        review = ExplanationReview.model_validate(valid["review"]["review"])
        review.validate_nodes(case)
        row["review"] = review.model_dump()
    row["matches"] = {k: row["verdict"] is not None and row["verdict"][k] == target[k]
                      for k in ("correct", "outcome")}
    row["matches"].update(checks=row["checks"] == target["checks"],
                          faults=row["faults"] == target["faults"])
    return row


def fraction(hits, total):
    return dict(hits=hits, total=total, rate=hits / total if total else None)


def agreement(rows):
    pairs = [(a, b) for a, b in combinations(rows, 2) if a["name"] == b["name"]]
    valid = [(a, b) for a, b in pairs if a["verdict"] and b["verdict"]]
    same = sum(a["verdict"] == b["verdict"] and a["checks"] == b["checks"] for a, b in valid)
    return dict(agreement=fraction(same, len(valid)), coverage=fraction(len(valid), len(pairs)))


def summarize(rows):
    scored = [r for r in rows if r["verdict"]]
    detected = [r for r in rows if r["faults"] is not None]
    affected = [r for r in rows if r["expected"]["faults"]]
    clean = [r for r in detected if not r["expected"]["faults"]]
    recovery = [r for r in rows if r["expected"]["outcome"] == "recovered"]
    tp = fp = fn = 0
    for r in detected:
        actual, expected = set(r["faults"]), set(r["expected"]["faults"])
        tp += len(actual & expected)
        fp += len(actual - expected)
        fn += len(expected - actual)
    result = {}
    for k in ("correct", "outcome", "checks", "faults"):
        hits = sum(r["matches"][k] for r in rows)
        result[k] = fraction(hits, len(rows))
        result[k + "_valid"] = fraction(hits, len(scored if k in ("correct", "outcome") else detected))
    for label, group in (("judgments", rows), ("judgments_valid", detected)):
        hits = sum(r["checks"].get(k) == v for r in group for k, v in r["expected"]["checks"].items())
        result[label] = fraction(hits, sum(len(r["expected"]["checks"]) for r in group))
    reviews = [r["review"] for r in rows if r["review"]]
    quality = {k: fraction(sum(review[k]["passed"] for review in reviews), len(reviews))
               for k in ExplanationReview.model_fields}
    return dict(**result, **agreement(rows), quality=quality, count=len(rows),
                failures=sum(bool(r["error"]) for r in rows),
                citations=sum(r["citations"] for r in rows),
                extras=sum(len(r["checks"].keys() - r["expected"]["checks"].keys()) for r in rows),
                exact=fraction(sum(all(r["matches"].values()) for r in rows), len(rows)),
                affected=fraction(sum(bool(r["faults"]) for r in affected), len(affected)),
                recovery=fraction(sum(r["matches"]["outcome"] for r in recovery), len(recovery)),
                false_positives=fraction(sum(bool(r["faults"]) for r in clean), len(clean)),
                tp=tp, fp=fp, fn=fn, precision=fraction(tp, tp+fp), recall=fraction(tp, tp+fn),
                f1=fraction(2*tp, 2*tp+fp+fn))


def usage(records):
    totals = {}
    for name in STAGES:
        calls = [r["stages"][name] for r in records if name in r["stages"]]
        data = dict(calls=len(calls), errors=sum("evaluation_error" in r for r in calls),
                    blocked=len(records)-len(calls), seconds=round(sum(r["seconds"] for r in calls), 3))
        for field in ("prompt_tokens", "completion_tokens", "estimated_cost"):
            values = [r["usage"].get(field) for r in calls]
            data[field] = sum(v for v in values if v is not None)
            data[field + "_missing"] = values.count(None)
        totals[name] = data
    return totals


def evaluate(records, targets, cases, trials, benchmark_ids):
    ids = {(r["trial"], r["case"]) for r in records}
    if len(ids) != len(records) or ids != {(i, k) for i in range(1, trials+1) for k in targets}:
        raise ValueError("Duplicate, missing or unexpected trial IDs")
    rows = [inspect_turn(record, targets[record["case"]], cases[record["case"]])
            for record in sorted(records, key=lambda r: (r["case"], r["trial"]))]
    names = {targets[k]["name"] for k in benchmark_ids}
    return dict(benchmark=summarize([r for r in rows if r["name"] in names]),
                variants=summarize([r for r in rows if r["name"] not in names]),
                usage=usage(records), rows=rows)


def rate(metric):
    if not metric["total"]:
        return "—"
    return f'{metric["hits"]}/{metric["total"]} ({metric["rate"]:.1%})'


def table(lines, headers, values):
    def cells(items):
        return "| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in items) + " |"
    lines.extend(["", cells(headers), cells(["---"] * len(headers))])
    lines.extend(cells(row) for row in values)
    lines.append("")


def render(report):
    rows = report["rows"]
    main, variants = report["benchmark"], report["variants"]
    base = report["baseline"]
    lines = ["# Layer 2 evaluation", "",
             f'Evaluator `{report["config"]["model"]}`. Reviewer `{report["config"]["reviewer"]}`.',
             "Five runs of the same development inputs. Agreement compares all pairs of complete "
             "verdicts and checks for the same case. Missing outputs count as misses in scheduled "
             "scores. Category metrics use valid detections. The reviewer has no private key.",
             "", "## Benchmark scorecard"]
    table(lines, ["Metric", "Answer only, one run", "All scheduled", "Valid outputs"],
          [(label, baseline, rate(main[k]), rate(main[k+"_valid"])) for label, baseline, k in [
              ("Answer correctness", f'{base["answer_correctness"]}/5', "correct"),
              ("Execution outcome", f'{base["outcome"]}/5', "outcome"),
              ("Individual judgments", "—", "judgments"), ("Exact check sets", "—", "checks"),
              ("Exact fault sets", "—", "faults")]])
    lines.append(f'Baseline recovery was {base["recovery"]}/1. Graph recovery was {rate(main["recovery"])}. '
                 f'Intermediate failures detected in {rate(main["affected"])} affected runs. '
                 f'False positives on clean cases {rate(main["false_positives"])}. '
                 f'Category counts TP {main["tp"]}, FP {main["fp"]}, FN {main["fn"]}. '
                 f'Precision {rate(main["precision"])}, recall {rate(main["recall"])}, '
                 f'F1 {main["f1"]["rate"] if main["f1"]["rate"] is not None else "undefined"}.')
    table(lines, ["Group", "All targets matched", "Pair agreement", "Pair coverage", "Extra checks",
                  "Resolved citation occurrences", "Errors"],
          [(label, rate(g["exact"]), rate(g["agreement"]), rate(g["coverage"]), g["extras"],
            g["citations"], g["failures"]) for label, g in [("Benchmark", main), ("Variants", variants)]])
    lines.append("Citation counts include repeated references in validated upstream records. "
                 "Resolution establishes existence only. The agreement target is 95%.")
    lines.append("## Independent explanation review")
    table(lines, ["Criterion", "Benchmark passes", "Variant passes"],
          [(k, rate(main["quality"][k]), rate(variants["quality"][k])) for k in main["quality"]])
    lines.append("## Review variability")
    lines.append("Each cell counts reviews passing all six criteria. A concern is a reviewer "
                 "opinion and does not change the private-key score.")
    table(lines, ["Case", "All criteria passed", "Trials flagged"],
          [(name, rate(fraction(sum(all(v["passed"] for v in r["review"].values())
                                     for r in rows if r["name"] == name and r["review"]),
                                 sum(bool(r["review"]) for r in rows if r["name"] == name))),
            ", ".join(str(r["trial"]) for r in rows if r["name"] == name and r["review"]
                      and any(not v["passed"] for v in r["review"].values())) or "—")
           for name in sorted({r["name"] for r in rows})])
    lines.append("## Stage usage across both groups")
    table(lines, ["Stage", "Attempts", "Blocked", "Errors", "Input", "Output", "Seconds", "Estimated USD"],
          [(k, v["calls"], v["blocked"], v["errors"], v["prompt_tokens"], v["completion_tokens"],
            v["seconds"], f'{v["estimated_cost"]:.6f}') for k, v in report["usage"].items()])
    lines.append("Times sum overlapping requests. Costs and tokens include available provider usage only.")
    lines.append("## Cases and uncertainty experiments")
    for name in sorted({r["name"] for r in rows}):
        group = [r for r in rows if r["name"] == name]
        target = group[0]["expected"]
        lines.extend(["", f"### {name}", "", f'Pair agreement {rate(agreement(group)["agreement"])}.'])
        def verdict(v):
            if not v:
                return "Unavailable"
            correct = {True: "correct", False: "incorrect", None: "unknown"}[v["correct"]]
            return f'{correct} · {v["outcome"]} · {", ".join(v["faults"]) or "no faults"}'
        table(lines, ["Trial", "Answer · execution · faults", "Exact match", "Stage error"],
              [("Target", verdict(target), "", "")] +
              [(r["trial"], verdict(r["verdict"]), all(r["matches"].values()),
                r["error"]["message"] if r["error"] else "") for r in group])
        table(lines, ["Check", "Target", *[r["trial"] for r in group]],
              [(k, target["checks"].get(k, "extra"), *[r["checks"].get(k, "—") for r in group])
               for k in sorted(set(target["checks"]).union(*(r["checks"] for r in group)))])
        issues = [(r["trial"], k, v["justification"], ", ".join(v["node_ids"]))
                  for r in group for k, v in (r["review"] or {}).items() if not v["passed"]]
        if issues:
            table(lines, ["Trial", "Reviewer concern", "Reason", "Nodes"], issues)
    return "\n".join(lines) + "\n"


def score_directory(bundle, output, key, targets, trials, baseline, score):
    config = json.loads((output / "manifest.json").read_text())
    if config["trials"] != trials:
        raise ValueError("Trial count differs from manifest")
    cases = {}
    for name in ("cases.json", "step3-variant-cases.json"):
        path = bundle / "graphs" / name
        if digest(path) != config["sha256"][name]:
            raise ValueError("Graph input changed since inference")
        cases.update(json.loads(path.read_text()))
    records = list(map(json.loads, (output / "runs.jsonl").read_text().splitlines()))
    report = evaluate(records, targets, cases, trials, key)
    report.update(config=config, baseline=baseline)
    report["benchmark_by_trial"] = []
    for trial in range(1, trials+1):
        predictions = {r["case"]: AssessedTurn.model_validate({
            f: r["stages"]["assess"][f] for f in AssessedTurn.model_fields
        }).prediction(cases[r["case"]]) for r in records if r["trial"] == trial
            and r["case"] in key and "assessment" in r["stages"].get("assess", {})}
        report["benchmark_by_trial"].append(dict(trial=trial, valid=len(predictions),
            scores=score(predictions, {k: key[k] for k in predictions}) if predictions else None))
    private = output / "private"
    private.mkdir(exist_ok=True)
    for trial in range(1, trials+1):
        selected = [r for r in records if r["trial"] == trial]
        (output / f"run-{trial}.pretty.json").write_text(json.dumps(selected, indent=2))
    (private / "report.json").write_text(json.dumps(report, indent=2))
    (private / "report.md").write_text(render(report))
    return report
