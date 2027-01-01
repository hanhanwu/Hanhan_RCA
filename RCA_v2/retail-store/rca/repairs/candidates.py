"""Read Step 4 evidence for the Prepare Fixes screen without starting a repair."""
import re
from pathlib import Path

from .. import runs
from ..experiments.agent import digest

LOCALIZER = "model4_lambdamart"
PROPOSAL = re.compile(r"(execution_[0-9]+)/(?:iteration_[0-9]+/)?attempt_[0-9]+/proposal.json")


def _record(path):
    try:
        data = runs.read(path)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Missing or unreadable {path.name}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Invalid {path.name}")
    return data


def _passed(result):
    return (result.get("outcome") == "passed" and result.get("passed") is True
            and result.get("unsupported") is False and result.get("errors") == {}
            and result.get("unverifiable") == [])


def _check(folder, frozen):
    result = _record(folder / "result.json")
    if result.get("outcome") == "recovered":
        return "review", "Recovery requires separate review"
    if result.get("outcome") == "failed":
        return "excluded", "Step 4 failed"
    if not _passed(result):
        return "review", "Missing or inconsistent Step 4 pass"
    if result.get("regression") is not True or not _passed(_record(folder / "regression/result.json")):
        return "review", "Healthy control did not pass"

    proposal = _record(folder / "proposal.json")
    correction = _record(folder / "correction.json")
    if digest(proposal) != frozen or correction.get("proposal_digest") != frozen:
        return "review", "Frozen proposal mismatch"
    for key in ("location", "stage", "proposal"):
        value = proposal.get(key)
        if not isinstance(value, str) or not value.strip() or correction.get(key) != value:
            return "review", f"Missing or inconsistent {key}"
    operations = _record(folder / "audit.json").get("operations")
    if (result.get("no_effect") is not False or not correction.get("source")
            or not isinstance(operations, list) or not operations):
        return "review", "No confirmed intervention effect"
    return "eligible", "Step 4 and healthy control passed"


def candidates(run: Path):
    """Return one row per investigated scenario, retaining every eligible attempt.

    Attempt IDs are relative to the Model 4 directory and include later iterations.
    The caller owns selection. Eligibility only applies to Step 5.
    """
    root = run / runs.EXPERIMENTS / LOCALIZER
    manifest = _record(root / "manifest.json")
    if (manifest.get("complete") is not True or manifest.get("localizer") != LOCALIZER
            or manifest.get("source_run") != run.name):
        raise ValueError("Expected a completed Model 4 experiment for this run")
    frozen = manifest.get("frozen")
    if not isinstance(frozen, dict) or not frozen:
        raise ValueError("Missing frozen proposals")

    scenarios = {}
    for path, expected in sorted(frozen.items()):
        match = PROPOSAL.fullmatch(path)
        if not match:
            raise ValueError(f"Invalid frozen proposal path: {path}")
        folder = Path(path).parent
        try:
            status, reason = _check(root / folder, expected)
        except ValueError as exc:
            status, reason = "review", str(exc)
        scenarios.setdefault(match[1], []).append(
            dict(attempt=str(folder), status=status, reason=reason)
        )

    rows = []
    for execution, attempts in scenarios.items():
        priority = ("eligible", "review", "excluded")
        summary = min(attempts, key=lambda a: priority.index(a["status"]))
        rows.append(dict(run_id=run.name, localizer=LOCALIZER, execution_id=execution,
                         status=summary["status"], reason=summary["reason"], attempts=attempts))
    return rows
