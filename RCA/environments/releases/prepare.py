"""Build an immutable local release image and compare it with a pinned baseline."""
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from tempfile import TemporaryDirectory
from uuid import uuid4

from rca import runs
from rca.experiments.agent import digest
from rca.verification.application import SCENARIOS, compare, fingerprint, selected
from rca.verification.runtime import Runtime

HERE = Path(__file__).resolve().parent
IMAGE = re.compile(r"sha256:[a-f0-9]{64}")


def command(*args, data=None):
    return subprocess.run(args, input=data, check=True, text=True, stdout=subprocess.PIPE).stdout.strip()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def selection(folder):
    folder = folder.resolve()
    run = folder.parents[2]
    require(folder.parent == run / runs.VERIFICATION / "application", "Invalid Step 5 directory")
    meta = runs.read(folder / "manifest.json")
    require(meta["status"] == "sandbox_passed" and meta["run_id"] == run.name, "Incomplete sandbox run")
    records = [(run / name).resolve() for name in meta["checks"]]
    require(all(p.is_relative_to(run / runs.VERIFICATION) for p in records), "Unexpected record")
    programs = selected(run, records)
    require(programs == runs.read(folder / "programs.json") and digest(programs) == meta["programs_digest"],
            "Program selection changed")
    targets = {runs.read(p / "manifest.json")["attempt"].split("/")[0] for p in records}
    require(len(targets) == len(records), "Select only one check per scenario")
    return meta, programs, targets


def clean_commit():
    require(not command("git", "status", "--porcelain", "--", str(HERE.parents[1])),
            "Commit or isolate local changes before binding PROD")
    return command("git", "rev-parse", "HEAD")


def bind(folder, project):
    """Create a new local baseline attestation, never promote a historical pass alone."""
    meta, _, targets = selection(folder)
    source = fingerprint()
    commit = clean_commit()
    require(project.current() == project.base, "Stale PROD baseline")
    require(meta["baseline"] == source, "Repeat Step 5 on the current source")
    rows = runs.read(folder / "results.json")
    statuses = evaluate({k: v["baseline"] for k, v in rows.items()},
                        {k: v["candidate"] for k, v in rows.items()}, targets)
    require(not set(statuses.values()) & {"review", "regression"}, "Application checks failed")
    actual = command("docker", "run", "--rm", "--network", "none", project.base, "python",
                     "-c", "from rca.verification.application import fingerprint; "
                     "import json; print(json.dumps(fingerprint()))")
    require(json.loads(actual) == source, "PROD image differs from the verified source")
    proof = dict(image=project.base, git_commit=commit, manifest=digest(meta), results=digest(rows))
    runs.write(folder / "baseline-binding.json", proof)


def embedded(image):
    text = command("docker", "run", "--rm", "--network", "none", image, "python", "-c",
                   "from pathlib import Path; p=Path('/opt/retail/programs.json'); "
                   "print(p.read_text() if p.exists() else '[]')")
    return json.loads(text)


def build(base, programs):
    # A temporary build tag refers to a local image ID. Check the inherited layers too.
    tag = "hanhan-rca:base-" + uuid4().hex
    command("docker", "tag", base, tag)
    try:
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "Dockerfile").write_text(
                f"FROM {tag}\nCOPY programs.json /opt/retail/programs.json\n")
            runs.write(path / "programs.json", programs)
            image = command("docker", "build", "--network=none", "-q", tmp)
    finally:
        command("docker", "image", "rm", tag)
    original, candidate = json.loads(command("docker", "image", "inspect", base, image))
    require(candidate["RootFS"]["Layers"][:-1] == original["RootFS"]["Layers"], "Unexpected base")
    return image


def check_image(image, on_checked=None):
    args = ["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "-e", "RETAIL_DEPLOYMENT=sandbox",
            image, "python", "-c", (HERE / "check_image.py").read_text()]
    result = None
    with subprocess.Popen(args, stdout=subprocess.PIPE, text=True) as process:
        for line in process.stdout:
            if line.startswith("CHECKED ") and on_checked:
                on_checked()
            elif line.startswith("CHECK "):
                result = json.loads(line.removeprefix("CHECK "))
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, args)
    require(result is not None, "Missing image check results")
    return result


def evaluate(before, after, targets):
    keys = {f"execution_{n:02}" for n in range(1, len(SCENARIOS)+1)}
    require(set(before) == set(after) == keys and targets and targets <= keys, "Incomplete suite")
    return {k: compare(before[k], after[k], k in targets) for k in sorted(keys)}


def prepare(folder, base, version, *, rehearsal=False, progress=None):
    require(IMAGE.fullmatch(base), "Pin the baseline image ID")
    require(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", version), "Invalid version")
    meta, additions, targets = selection(folder)
    source = fingerprint()
    if not rehearsal:
        proof = runs.read(folder / "baseline-binding.json")
        require(proof == dict(image=base, git_commit=clean_commit(), manifest=digest(meta),
                              results=digest(runs.read(folder / "results.json"))),
                "Step 5 lacks current release evidence")
    existing = embedded(base)
    programs = list(Runtime(existing + additions).programs.values())
    require(programs != existing, "No new programs")
    dest = folder.resolve().parents[2] / runs.RELEASES / version
    if rehearsal:
        dest = dest.parent / "rehearsals" / uuid4().hex / version
    dest.mkdir(parents=True)
    manifest = dict(version=version, baseline=base, checks=meta["checks"], source=source,
                    programs_digest=digest(programs), rehearsal=rehearsal, status="checking",
                    git_commit=command("git", "rev-parse", "HEAD"))
    if not rehearsal:
        manifest.update(binding=proof, application_check=folder.name)
    print(dest, flush=True)
    runs.write(dest / "programs.json", programs)
    runs.write(dest / "manifest.json", manifest)
    try:
        image = build(base, programs)
        manifest["image"] = image
        tests = command("docker", "run", "--rm", "--network", "none", "-e",
                        "PARLANT_HOME=/state/parlant", image, "python", "-m", "pytest",
                        "-o", "asyncio_mode=auto", "-p", "no:cacheprovider", "-q",
                        "tests/test_runtime_programs.py", "tests/test_verification.py")
        manifest["runtime_tests"] = tests.splitlines()[-1]
        print(image, flush=True)
        lock = Lock()
        completed = 0

        def checked():
            nonlocal completed
            with lock:
                completed += 1
                if progress:
                    progress(completed, 2 * len(SCENARIOS))

        with ThreadPoolExecutor(max_workers=2) as pool:
            old, new = pool.map(check_image, [base, image], [checked, checked])
        require(old["source"] == new["source"] == source, "Source or dependency drift")
        require(old["programs"] == existing and new["programs"] == programs, "Program drift")
        results = evaluate(old["results"], new["results"], targets)
        runs.write(dest / "checks.json", dict(before=old, after=new, outcomes=results))
        require(not set(results.values()) & {"review", "regression"}, "Release checks failed")
        manifest["checks_digest"] = digest(runs.read(dest / "checks.json"))
        manifest["status"] = "verified"
    except Exception as exc:
        manifest.update(status="blocked", error=str(exc))
        raise
    finally:
        runs.write(dest / "manifest.json", manifest)
    return dest
