"""Run both Step 2 detectors on saved records, independently of the experiment plan."""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import metrics
from .capture import read, write
from ..detection import judge
from ..detection.checks import detect


@metrics.experiment(lambda path, *args: path.parent)
def audit(path, model, key):
    target = path.parent / "detection.json"
    if target.exists():
        return
    turns = read(path)["turns"]
    usage = []
    verdicts = judge.judge(turns, model, key, usage)
    write(target, dict(deterministic=detect(turns), judge=verdicts, model=model, usage=usage))
    print(path.parent, flush=True)


if __name__ == "__main__":
    model, key = judge.settings()
    out = Path(sys.argv[1])
    records = [p.with_name("execution.json") for p in out.glob("execution_*/**/workflow.json")
               if p.parent.name in ("original", "regression", "prevention_check")
               or p.parent.name.startswith("attempt_")]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda f: audit(f, model, key), records))
