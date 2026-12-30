"""Generate independent detection artifacts from a complete Step 1 capture."""
import argparse
import json
import re
from pathlib import Path

from .. import metrics, runs
from ..runs import write as save

from ..evidence import check_evidence
from . import judge


def load(source):
    manifest = json.loads((source / "manifest.json").read_text())
    if manifest["schema_version"] != 4 or not manifest["complete"]:
        raise ValueError("Need complete schema 4 input")
    records = {}
    for item in manifest["executions"]:
        path = source / item["file"]
        if not re.fullmatch(r"executions/execution_\d+\.json", item["file"]) or path.resolve() != path:
            raise ValueError("Unexpected input path")
        record = json.loads(path.read_text())
        if record["execution_id"] != path.stem or path.stem in records or len(record["turns"]) != item["turns"]:
            raise ValueError("Invalid execution")
        check_evidence(record)
        records[path.stem] = record["turns"]
    if not records:
        raise ValueError("Empty capture")
    return records


def main():
    from .checks import detect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path)
    root = parser.parse_args().root
    source = root.resolve() / runs.CAPTURE if root else runs.latest(runs.CAPTURE)
    records = load(source)
    model, key = judge.settings()
    run = source.parent.name
    out = source.parent / runs.DETECTION
    print(out, flush=True)
    for method in ("deterministic", "lm_judge"):
        (out / method).mkdir(parents=True, exist_ok=True)
    meta = dict(source_run=run, run_id=run, model=model, temperature=0,
                prompt_version=judge.VERSION, usage={}, errors=[], complete=False)
    manifest = out / "manifest.json"
    if manifest.exists():
        previous = runs.read(manifest)
        if previous["complete"] or previous["model"] != model or previous["prompt_version"] != judge.VERSION:
            raise ValueError("Refusing to replace completed or incompatible detection")
        meta["usage"] = previous["usage"]
    save(manifest, meta)
    for method in ("deterministic", "lm_judge"):
        for name, turns in records.items():
            if (out / method / f"{name}.json").exists():
                continue
            try:
                with metrics.measure(out, name, method):
                    if method == "deterministic":
                        results = detect(turns)
                    else:
                        results = judge.judge(turns, model, key, meta["usage"].setdefault(name, []))
                save(out / method / f"{name}.json", dict(execution_id=name, turns=results))
                print(method, name, flush=True)
            except Exception as exc:
                error = dict(method=method, execution_id=name, error=type(exc).__name__)
                meta["errors"].append(error)
                print(error, flush=True)
            save(manifest, meta)
    if meta["errors"]:
        raise SystemExit("Incomplete run, see manifest")
    meta["complete"] = True
    save(manifest, meta)


if __name__ == "__main__":
    main()
