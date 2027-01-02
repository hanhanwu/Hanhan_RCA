"""Schedule independent Step 4 work while retaining the retail validation gates."""

import json
import os
import re
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from multiprocessing import get_context
from threading import Lock

from rca import runs
from rca.experiments import audit, capture, fidelity, propose, report
from rca.experiments.agent import PROTOCOL, compile_one, digest
from rca.experiments.decision import directory, history, iteration_source


def plans(out, meta):
    if meta["protocol"] != PROTOCOL:
        raise ValueError("Incompatible experiment protocol")
    iteration = meta["iteration"]
    for path in sorted(runs.rankings(out).glob("execution_*.json")):
        if meta["retry"] and path.stem != meta["retry"]:
            continue
        root = out / path.stem
        source = runs.read(path)
        case = iteration_source(root, source, iteration)
        if case is None or not case["suspects"]:
            continue
        if meta["scope"] == "benchmark" and not case["failed"]:
            continue
        prior = history(root, source, iteration - 1)[0] if iteration > 1 else None
        requests = []
        for suspect in case["suspects"]:
            folder = directory(root, iteration) / f"attempt_{suspect['rank']}"
            folder.mkdir(parents=True, exist_ok=True)
            requests.append(
                (
                    folder / "proposal.json",
                    propose.request_for(case, suspect["location"], prior),
                )
            )
        yield int(path.stem[-2:]), source, requests


def freeze(out, meta, files):
    # Only the coordinator can publish a proposal set. Compilation sees no scores.
    for path in files:
        name = str(path.relative_to(out))
        value = digest(runs.read(path))
        if meta["frozen"].setdefault(name, value) != value:
            raise ValueError("Refusing to replace a frozen proposal")
    runs.write(out / "manifest.json", meta)


def finish_original(replay, path, number, source, model, key):
    replay.result()
    audit.audit(path / "execution.json", model, key)
    report.column(path, number, source)


def run_attempt(job, source, baseline, fixtures, evaluations, model, key, started):
    path = job[0]
    if (path / "result.json").exists():
        return
    started(job[1], path.name)
    # Recompilation on a missing effect stays inside this attempt's replay.
    fixtures.submit(capture.replay, job).result()
    checks = [evaluations.submit(audit.audit, path / "execution.json", model, key)]
    # Fidelity reads the original injection audit. Never race its creation.
    if baseline is not None:
        baseline.result()
    checks.append(evaluations.submit(fidelity.assess, path, model, key))
    if runs.read(path / "workflow.json")["actual"] == source["expected"]:
        control = path / "regression"
        correction = runs.read(path / "correction.json")
        fixtures.submit(capture.replay, (control, 1, correction, 0)).result()
        checks.append(
            evaluations.submit(audit.audit, control / "execution.json", model, key)
        )
    # Free this replay slot immediately while the evaluations finish.
    return path, checks


def validated_job(out, meta, number, source, path, request):
    """Apply capture.jobs checks to one completed compilation before replay."""
    proposal = runs.read(path)
    correction = runs.read(path.with_name("correction.json"))
    location = request["location"]
    event = source["events"][location]
    if proposal["location"] != location or proposal["stage"] != event["stage"]:
        raise ValueError("Correction target differs from the ranked event")
    frozen = meta["frozen"][str(path.relative_to(out))]
    if (
        digest(proposal) != frozen
        or correction["proposal_digest"] != frozen
        or any(correction[k] != v for k, v in proposal.items())
    ):
        raise ValueError("Proposal no longer matches the frozen record")
    program = correction["program"]
    if program:
        capture.validate(event["stage"], program)
        if program["read"][0] not in capture.capabilities(source["events"], location):
            raise ValueError("Evidence unavailable at target")
        trials = runs.read(path.with_name("compilation.json"))
        if not any(json.loads(t["response"]) == program for t in trials if "error" not in t):
            raise ValueError("Missing generated query")
    target = int(re.search(r"turns\[(\d+)\]", event["path"])[1])
    return path.parent, number, correction, target


def execute(out, meta, model, key, emit):
    workers = min(7, max(1, (os.cpu_count() or 2) // 2))
    groups = list(plans(out, meta))
    if meta["retry"] and len(groups) != 1:
        raise ValueError("No further locations available")
    files = [item for _, _, requests in groups for item in requests]
    originals = {}
    with (
        ProcessPoolExecutor(
            max_workers=workers, mp_context=get_context("spawn")
        ) as fixtures,
        ThreadPoolExecutor(max_workers=8) as evaluations,
        ThreadPoolExecutor(max_workers=workers) as scoring,
        ThreadPoolExecutor(max_workers=workers) as attempts,
    ):
        # Baselines are independent of proposals and never enter the model input.
        if meta["iteration"] == 1:
            for number, source, _ in groups:
                folder = out / f"execution_{number:02}" / "original"
                replay = fixtures.submit(capture.replay, (folder, number, None, 0))
                originals[number] = (replay, folder, source)
        proposals = [
            evaluations.submit(propose.propose, item, model, key)
            for item in files
            if not item[0].exists()
        ]
        for task in proposals:
            task.result()
        freeze(out, meta, [path for path, _ in files])
        emit("Compiling correction programs")
        compiled = {
            evaluations.submit(compile_one, path, model, key): (n, source, path, request)
            for n, source, requests in groups
            for path, request in requests
        }
        baselines = {
            n: evaluations.submit(
                finish_original, replay, folder, n, source, model, key
            )
            for n, (replay, folder, source) in originals.items()
        }
        sources = {number: source for number, source, _ in groups}
        # Publish each scenario independently. Only the UI chooses the visible tab.
        progress_lock = Lock()
        launched = {f"execution_{n:02}": [] for n in sources}

        def started(n, name):
            with progress_lock:
                launched[f"execution_{n:02}"].append(name)
                emit(
                    "Replaying and auditing corrections",
                    launched={k: list(v) for k, v in launched.items()},
                )

        # A slow audit for one location must not hide another case's final result.
        def score(n, path, checks):
            for check in checks:
                check.result()
            report.column(path, n, sources[n])

        def dispatch(job):
            n = job[1]
            pending = run_attempt(
                job, sources[n], baselines.get(n), fixtures, evaluations,
                model, key, started,
            )
            if pending is not None:
                return scoring.submit(score, n, *pending)

        tasks = []
        for task in as_completed(compiled):
            task.result()
            job = validated_job(out, meta, *compiled[task])
            tasks.append(attempts.submit(dispatch, job))
        results = [task.result() for task in tasks]
        for result in results:
            if result is not None:
                result.result()
        for baseline in baselines.values():
            baseline.result()

        # Recheck the complete plan with the pinned verifier, including any
        # program recompiled during a missing-effect retry, before publication.
        paths = [
            job[0] for job in capture.jobs(out, iteration=meta["iteration"])
            if job[2] is not None and job[1] in sources
        ]
        if paths != [path.parent for path, _ in files]:
            raise ValueError("Incomplete correction plan")
