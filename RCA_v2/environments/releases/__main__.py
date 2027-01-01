"""Local operator commands for a simulated retail release."""
import argparse
import json
from pathlib import Path

from .cleanup import maintain, stats
from .history import history

from .deploy import Project, promote, rollback
from .prepare import HERE, IMAGE, bind, prepare, require, runs
from .rehearse import exercise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("rehearse", "prepare", "promote", "rollback"):
        cmd = commands.add_parser(action)
        cmd.add_argument("folder", type=Path)
        if action in ("rehearse", "prepare"):
            cmd.add_argument("--baseline", required=True)
            cmd.add_argument("--version", required=True)
        else:
            cmd.add_argument("--approve-image", required=True)
    for action in ("finish", "restore", "cleanup", "storage-stats", "history"):
        cmd = commands.add_parser(action)
        if action in ("finish", "restore"):
            cmd.add_argument("run", type=Path)
        else:
            cmd.add_argument("--output", type=Path, default=runs.OUTPUT)
        if action in ("finish", "cleanup"):
            cmd.add_argument("--dry-run", action="store_true")
        if action == "history":
            cmd.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not hasattr(args, "folder"):
        run = args.run.resolve() if hasattr(args, "run") else None
        output = run.parent if run else args.output.resolve(strict=True)
        if args.action == "storage-stats":
            result = stats(output)
        elif args.action == "history":
            live = Project(HERE.parent, "retail-rca", "local").current() if args.live else None
            result = history(output, live)
        else:
            result = maintain(args.action, output, run, getattr(args, "dry_run", False))
        print(json.dumps(result, indent=2))
        return
    folder = args.folder.resolve()
    if args.action == "rehearse":
        exercise(prepare(folder, args.baseline, args.version, rehearsal=True))
        return
    if args.action == "prepare":
        require(IMAGE.fullmatch(args.baseline), "Use the full local image ID")
        project = Project(HERE.parent, "retail-rca", args.baseline)
        bind(folder, project)
        prepare(folder, args.baseline, args.version)
        return
    meta = runs.read(folder / "manifest.json")
    require(folder.parent.name == runs.RELEASES and folder.name == meta["version"],
            "Expected a release directory")
    project = Project(HERE.parent, "retail-rca", meta["baseline"])
    if args.action == "promote":
        promote(project, folder, args.approve_image)
    else:
        rollback(project, folder, args.approve_image)


if __name__ == "__main__":
    main()
