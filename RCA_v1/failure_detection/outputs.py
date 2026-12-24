"""Paired outputs for the detection and inference stages."""
import json
from pathlib import Path


def write_results(path: Path, rows, *, progress=True):
    """Reserve both files before consuming rows, which can trigger paid calls."""
    pretty = path.with_suffix(".pretty.json")
    if pretty.exists() or pretty == path:
        raise FileExistsError(pretty)
    results = []
    with path.open("x") as stream, pretty.open("x") as formatted:
        for row in rows:
            print(json.dumps(row), file=stream, flush=True)
            results.append(row)
            if progress:
                print(row["case"], row.get("evaluation_error", row.get("status", "validated")), flush=True)
        print(json.dumps(results, indent=2), file=formatted)
    return results
