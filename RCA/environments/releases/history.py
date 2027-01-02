"""Read-only projection of local release records. Never infer live state from a rehearsal."""
import json
from datetime import datetime
from zipfile import BadZipFile

from .prepare import digest, require, runs

SUCCEEDED = {"deployed", "restored", "rolled_back"}
STATUSES = SUCCEEDED | {"approved", "deployment_failed", "rollback_failed"}


def comparison(before, after):
    old, new = ({digest(p) for p in group} for group in (before, after))
    return dict(added=sorted(new - old), retained=sorted(old & new), removed=sorted(old - new))


def release(run, folder, rehearsal):
    meta = runs.read(folder / "manifest.json")
    require(meta["version"] == folder.name and meta["rehearsal"] is rehearsal, "Scope mismatch")
    row = dict(run=run.name, path=str(folder.relative_to(run)), version=folder.name,
               image=meta.get("image"), baseline=meta["baseline"], commit=meta.get("git_commit"),
               status=meta["status"], lineage=[], events=[])
    programs = runs.read(folder / "programs.json")
    require(digest(programs) == meta["programs_digest"], "Program digest mismatch")
    if meta["status"] == "verified":
        checks = runs.read(folder / "checks.json")
        require(digest(checks) == meta["checks_digest"] and checks["after"]["programs"] == programs,
                "Verification mismatch")
        row["changes"] = comparison(checks["before"]["programs"], programs)
    for name in meta["checks"]:
        record = run / name
        require(record.resolve() == record and record.is_relative_to(run / runs.VERIFICATION), "Invalid check path")
        check = runs.read(record / "manifest.json")
        spec = runs.read(record / "program.json")
        attempt = f'{check["localizer"]}/{check["attempt"]}'
        require(record.parent == run / runs.VERIFICATION / attempt and check["run_id"] == run.name,
                "Check source mismatch")
        source = run / runs.EXPERIMENTS / attempt
        require(source.resolve() == source and source.is_relative_to(run / runs.EXPERIMENTS),
                "Invalid attempt path")
        correction = runs.read(source / "correction.json")
        require(spec == dict(stage=correction["stage"], program=correction["program"])
                and spec in programs and digest(spec) == check["program_digest"]
                and check["status"] == "benchmark_passed", "Correction mismatch")
        row["lineage"].append(dict(step4=attempt, step5=name, program=check["program_digest"]))
    log = folder / "deployments.jsonl"
    if log.exists():
        for line in log.read_text().splitlines():
            event = json.loads(line)
            status = event["status"]
            expected = meta["baseline"] if status in {"restored", "rolled_back", "rollback_failed"} else meta["image"]
            require(status in STATUSES and event["image"] == expected and
                    datetime.fromisoformat(event["time"]).tzinfo is not None, "Invalid deployment event")
            require(event not in row["events"], "Duplicate deployment event")
            row["events"].append(event)
    return row


def history(output, live_image=None):
    output = output.resolve()
    prod, rehearsals, issues, events = [], [], [], []
    versions = set()
    for root in sorted(output.glob(f"*/{runs.RELEASES}")):
        if root.parent.name.startswith("."):
            continue
        for rehearsal, pattern in ((False, "*"), (True, "rehearsals/*/*")):
            for folder in sorted(root.glob(pattern)):
                if not folder.is_dir() or folder.name == "rehearsals":
                    continue
                try:
                    row = release(root.parent, folder, rehearsal)
                    if rehearsal:
                        rehearsals.append(row)
                        continue
                    prod.append(row)
                    require(folder.name not in versions, "Duplicate PROD version")
                    versions.add(folder.name)
                    events.extend(row["events"])
                except (OSError, ValueError, KeyError, TypeError, BadZipFile) as exc:
                    issues.append(dict(path=str(folder.relative_to(output)), reason=str(exc),
                                       rehearsal=rehearsal))
    events.sort(key=lambda e: datetime.fromisoformat(e["time"]))
    recorded = next((e["image"] for e in reversed(events) if e["status"] in SUCCEEDED), None)
    if any(not issue["rehearsal"] for issue in issues) or (events and events[-1]["status"] not in SUCCEEDED):
        recorded = None
    return dict(recorded_image=recorded, live_image=live_image,
                matches=live_image == recorded if live_image and recorded else None,
                releases=prod, rehearsals=rehearsals, issues=issues)
