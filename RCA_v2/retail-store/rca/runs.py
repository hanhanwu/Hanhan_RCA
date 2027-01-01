"""Shared run layout. Only the root manifest and HTML reports are public."""
import json
from datetime import datetime, timezone
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[2] / "output"
CAPTURE = "step1_execution_traces"
DETECTION = "step2_failure_detection"
LOCALIZATION = "step3_fault_localization"
EXPERIMENTS = "step4_iterative_experiments"
REPAIRS = "step5_persistent_fixes"
VERIFICATION = "step6_verification"
RELEASES = "step7_releases"
LLM = "model1_llm"


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text())


def create(output=OUTPUT):
    root = output / datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S.%fZ")
    root.mkdir(parents=True)
    write(root / "manifest.json", dict(run_id=root.name, layout_version=1))
    return root


def latest(step, output=OUTPUT):
    folders = [p.parent for p in output.glob(f"*/{step}/manifest.json") if not p.relative_to(output).parts[0].startswith(".")]
    if not folders:
        raise FileNotFoundError(f"No local {step} runs under {output}")
    return max(folders)


def root_for(folder):
    if folder.name in (CAPTURE, DETECTION):
        return folder.parent
    if folder.parent.name in (LOCALIZATION, EXPERIMENTS):
        return folder.parents[1]
    raise ValueError(f"Unexpected step directory {folder}")


def rankings(experiment):
    return root_for(experiment.resolve()) / LOCALIZATION / experiment.name


def reuse(source, method=None):
    """Start a separate experiment without overwriting the recorded inputs."""
    from shutil import copytree

    folders = [Path(CAPTURE)]
    if method:
        folders.extend([Path(DETECTION), Path(LOCALIZATION) / method])
    for step in folders:
        if not read(source / step / "manifest.json")["complete"]:
            raise ValueError(f"Incomplete input {step}")
    root = create(source.parent)
    meta = read(root / "manifest.json")
    meta.update(reused_from=source.name, reused_steps=list(map(str, folders)))
    write(root / "manifest.json", meta)
    for step in folders:
        copytree(source / step, root / step)
        path = root / step / "metrics.json"
        if path.exists():
            write(path, dict(read(path), run_id=root.name, reused_from=source.name))
    if (source / "metrics.json").exists():
        saved = read(source / "metrics.json")
        steps = {k: v for k, v in saved["steps"].items() if k in meta["reused_steps"]}
        write(root / "metrics.json", dict(run_id=root.name, steps=steps, comparison={}))
    return root
