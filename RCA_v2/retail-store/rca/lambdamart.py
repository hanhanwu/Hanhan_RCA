"""Model 4. Train LightGBM on event candidates, holding out entire defect families."""
import argparse
from collections import defaultdict
from pathlib import Path

import lightgbm as lgb
import numpy as np

from . import anomalies, jsonl, runs, statistical
from .trace_compare import run_local

METHOD = "model4_lambdamart"
FEATURES = ["first", "earlier_candidates", "contradiction", "propagated", "evidence",
            "impact", "ochiai"]
PARAMS = dict(objective="lambdarank", metric="ndcg", ndcg_eval_at=[1, 3], num_leaves=7,
              learning_rate=0.1, min_data_in_leaf=10, seed=42, deterministic=True,
              force_col_wise=True, num_threads=1, verbosity=-1)


def candidates(rows, stats):
    """Combine multiple observations at one event before learning or scoring."""
    events = defaultdict(list)
    for row in rows:
        events[row["event_id"]].append(row)
    for index, eid in enumerate(sorted(events, key=lambda e: int(e[1:]))):
        items = events[eid]
        kinds = {item["feature"] for item in items}
        values = dict(first=int(index == 0), earlier_candidates=index,
                      contradiction=int("draft_contradiction" in kinds),
                      propagated=int("draft_repeated_upstream_error" in kinds),
                      evidence=max(r["factors"]["evidence"] for r in items),
                      impact=max(r["factors"]["impact"] for r in items),
                      ochiai=max(stats["features"].get(k, {}).get("score", 0.) for k in kinds))
        yield dict(location=eid, lambdamart=values,
                   reason=" ".join(dict.fromkeys(r["reason"] for r in items)),
                   evidence=list(dict.fromkeys(e for r in items for e in r["evidence"])))


def matrix(items):
    return np.array([[item["lambdamart"][k] for k in FEATURES] for item in items], dtype=float)


def train(data, outcomes, families, labels):
    # Recompute inner folds on this training partition only, even during outer validation.
    folds = {}
    items, targets, sizes = [], [], []
    for name, record in data.items():
        family = families[name]
        if family not in folds:
            other = {k: v for k, v in data.items() if families[k] != family}
            folds[family] = statistical.fit(other.values(), {k: outcomes[k] for k in other})
        group = list(candidates(record["anomalies"], folds[family]))
        relevance = [int(item["location"] in labels[name]) for item in group]
        if len(set(relevance)) < 2:
            continue  # No positive/negative pair for LambdaRank.
        sizes.append(len(group))
        items.extend(group)
        targets.extend(relevance)
    if not sizes:
        raise ValueError("No execution has a labeled origin and a competing candidate")
    dataset = lgb.Dataset(matrix(items), label=targets, group=sizes, feature_name=FEATURES)
    model = lgb.train(PARAMS, dataset, num_boost_round=40)
    return model, dict(groups=len(sizes), candidates=len(items), positives=sum(targets))


def rank(rows, stats, model):
    items = list(candidates(rows, stats))
    if not items:
        return []
    scores = model.predict(matrix(items), num_threads=1).tolist()
    for item, score in zip(items, scores):
        item.update(score=score, tied=scores.count(score) > 1)
    # Python's stable sort preserves numeric event order for equal predictions.
    ordered = sorted(items, key=lambda item: -item["score"])
    return [dict(rank=i, **item) for i, item in enumerate(ordered[:3], 1)]


def validate(data, outcomes, families, labels):
    results = {}
    for family in sorted(set(families.values())):
        training = {k: v for k, v in data.items() if families[k] != family}
        stats = statistical.fit(training.values(), {k: outcomes[k] for k in training})
        model, _ = train(training, outcomes, families, labels)
        counts = dict(executions=0, labeled=0, competitive=0, first_event_hits=0,
                      top1_hits=0, top3_hits=0, first_place_ties=0)
        for name, record in data.items():
            if families[name] != family:
                continue
            counts["executions"] += 1
            if not labels[name]:
                continue
            counts["labeled"] += 1
            rows = record["anomalies"]
            ids = {r["event_id"] for r in rows}
            counts["competitive"] += int(len(ids) > 1)
            if ids:
                counts["first_event_hits"] += min(ids, key=lambda e: int(e[1:])) in labels[name]
            ranked = rank(rows, stats, model)
            hits = [r["location"] in labels[name] for r in ranked]
            counts["top1_hits"] += any(hits[:1])
            counts["top3_hits"] += any(hits)
            counts["first_place_ties"] += bool(ranked and ranked[0]["tied"])
        results[family] = counts
    return results


def benchmark(root, reference):
    records, outcomes = statistical.populations(root, reference)
    rows = list(jsonl.read(reference / "anomalies.jsonl"))
    stats = statistical.fit(rows, outcomes)
    data = {r["execution_id"]: r for r in rows}
    families = runs.read(reference / "groups.json")
    labels = runs.read(reference / "fault_origins.json")
    if families.keys() != data.keys() or labels.keys() != data.keys() or len(set(families.values())) < 3:
        raise ValueError("Expected matching reference IDs and at least three families")
    validation = validate(data, outcomes, families, labels)
    model, training = train(data, outcomes, families, labels)
    gains = dict(zip(FEATURES, model.feature_importance("gain").tolist()))
    results = dict(reference=reference.name, extractor_version=anomalies.VERSION,
                   lightgbm=lgb.__version__, training=training, validation=validation,
                   feature_gain=gains, ochiai=stats)
    label = f"Model 4 · LambdaMART · {training['groups']} training groups · Scores are relative"
    out = run_local(root, records, METHOD, label, lambda trace, rows: rank(rows, stats, model), results)
    model.save_model(str(out / "model.txt"))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--reference", type=Path, default=runs.OUTPUT.parent / "reference_data/v1")
    args = parser.parse_args()
    print(benchmark(args.root.resolve(), args.reference.resolve()))
