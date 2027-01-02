"""Run deterministic checks for explicitly selected Step 4 corrections. No LLM or deployment."""
import argparse
from pathlib import Path
from uuid import uuid4

from .. import runs
from ..detection.checks import detect
from ..experiments.agent import digest
from ..experiments.capture import capture, jobs
from ..experiments.evaluate import check_replay
from ..repairs.candidates import LOCALIZER, candidates
from .probes import probe


def replay(folder, number, spec, target, faults):
    capture((folder, number, spec, target))
    return score(folder, spec, faults)


def score(folder, spec, faults):
    audit = runs.read(folder / "audit.json")
    workflow = runs.read(folder / "workflow.json")
    records = runs.read(folder / "execution.json")
    checks = detect(records["turns"])
    runs.write(folder / "checks.json", checks)
    ops = audit["operations"]
    scoped = all(op["stage"] == spec["stage"] and op["source"] == "query"
                 and op["relation"] == spec["program"]["read"][0] for op in ops)
    changes = sum(op["before"] != op["after"] for op in ops)
    return dict(injection_intact=audit["unchanged"] and set(audit["fault_events"]) == set(faults),
                intervention=scoped and len(ops) <= 1 and changes == int(bool(faults)),
                reply=workflow["actual"] == workflow["expected"],
                workflow=bool(checks) and all(
                    bool(turn["checks"]) and all(c["status"] in {"pass", "not_applicable"}
                                                for c in turn["checks"]) for turn in checks))


def verify(run, attempt):
    eligible = {a["attempt"] for row in candidates(run) for a in row["attempts"]
                if a["status"] == "eligible"}
    if attempt not in eligible:
        raise ValueError("Select a passing attempt with complete evidence")
    root = run / runs.EXPERIMENTS / LOCALIZER
    source = root / attempt
    check_replay(root / Path(attempt).parts[0] / "original")
    check_replay(source)
    check_replay(source / "regression")
    parent = source.parent.name
    iteration = int(parent.split("_")[1]) if parent.startswith("iteration_") else 1
    job = next((j for j in jobs(root, iteration=iteration) if j[0] == source), None)
    if not job or job[2]["source"] != "query":
        raise ValueError("Missing validated Step 4 query")
    _, number, correction, target = job
    spec = dict(stage=correction["stage"], program=correction["program"])
    folder = run / runs.VERIFICATION / LOCALIZER / attempt / uuid4().hex
    folder.mkdir(parents=True)
    runs.write(folder / "program.json", spec)
    manifest = dict(run_id=run.name, localizer=LOCALIZER, attempt=attempt,
                    program_digest=digest(spec), proposal_digest=correction["proposal_digest"],
                    target_turn=target + 1, location=correction["location"],
                    baseline=runs.read(run / "manifest.json").get("baseline_commit"),
                    status="started", release_eligible=False)
    runs.write(folder / "manifest.json", manifest)
    try:
        manifest["independent"] = probe(spec)
        faults = runs.read(source / "audit.json")["fault_events"]
        manifest["injected"] = replay(folder / "injected", number, spec, target, faults)
        manifest["healthy"] = replay(folder / "healthy", 1, spec, 0, [])
        passed = all(all(manifest[k].values()) for k in ("independent", "injected", "healthy"))
        manifest["status"] = "benchmark_passed" if passed else "needs_review"
    except Exception as exc:
        manifest.update(status="needs_review", reason=str(exc))
    runs.write(folder / "manifest.json", manifest)
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("attempts", nargs="+")
    args = parser.parse_args()
    failed = False
    for attempt in args.attempts:
        try:
            path = verify(args.run, attempt)
            status = runs.read(path / "manifest.json")["status"]
            print(attempt, status, path, flush=True)
            failed |= status != "benchmark_passed"
        except (ValueError, OSError, KeyError) as error:
            print(attempt, "blocked", error, flush=True)
            failed = True
    raise SystemExit(int(failed))
