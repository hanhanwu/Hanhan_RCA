"""Local operator commands for a simulated retail release."""
import argparse
from pathlib import Path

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
    args = parser.parse_args()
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
