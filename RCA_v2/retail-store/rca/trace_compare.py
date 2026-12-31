"""Model 2. Rank observed inconsistencies before loading any evaluation data."""
import argparse
from pathlib import Path

from . import anomalies, localization_report, localize, metrics, runs
from .detection import run

METHOD = "model2_trace_comparison"


def rank(trace, history=()):
    return rank_rows(anomalies.extract(trace, history))


def rank_rows(rows):
    candidates = {}
    for row in rows:
        if row["rejected"]:
            continue
        eid = row["event_id"]
        factors = row["factors"]
        score = round(.4 * factors["evidence"] + .35 * factors["origin"] + .25 * factors["impact"], 6)
        if eid not in candidates or candidates[eid]["score"] < score:
            candidates[eid] = dict(location=eid, reason=row["reason"], score=score,
                                   evidence=row["evidence"], factors=factors)
    ranked = sorted(candidates.values(), key=lambda c: (-c["score"], int(c["location"][1:])))
    return [dict(rank=i, **item) for i, item in enumerate(ranked[:3], 1)]


def benchmark(root, successes=()):
    source = root / runs.CAPTURE
    records = run.load(source)
    history = []
    for path in successes:
        if path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Use only independent historical successes outside the benchmark run")
        history.append(localize.observations(runs.read(path)["turns"]))
    label = "Model 2 · Trace comparison · " + (
        f"{len(history)} historical traces available" if history else "Current execution only")
    return run_local(root, records, METHOD, label,
                     lambda trace, rows: rank(trace, history) if history else rank_rows(rows))


def run_local(root, records, method_name, label, ranker, statistics=None):
    """Share the timing, evidence and reporting boundary across local rankers."""
    source = root / runs.CAPTURE
    out = root / runs.LOCALIZATION / method_name
    out.mkdir(parents=True)
    if statistics is not None:
        runs.write(out / "statistics.json", statistics)
    meta = dict(model=method_name, label=label, source_run=root.name, executions=list(records),
                complete=False)
    runs.write(out / "manifest.json", meta)
    cases = {}
    cache = anomalies.Cache(root)
    for name, turns in records.items():
        with metrics.measure(out, name, "localize"):
            trace = localize.observations(turns)
            rows = cache.get(name, trace)
            cases[name] = dict(**trace, suspects=ranker(trace, rows))
    cache.save()
    # Labels and detector findings are downstream inputs for reporting and correction only.
    truth = runs.read(source / "ground_truth.json")
    for name, data in cases.items():
        expected = truth[name]["turns"][-1]["expected_reply"]
        findings = []
        for method, field in (("deterministic", "checks"), ("lm_judge", "judgments")):
            path = root / runs.DETECTION / method / f"{name}.json"
            if path.exists():
                record = runs.read(path)
                if record["execution_id"] != name:
                    raise ValueError("Mismatched detector record")
                findings.extend(dict(method=method, turn=t["turn_id"], **item)
                                for t in record["turns"] for item in t[field]
                                if item["status"] in ("fail", "unverifiable"))
        runs.write(out / f"{name}.json", dict(**data, expected=expected, findings=findings,
                                             failed=data["actual"] != expected))
    runs.write(out / "manifest.json", dict(meta, complete=True))
    metrics.record(out, None)
    (out / "report.html").write_text(localization_report.build(out))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--success", action="append", type=Path, default=[],
                        help="Independent verified successful execution JSON from a compatible version. Repeatable.")
    args = parser.parse_args()
    print(benchmark(args.root.resolve(), args.success))
