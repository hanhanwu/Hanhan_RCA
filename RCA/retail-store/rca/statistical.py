"""Model 3. Fit Ochiai on a frozen reference set before ranking benchmark observations."""
import argparse
from collections import Counter
from math import sqrt
from pathlib import Path

from . import anomalies, jsonl, runs
from .detection import run
from .trace_compare import run_local

METHOD = "model3_statistical"


def fit(records, outcomes):
    counts = Counter()
    failed = Counter()
    seen = set()
    for record in records:
        name = record["execution_id"]
        if name in seen or name not in outcomes or record["extractor_version"] != anomalies.VERSION:
            raise ValueError(f"Invalid reference record {name}")
        seen.add(name)
        features = {row["feature"] for row in record["anomalies"]}
        counts.update(features)
        if outcomes[name] == "failed":
            failed.update(features)
    if seen != outcomes.keys() or set(outcomes.values()) - {"healthy", "failed", "recovered"}:
        raise ValueError("Incomplete or unknown reference outcomes")
    failures = sum(value == "failed" for value in outcomes.values())
    scores = {}
    for feature, n in sorted(counts.items()):
        f = failed[feature]
        scores[feature] = dict(f=f, p=n-f, score=f / sqrt(failures * n) if failures else 0.)
    return dict(F=failures, executions=len(seen), features=scores)


def rank(rows, statistics):
    best = {}
    for row in rows:
        feature = row["feature"]
        stat = statistics["features"].get(feature)
        eid = row["event_id"]
        if not stat or stat["score"] <= best.get(eid, {}).get("score", 0):
            continue
        best[eid] = dict(location=eid, score=stat["score"], reason=row["reason"],
                         evidence=row["evidence"], ochiai=dict(feature=feature, F=statistics["F"],
                                                               f=stat["f"], p=stat["p"]))
    ordered = sorted(best.values(), key=lambda item: (-item["score"], int(item["location"][1:])))
    return [dict(rank=i, **item) for i, item in enumerate(ordered[:3], 1)]


def populations(root, reference):
    records = run.load(root / runs.CAPTURE)
    meta = runs.read(reference / "manifest.json")
    if (not meta["complete"] or meta["extractor_version"] != anomalies.VERSION
            or reference.is_relative_to(root)):
        raise ValueError("Use a complete independent reference dataset with matching extractor")
    benchmark_ids = {turn["trace_id"] for turns in records.values() for turn in turns}
    reference_ids = set()
    names = set()
    for item in jsonl.read(reference / "executions.jsonl"):
        name = item["execution_id"]
        if name in names or not item["turns"]:
            raise ValueError(f"Duplicate or empty reference execution {name}")
        names.add(name)
        for turn in item["turns"]:
            tid = turn["trace_id"]
            if not tid or tid in reference_ids:
                raise ValueError("Missing or repeated reference trace")
            reference_ids.add(tid)
    if len(reference_ids) != meta["turns"] or benchmark_ids.intersection(reference_ids):
        raise ValueError("Missing, repeated or overlapping reference traces")
    outcomes = {k: v["outcome"] for k, v in runs.read(reference / "outcomes.json").items()}
    if names != outcomes.keys() or len(names) != meta["executions"] or records.keys() & names:
        raise ValueError("Missing or overlapping reference executions")
    return records, outcomes


def benchmark(root, reference):
    records, outcomes = populations(root, reference)
    stats = fit(jsonl.read(reference / "anomalies.jsonl"), outcomes)
    stats.update(reference=reference.name, extractor_version=anomalies.VERSION)
    label = f"Model 3 · Ochiai · {len(outcomes)} reference executions · {stats['F']} failures"
    return run_local(root, records, METHOD, label, lambda trace, rows: rank(rows, stats), stats)


def benchmark_paths(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("root", type=Path)
    parser.add_argument("--reference", type=Path, default=runs.OUTPUT.parent / "reference_data/v1")
    args = parser.parse_args()
    return args.root.resolve(), args.reference.resolve()


if __name__ == "__main__":
    print(benchmark(*benchmark_paths(__doc__)))
