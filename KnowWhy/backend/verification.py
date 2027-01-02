"""Run the pinned verifier's checks with a shared pool of isolated fixtures."""

from pathlib import Path
from uuid import uuid4

from rca import runs
from rca.experiments.agent import digest
from rca.experiments.capture import jobs
from rca.experiments.evaluate import check_replay
from rca.repairs.candidates import LOCALIZER, candidates
from rca.verification.run import probe, replay


def verify(run, attempt, fixtures):
    if not any(
        item["attempt"] == attempt and item["status"] == "eligible"
        for row in candidates(run) for item in row["attempts"]
    ):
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
    manifest = dict(
        run_id=run.name, localizer=LOCALIZER, attempt=attempt,
        program_digest=digest(spec), proposal_digest=correction["proposal_digest"],
        target_turn=target + 1, location=correction["location"],
        baseline=runs.read(run / "manifest.json").get("baseline_commit"),
        status="started", release_eligible=False,
    )
    runs.write(folder / "manifest.json", manifest)
    try:
        manifest["independent"] = probe(spec)
        faults = runs.read(source / "audit.json")["fault_events"]
        injected = fixtures.submit(replay, folder / "injected", number, spec, target, faults)
        healthy = fixtures.submit(replay, folder / "healthy", 1, spec, 0, [])
        manifest["injected"] = injected.result()
        manifest["healthy"] = healthy.result()
        passed = all(all(manifest[k].values()) for k in ("independent", "injected", "healthy"))
        manifest["status"] = "benchmark_passed" if passed else "needs_review"
    except Exception as exc:
        manifest.update(status="needs_review", reason=str(exc))
    runs.write(folder / "manifest.json", manifest)
    return folder
