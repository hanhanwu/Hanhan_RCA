"""Run frozen blinded trials. No private input is read by this module."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .assessment import assess
from .detection import detect
from .expectations import extract
from .explanation_review import review
from .llm import DeepInfra

STAGES = ("extract", "detect", "assess", "review")


def execute(case, client, reviewer):
    results = {}
    previous = None
    for name, fn in zip(STAGES, (extract, detect, assess, review)):
        if previous is not None and "evaluation_error" in previous:
            break
        previous = (fn(case, client) if name == "extract" else
                    fn(case, previous, reviewer if name == "review" else client))
        results[name] = previous
    return results


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def experiment(graphs, output, workers=6):
    client, reviewer = DeepInfra(), DeepInfra(reviewer=True)
    files = [graphs / name for name in ("cases.json", "step3-variant-cases.json")]
    cases, variants = [json.loads(f.read_text()) for f in files]
    if cases.keys() & variants.keys() or len(cases) != 5 or len(variants) != 4:
        raise ValueError("Expected five cases and four distinct variants")
    cases.update(variants)
    output.mkdir(parents=True, exist_ok=False)
    source = Path(__file__).parent
    files += [source / f for f in ("prompts.py", "schemas.py", "evaluation.py", "llm.py",
                                   "expectations.py", "detection.py", "assessment.py",
                                   "explanation_review.py", "EVALUATION.md")]
    config = dict(model=client.model, reviewer=reviewer.model, temperature=0, trials=5,
                  workers=workers, sha256={f.name: digest(f) for f in files})
    (output / "manifest.json").write_text(json.dumps(config, indent=2))
    with (output / "runs.jsonl").open("x") as stream, ThreadPoolExecutor(workers) as pool:
        tasks = {pool.submit(execute, case, client, reviewer): (trial, uid)
                 for trial in range(1, 6) for uid, case in cases.items()}
        for task in as_completed(tasks):
            trial, uid = tasks[task]
            stages = task.result()
            print(json.dumps(dict(trial=trial, case=uid, stages=stages)), file=stream, flush=True)
            print(trial, uid, len(stages), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graphs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    experiment(args.graphs, args.output)
