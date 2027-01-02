"""Exercise sandbox application bindings without the Step 4 correction adapter."""
import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from .. import runs
from ..detection.checks import detect
from ..experiments.agent import digest
from ..experiments.capture import capture, SCENARIOS
from ..repairs.candidates import LOCALIZER, candidates
from .runtime import Runtime


def selected(run, records):
    eligible = {a["attempt"] for row in candidates(run) for a in row["attempts"]
                if a["status"] == "eligible"}
    programs = {}
    for record in records:
        meta = runs.read(record / "manifest.json")
        spec = runs.read(record / "program.json")
        attempt = meta["attempt"]
        if attempt not in eligible or meta["localizer"] != LOCALIZER:
            raise ValueError("Ineligible correction")
        expected = run / runs.VERIFICATION / LOCALIZER / attempt
        if (record.resolve().parent != expected.resolve() or meta["run_id"] != run.name
                or meta["status"] != "benchmark_passed" or digest(spec) != meta["program_digest"]):
            raise ValueError("Invalid benchmark record")
        fix = runs.read(run / runs.EXPERIMENTS / LOCALIZER / attempt / "correction.json")
        if spec != dict(stage=fix["stage"], program=fix["program"]):
            raise ValueError("Step 4 program changed")
        programs[digest(spec)] = spec
    if not programs:
        raise ValueError("No programs selected")
    Runtime(programs.values())
    return list(programs.values())


def evaluate(folder, number):
    capture((folder, number, None, 0), application=True)
    audit = runs.read(folder / "audit.json")
    turns = runs.read(folder / "execution.json")["turns"]
    checks = detect(turns)
    runs.write(folder / "checks.json", checks)
    workflow = runs.read(folder / "workflow.json")
    errors = [c["check"] for t in checks for c in t["checks"] if c["status"] in ("fail", "unverifiable")]
    case = SCENARIOS[number-1]
    replies = [turn["final_response"] == [expected.expected_reply]
               for turn, expected in zip(turns, case.turns, strict=True)]
    return dict(reply=all(replies) and workflow["actual"] == workflow["expected"], errors=errors,
                faults=audit["fault_events"], adapter_used=bool(audit["operations"]) or not audit["unchanged"])


def fingerprint():
    app = Path(__file__).resolve().parents[2]
    files = [*app.glob("*.py"), app / "requirements.txt", *(app / "knowledge").rglob("*.md")]
    for folder in ("rca", "domains", "tests"):
        files.extend((app / folder).rglob("*.py"))
    return dict(source=digest({str(f.relative_to(app)): f.read_text() for f in files}),
                parlant=version("parlant"), litellm=version("litellm"))


def worker(task):
    folder, number, path = task
    with patch.dict(os.environ, RETAIL_DEPLOYMENT="sandbox", RETAIL_PROGRAMS=path):
        return evaluate(folder, number)


def compare(before, after, targeted):
    if before["adapter_used"] or after["adapter_used"] or before["faults"] != after["faults"]:
        return "review"
    if targeted:
        if not before["faults"] or (before["reply"] and not before["errors"]):
            return "review"
        return "repaired" if after["reply"] and not after["errors"] else "review"
    if (before["reply"] and not after["reply"]) or set(after["errors"]) - set(before["errors"]):
        return "regression"
    if not after["reply"] or after["errors"]:
        return "existing_failure"
    return "healthy"


def replay(run, records, numbers, workers=1):
    programs = selected(run, records)
    output = run / runs.VERIFICATION / "application" / uuid4().hex
    output.mkdir(parents=True)
    runs.write(output / "programs.json", programs)
    targets = {runs.read(path / "manifest.json")["attempt"].split("/")[0] for path in records}
    manifest = dict(baseline=fingerprint(), run_id=run.name, programs_digest=digest(programs),
                    checks=[str(p.relative_to(run)) for p in records], release_eligible=False,
                    status="started")
    runs.write(output / "manifest.json", manifest)
    print(output, flush=True)
    tasks = [(output / key / f"execution_{i:02}", i, path) for i in numbers for key, path in
             (("baseline", ""), ("candidate", str((output / "programs.json").resolve())))]
    results = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        outputs = iter(pool.map(worker, tasks))
        for number in numbers:
            key = f"execution_{number:02}"
            before, after = next(outputs), next(outputs)
            status = compare(before, after, key in targets)
            results[key] = dict(status=status, baseline=before, candidate=after)
            runs.write(output / "results.json", results)
            print(key, status, flush=True)
    complete = set(numbers) == set(range(1, len(SCENARIOS)+1)) and targets <= results.keys()
    success = all(row["status"] not in ("review", "regression") for row in results.values())
    stable = fingerprint() == manifest["baseline"] and runs.read(output / "programs.json") == programs
    manifest["status"] = "sandbox_passed" if complete and stable and success else "review"
    runs.write(output / "manifest.json", manifest)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("records", type=Path, nargs="+")
    parser.add_argument("--cases", nargs="+", type=int, choices=range(1, len(SCENARIOS)+1),
                        default=range(1, len(SCENARIOS)+1))
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    path = replay(args.run, args.records, sorted(set(args.cases)), args.workers)
    raise SystemExit(int(runs.read(path / "manifest.json")["status"] != "sandbox_passed"))
