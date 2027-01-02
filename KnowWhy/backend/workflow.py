"""Run mutations only in a dedicated worker process. Never accept a client path."""

import os
import sys
from multiprocessing import get_context
from contextlib import redirect_stdout
import subprocess
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait

from rca import runs
from rca.experiments.agent import PROTOCOL, digest
from rca.experiments.decision import directory, history
from rca.repairs.candidates import LOCALIZER, candidates
from rca.verification import application
from releases import deploy
from releases.history import history as release_history
from releases.prepare import bind, embedded, prepare, require

from scripts.export import names

from . import ENV, RCA, WORK
from .readiness import ensure_production
from .verification import verify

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
    from rca import anomalies, lambdamart

    from .detection import pipeline

    emit("Checking PROD")
    base = ensure_production(project(), emit)
    emit("Collecting sandbox traces")
    programs = embedded(base)
    write(
        root / "manifest.json", dict(read(root / "manifest.json"), baseline_image=base)
    )
    if programs:
        # Match the immutable image, including after a rollback. releases()
        # verifies the checks digest before exposing a verified release.
        release = next(
            (r for r in releases()["releases"]
             if r.get("image") == base and r["status"] == "verified"),
            None,
        )
        require(release is not None, "Missing verified PROD baseline")
        checked = read(WORK / release["run"] / release["path"] / "checks.json")["after"]
        require(checked["programs"] == programs, "PROD programs changed")
        faults = {k: v["faults"] for k, v in checked["results"].items()}
        require(set(faults) == {f"execution_{i:02}" for i in range(1, len(names)+1)},
                "Incomplete PROD baseline")
        write(root / "baseline-faults.json", faults)
        write(root / "baseline-programs.json", programs)
        os.environ["RETAIL_PROGRAMS"] = str(root / "baseline-programs.json")
    try:
        pipeline(root, emit)
    finally:
        os.environ.pop("RETAIL_PROGRAMS", None)
    anomalies.build(root)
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

    from .corrections import execute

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
    execute(out, meta, model, api_key, emit)
    meta = read(out / "manifest.json")
    meta["scope"] = meta.pop("initial_scope", meta["scope"])
    meta["complete"] = True
    write(out / "manifest.json", meta)


def validate_selection(root, ids):
    available = fixes(root)
    require(ids and all(i in available for i in ids), "Ineligible selection")
    require(
        len({available[i]["scenario"] for i in ids}) == len(ids),
        "Select one fix per case",
    )
    return [available[i] for i in ids]


def check_one(root, attempt, fixtures):
    try:
        record = verify(root, attempt, fixtures)
        meta = read(record / "manifest.json")
        if meta["status"] == "benchmark_passed":
            try:
                application.selected(root, [record])
            except ValueError:
                return {
                    "id": attempt,
                    "status": "blocked",
                    "reason": "Incompatible with the PROD runtime",
                }
        return {
            "id": attempt,
            "record": str(record.relative_to(root)),
            "status": meta["status"],
            "checks": {k: meta.get(k) for k in ("independent", "injected", "healthy")},
        }
    except (ValueError, KeyError, OSError):
        return {"id": attempt, "status": "blocked"}


def worker_limit():
    return min(7, max(1, (os.cpu_count() or 2) // 2))


def check(root, ids, emit):
    validate_selection(root, ids)
    completed = {}
    remaining = iter(ids)
    limit = worker_limit()
    with (
        ProcessPoolExecutor(max_workers=min(limit, 2 * len(ids)), mp_context=get_context("spawn")) as fixtures,
        ThreadPoolExecutor(max_workers=min(limit, len(ids))) as pool,
    ):
        active = {}
        while len(completed) < len(ids):
            while len(active) < limit and (attempt := next(remaining, None)):
                active[pool.submit(check_one, root, attempt, fixtures)] = attempt
            emit(
                "Verifying fixes",
                count=len(completed),
                total=len(ids),
                verifying=list(active.values()),
                checks=list(completed.values()),
            )
            ready, _ = wait(active, return_when=FIRST_COMPLETED)
            for task in ready:
                attempt = active.pop(task)
                completed[attempt] = task.result()
    rows = [completed[attempt] for attempt in ids]
    emit(
        "Verification complete",
        count=len(rows),
        total=len(ids),
        verifying=[],
        checks=rows,
    )
    return rows


class ReplayProgress:
    """Read the pinned replay CLI's flushed comparison lines in this job process."""

    def __init__(self, emit, total):
        self.emit = emit
        self.total = total
        self.stream = sys.stdout
        self.line = ""
        self.finished = set()

    def write(self, text):
        self.line += text
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()
        fields = self.line.split()
        self.line = ""
        if len(fields) == 2 and fields[0].startswith("execution_") and fields[1] in {
            "repaired", "healthy", "existing_failure", "review", "regression"
        }:
            self.finished.add(fields[0])
            self.emit("Comparing workflows", buildProgress=[len(self.finished), self.total])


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
        numbers = sorted(
            range(1, len(names) + 1),
            key=lambda i: -len(application.SCENARIOS[i - 1].turns),
        )
        emit("Comparing workflows", buildProgress=[0, len(numbers)])
        with redirect_stdout(ReplayProgress(emit, len(numbers))):
            folder = application.replay(root, records, numbers, workers=worker_limit())
    require(
        read(folder / "manifest.json")["status"] == "sandbox_passed",
        "Application checks require review",
    )
    emit("Binding verification to the running image", buildProgress=None)
    bind(folder, project(image))

    def image_progress(done, total):
        emit("Building and testing the combined candidate", buildProgress=[done, total])

    image_progress(0, 2 * len(names))
    # Docker COPY preserves permissions. Its non-root runtime must read programs.json.
    # This is a dedicated worker, and the build context is a private temp directory.
    previous = os.umask(0o022)
    try:
        path = prepare(folder, image, version, progress=image_progress)
    finally:
        os.umask(previous)
    return read(path / "manifest.json")
