"""Local archive access. Public reports and release records keep their original paths."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

EVIDENCE = "evidence.zip"
LOGS = {"successful-logs.zip": 7, "failed-logs.zip": 30}
STEPS = {"step4_iterative_experiments", "step5_verification", "step5_persistent_fixes"}


def read_json(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        for step in path.parents:
            if step.name in STEPS and (step.parent / EVIDENCE).is_file():
                with ZipFile(step.parent / EVIDENCE) as archive:
                    try:
                        return json.loads(archive.read(path.relative_to(step.parent).as_posix()))
                    except KeyError:
                        break
        raise


def exists(path):
    if path.exists():
        return True
    try:
        read_json(path)
    except FileNotFoundError:
        return False
    return True


def files(root):
    for directory, dirs, names in os.walk(root, onerror=raise_error):
        for name in dirs + names:
            path = Path(directory, name)
            if path.is_symlink():
                raise ValueError(f"Unexpected link {path}")
        for name in names:
            yield Path(directory, name)


def raise_error(error):
    raise error


def validate(run):
    if run.is_symlink() or read_json(run / "manifest.json")["run_id"] != run.name:
        raise ValueError("Invalid run directory")
    models = [p / "manifest.json" for p in (run / "step4_iterative_experiments").iterdir()
              if p.is_dir() and not p.name.startswith(".")]
    for check in (run / "step5_verification").rglob("manifest.json"):
        if read_json(check).get("status") not in {"benchmark_passed", "needs_review", "sandbox_passed", "review"}:
            raise ValueError(f"Unfinished verification {check}")
    for release in (run / "step6_releases").rglob("manifest.json"):
        if read_json(release).get("status") == "checking":
            raise ValueError(f"Release verification in progress {release}")
    if not models or any(read_json(p).get("complete") is not True for p in models):
        raise ValueError("Finish all Step 4 experiments first")


def inventory(run):
    groups = {name: [] for name in (EVIDENCE, *LOGS)}
    for step in STEPS:
        root = run / step
        if not root.exists():
            continue
        if root.is_symlink():
            raise ValueError(f"Unexpected link {root}")
        for path in files(root):
            if path.name == "server.log":
                result = path.with_name("result.json")
                try:
                    passed = read_json(result).get("passed") is True
                except FileNotFoundError:
                    passed = False
                groups["successful-logs.zip" if passed else "failed-logs.zip"].append(path)
            elif path.suffix == ".json" and path.name not in {"manifest.json", "metrics.json"}:
                groups[EVIDENCE].append(path)
    return groups


def member(run, name):
    path = run / name
    parts = Path(name).parts
    if not parts or parts[0] not in STEPS or ".." in parts or path.resolve() != path:
        raise ValueError(f"Unsafe archive path {name}")
    return path


def verify(run, archive, *, originals=False, logs=False):
    names = archive.namelist()
    if len(names) != len(set(names)):
        raise ValueError("Duplicate archive entries")
    for name in names:
        path = member(run, name)
        if logs and path.name != "server.log":
            raise ValueError("Unexpected file in debug archive")
        data = archive.read(name)  # validates CRC
        if (originals or path.exists()) and data != path.read_bytes():
            raise ValueError(f"Changed original {name}")


def publish(run, target, paths):
    with NamedTemporaryFile(dir=run, delete=False) as temp:
        staged = Path(temp.name)
    try:
        with ZipFile(staged, "w", ZIP_DEFLATED, compresslevel=6) as archive:
            for path in paths:
                archive.write(path, path.relative_to(run))
        with ZipFile(staged) as archive:
            verify(run, archive, originals=True)
        os.link(staged, target)  # atomic publication, never replace an existing archive
    finally:
        staged.unlink(missing_ok=True)


def finish(run, dry_run=False):
    """Operator signals the whole run is idle. Safe to resume after interruption."""
    validate(run)
    groups = inventory(run)
    paths = [p for group in groups.values() for p in group]
    summary = dict(run=run.name, files=len(paths), bytes=sum(p.stat().st_size for p in paths))
    if dry_run:
        return summary
    for name, group in groups.items():
        target = run / name
        if target.is_symlink():
            raise ValueError("Unexpected archive link")
        if group and not target.exists():
            publish(run, target, group)
    # Check every archive before dropping any working copies.
    for name, group in groups.items():
        if (run / name).exists():
            with ZipFile(run / name) as archive:
                verify(run, archive, logs=name in LOGS)
                if any(p.relative_to(run).as_posix() not in archive.NameToInfo for p in group):
                    raise ValueError("New files found. Restore before continuing this run")
    validate(run)
    for name, group in groups.items():
        if group:
            with ZipFile(run / name) as archive:
                for path in group:
                    if path.read_bytes() == archive.read(path.relative_to(run).as_posix()):
                        path.unlink()
    return summary


def restore(run):
    """Reopen an idle run for writers that enumerate loose files."""
    validate(run)
    for name in (EVIDENCE, *LOGS):
        target = run / name
        if not target.exists():
            continue
        if target.is_symlink():
            raise ValueError("Unexpected archive link")
        with ZipFile(target) as archive:
            verify(run, archive, logs=name in LOGS)
            for key in archive.namelist():
                path = member(run, key)
                if not path.exists():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with NamedTemporaryFile(dir=path.parent) as dest:
                        dest.write(archive.read(key))
                        dest.flush()
                        os.link(dest.name, path)
            verify(run, archive, originals=True)
        target.unlink()
