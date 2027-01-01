"""Run mutations only in a dedicated worker process. Never accept a client path."""

import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

from rca import runs
from rca.experiments.agent import PROTOCOL, digest
from rca.experiments.decision import directory, history
from rca.repairs.candidates import LOCALIZER, candidates
from rca.verification import application
from rca.verification.run import verify
from releases import deploy
from releases.history import history as release_history
from releases.prepare import bind, embedded, prepare, require

from scripts.export import names

from . import ENV, RCA, STORE, WORK

read, write = runs.read, runs.write
MAX_ROUNDS = 3


def project(image="local"):
    return deploy.Project(ENV, "retail-rca", image)


def production():
    try:
        image = project().current()
        return {"healthy": True, "image": image}
    except (ValueError, OSError, subprocess.SubprocessError):
        return {"healthy": False, "image": None}


def releases():
    data = release_history(WORK)
    return {"releases": data["releases"], "issues": data["issues"]}


def experiment(root):
    return root / runs.EXPERIMENTS / LOCALIZER


def fixes(root):
    out = experiment(root)
    if (
        not (out / "manifest.json").exists()
        or not read(out / "manifest.json")["complete"]
    ):
        return {}
    result = {}
    for row in candidates(root):
        trace = read(runs.rankings(out) / (row["execution_id"] + ".json"))
        if not trace["failed"]:
            continue
        for a in row["attempts"]:
            if a["status"] == "eligible":
                path = out / a["attempt"]
                fix = read(path / "correction.json")
                result[a["attempt"]] = {
                    "id": a["attempt"],
                    "scenario": row["execution_id"],
                    "stage": fix["stage"],
                    "program": fix["program"],
                    "proposal": fix["proposal"],
                    "digest": digest(fix),
                    "programDigest": digest(
                        {"stage": fix["stage"], "program": fix["program"]}
                    ),
                }
    return result


def scenarios(root):
    out = experiment(root)
    rows = []
    eligible = fixes(root)
    for n, name in enumerate(names, 1):
        key = f"execution_{n:02}"
        trace = read(root / runs.LOCALIZATION / LOCALIZER / (key + ".json"))
        checks = []
        for judge, field in [("deterministic", "checks"), ("lm_judge", "judgments")]:
            for turn in read(root / runs.DETECTION / judge / (key + ".json"))["turns"]:
                for item in turn[field]:
                    if item["status"] in ("fail", "pass"):
                        checks.append(
                            {
                                "judge": judge,
                                "turn": turn["turn_id"],
                                "status": item["status"],
                                "label": item.get("check") or item["criterion"],
                                "reason": item["reason"],
                            }
                        )
        attempts = []
        folder = out / key
        suspects = list(trace["suspects"])
        events = dict(trace["events"])
        for current in (
            [folder, *sorted(folder.glob("iteration_*"))] if trace["failed"] else []
        ):
            ranking = current / "localization.json"
            if ranking.exists():
                extra = read(ranking)
                suspects.extend(extra["suspects"])
                for label, attempt in extra["evidence"]["attempts"].items():
                    events.update(
                        {label + ":" + k: v for k, v in attempt["events"].items()}
                    )
            for record in sorted(current.glob("attempt_*/result.json")):
                attempt = str(record.parent.relative_to(out))
                fix = read(record.parent / "proposal.json")
                attempts.append(
                    {
                        "id": attempt,
                        "eligible": attempt in eligible,
                        "stage": fix["stage"],
                        "location": fix["location"],
                        "proposal": fix["proposal"],
                        "outcome": read(record)["outcome"],
                    }
                )
        winner = next((a for a in attempts if a["eligible"]), None)
        winner = winner or next(
            (a for a in attempts if a["outcome"] in ("passed", "recovered")), None
        )
        suspect = next(
            (s for s in suspects if winner and s["location"] == winner["location"]), {}
        )
        rows.append(
            {
                "name": name,
                "id": key,
                "checks": checks,
                "attempts": attempts,
                "fix": eligible.get(winner["id"]) if winner else None,
                "cause": suspect.get("reason", ""),
                "solution": winner["proposal"] if winner else "",
                "prevention": False,
                "requests": trace["requests"],
                "actual": trace["actual"],
                "events": events,
                "suspects": suspects,
                "failed": trace["failed"],
            }
        )
    return rows


def detect(root, emit):
    from rca import anomalies, lambdamart, run

    emit("Collecting sandbox traces")
    live = production()
    require(live["healthy"], "No running PROD container")
    base = live["image"]
    programs = embedded(base)
    write(
        root / "manifest.json", dict(read(root / "manifest.json"), baseline_image=base)
    )
    if programs:
        write(root / "baseline-programs.json", programs)
        os.environ["RETAIL_PROGRAMS"] = str(root / "baseline-programs.json")
    run.capture(root / runs.CAPTURE)
    os.environ.pop("RETAIL_PROGRAMS", None)
    anomalies.build(root)
    emit("Running deterministic checks and DeepInfra judge")
    with subprocess.Popen(
        [sys.executable, "-m", "rca.detection.run", str(root)],
        cwd=STORE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        for line in process.stdout:
            if line.startswith(("deterministic execution_", "lm_judge execution_")):
                emit(line.strip())
        require(process.wait() == 0, "Detection incomplete")
    emit("Ranking locations with LambdaMART")
    lambdamart.benchmark(root, RCA / "reference_data/v1")


def retry_ranking(out, key, model, api_key):
    from rca import localize

    root = out / key
    source = read(runs.rankings(out) / (key + ".json"))
    number = 1 + len(list(root.glob("iteration_*")))
    require(number < MAX_ROUNDS and source["suspects"], "No further rounds available")
    prior, rankings = history(root, source, number)
    require(
        not any(a["passed"] for a in prior["attempts"].values()), "Fix already passed"
    )
    used = {s["location"] for group in rankings for s in group}
    remaining = [
        k
        for k, event in source["events"].items()
        if k not in used and event["stage"] != "Request"
    ]
    require(len(remaining) >= 3, "No further locations available")
    prior.update(
        rankings=rankings,
        events=source["events"],
        expected=source["expected"],
        candidates=remaining,
    )
    suspects = localize.revisit(prior, model, api_key)
    folder = directory(root, number + 1)
    folder.mkdir()
    write(
        folder / "localization.json",
        {
            "iteration": number + 1,
            "suspects": suspects,
            "candidates": remaining,
            "evidence": prior,
        },
    )
    return number + 1


def attempts(root, emit, retry=None):
    from rca.detection.judge import settings
    from rca.experiments import capture, propose

    model, api_key = settings()
    out = experiment(root)
    previous = read(out / "manifest.json") if (out / "manifest.json").exists() else None
    if previous and not previous["complete"]:
        meta = previous
        iteration = meta["iteration"]
        retry = meta.get("retry")
    elif retry:
        emit("Ranking untried locations", scenario=retry)
        iteration = retry_ranking(out, retry, model, api_key)
        meta = read(out / "manifest.json")
    else:
        iteration = 1
        out.mkdir(parents=True, exist_ok=True)
        meta = {
            "source_run": root.name,
            "localizer": LOCALIZER,
            "model": model,
            "scope": "benchmark",
            "protocol": PROTOCOL,
            "frozen": {},
        }
    if retry:
        meta.setdefault("initial_scope", meta["scope"])
        meta["scope"] = "all"
    meta.update(iteration=iteration, retry=retry, complete=False)
    write(out / "manifest.json", meta)
    emit("Generating and validating correction programs")
    # Only the requested case has a new ranking. Other completed rounds are frozen.
    propose.generate(out, iteration)
    jobs = [
        job
        for job in capture.jobs(out, iteration=iteration)
        if not retry or f"execution_{job[1]:02}" == retry
    ]
    with ProcessPoolExecutor(max_workers=3) as pool:
        # Ordered results keep the active scenario stable while subsequent
        # independent fixture processes start in parallel.
        groups = {}
        for job in jobs:
            groups.setdefault(job[1], []).append(job)
        tasks = [(n, pool.submit(replay_group, group)) for n, group in groups.items()]
        for n, task in tasks:
            emit("Replaying and auditing corrections", scenario=f"execution_{n:02}")
            task.result()
    meta = read(out / "manifest.json")
    meta["scope"] = meta.pop("initial_scope", meta["scope"])
    meta["complete"] = True
    write(out / "manifest.json", meta)


def replay_group(group):
    from rca.detection.judge import settings
    from rca.experiments import audit, capture, fidelity, report

    model, api_key = settings()
    for job in group:
        path, n, correction, _ = job
        key = f"execution_{n:02}"
        out = next(p for p in path.parents if p.name == LOCALIZER)
        if (path / "result.json").exists():
            continue
        capture.replay(job)
        audit.audit(path / "execution.json", model, api_key)
        trace = read(runs.rankings(out) / (key + ".json"))
        if correction:
            if read(path / "workflow.json")["actual"] == trace["expected"]:
                control = path / "regression"
                capture.replay((control, 1, read(path / "correction.json"), 0))
                audit.audit(control / "execution.json", model, api_key)
            fidelity.assess(path, model, api_key)
        report.column(path, n, trace)


def validate_selection(root, ids):
    available = fixes(root)
    require(ids and all(i in available for i in ids), "Ineligible selection")
    require(
        len({available[i]["scenario"] for i in ids}) == len(ids),
        "Select one fix per case",
    )
    return [available[i] for i in ids]


def check_one(root, attempt):
    try:
        record = verify(root, attempt)
        meta = read(record / "manifest.json")
        return {
            "id": attempt,
            "record": str(record.relative_to(root)),
            "status": meta["status"],
            "checks": {k: meta.get(k) for k in ("independent", "injected", "healthy")},
        }
    except (ValueError, KeyError, OSError):
        return {"id": attempt, "status": "blocked"}


def check(root, ids, emit):
    requested = validate_selection(root, ids)
    rows = []
    with ProcessPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(check_one, root, fix["id"]) for fix in requested]
        for fix, task in zip(requested, tasks):
            emit(
                "Checking replay, independent inputs and healthy control",
                scenario=fix["scenario"],
                count=len(rows),
                total=len(ids),
            )
            rows.append(task.result())
    return rows


def build(root, records, image, version, emit):
    require(project().current() == image, "Stale PROD baseline")
    original = read(root / "manifest.json").get("baseline_image")
    if original and original != image:
        emit("Rechecking the selected fixes against the updated PROD baseline")
    # A packaging retry can reuse a complete replay of these exact immutable checks.
    checks = [str(record.relative_to(root)) for record in records]
    for proof in (root / runs.VERIFICATION / "application").glob(
        "*/baseline-binding.json"
    ):
        folder = proof.parent
        meta = read(folder / "manifest.json")
        binding = read(proof)
        if (
            meta["checks"] == checks
            and binding["image"] == image
            and binding["manifest"] == digest(meta)
            and binding["results"] == digest(read(folder / "results.json"))
            and meta["baseline"] == application.fingerprint()
        ):
            break
    else:
        emit("Comparing all workflows with and without selected programs")
        folder = application.replay(
            root, records, list(range(1, len(names) + 1)), workers=3
        )
    require(
        read(folder / "manifest.json")["status"] == "sandbox_passed",
        "Application checks require review",
    )
    emit("Binding verification to the running image")
    bind(folder, project(image))
    emit("Building and testing the combined candidate")
    # Docker COPY preserves permissions. Its non-root runtime must read programs.json.
    # This is a dedicated worker, and the build context is a private temp directory.
    previous = os.umask(0o022)
    try:
        path = prepare(folder, image, version)
    finally:
        os.umask(previous)
    return read(path / "manifest.json")
