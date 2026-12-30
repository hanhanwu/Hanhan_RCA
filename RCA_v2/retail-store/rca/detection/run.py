"""Generate independent detection artifacts from a complete Step 1 capture."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from ..evidence import check_evidence
from . import judge

OUTPUT = Path(__file__).resolve().parents[3] / "output"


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


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def main():
    from .checks import detect

    source = max((OUTPUT / "step1_execution_traces").glob("*/manifest.json")).parent
    records = load(source)
    model, key = judge.settings()
    run = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S.%fZ")
    out = OUTPUT / "step2_failure_detection" / run
    print(out, flush=True)
    for method in ("deterministic", "lm_judge"):
        (out / method).mkdir(parents=True)
    meta = dict(source_run=source.name, run_id=run, model=model, temperature=0,
                prompt_version=judge.VERSION, usage={}, errors=[], complete=False)
    manifest = out / "manifest.json"
    save(manifest, meta)
    for method in ("deterministic", "lm_judge"):
        for name, turns in records.items():
            try:
                if method == "deterministic":
                    results = detect(turns)
                else:
                    meta["usage"][name] = []
                    results = judge.judge(turns, model, key, meta["usage"][name])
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
