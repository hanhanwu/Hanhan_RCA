"""Run inside the pinned image, with no network or mounted host paths."""
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path

from rca.verification.application import SCENARIOS, evaluate, fingerprint
from rca.verification.runtime import RELEASE


def check(number):
    return evaluate(Path("/app/output") / f"execution_{number:02}", number)


if __name__ == "__main__":
    numbers = range(1, len(SCENARIOS) + 1)
    order = sorted(numbers, key=lambda i: -len(SCENARIOS[i - 1].turns))
    results = {}
    with ProcessPoolExecutor(max_workers=3) as pool:
        pending = {pool.submit(check, i): i for i in order}
        for future in as_completed(pending):
            number = pending[future]
            results[f"execution_{number:02}"] = future.result()
            print("CHECKED", number, flush=True)
    results = dict(sorted(results.items()))
    programs = json.loads(RELEASE.read_text()) if RELEASE.exists() else []
    print("CHECK", json.dumps(dict(results=results, programs=programs, source=fingerprint())))
