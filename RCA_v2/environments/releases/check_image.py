"""Run inside the pinned image, with no network or mounted host paths."""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from rca.verification.application import SCENARIOS, evaluate, fingerprint
from rca.verification.runtime import RELEASE


def check(number):
    return evaluate(Path("/app/output") / f"execution_{number:02}", number)


if __name__ == "__main__":
    numbers = range(1, len(SCENARIOS) + 1)
    with ProcessPoolExecutor(max_workers=2) as pool:
        results = {f"execution_{i:02}": r for i, r in zip(numbers, pool.map(check, numbers))}
    programs = json.loads(RELEASE.read_text()) if RELEASE.exists() else []
    print("CHECK", json.dumps(dict(results=results, programs=programs, source=fingerprint())))
