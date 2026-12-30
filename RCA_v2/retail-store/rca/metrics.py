"""Local measurements for each run. Never persist prompts, replies or credentials."""
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from fcntl import LOCK_EX, flock
from functools import wraps
from time import perf_counter

from . import runs

_current = ContextVar("measurement", default=None)
FIELDS = ("latency_seconds", "input_tokens", "output_tokens", "api_calls", "fixture_calls", "cost_usd")


def charge(usage, model):
    for key in ("cost_usd", "cost", "estimated_cost"):
        if usage.get(key) is not None:
            return float(usage[key]), key
    try:
        rates = json.loads(os.getenv("RCA_PRICES_USD_PER_MILLION", "{}")).get(model)
    except (ValueError, AttributeError):
        return None, "unknown"
    if (isinstance(rates, dict) and all(isinstance(rates.get(k), (float, int)) and rates[k] >= 0
                                        for k in ("input", "output"))
            and all(usage.get(k) is not None for k in ("prompt_tokens", "completion_tokens"))):
        return (usage["prompt_tokens"] * rates["input"] +
                usage["completion_tokens"] * rates["output"]) / 1_000_000, "configured"
    return None, "unknown"


def api_call(model, usage):
    cost, source = charge(usage, model)
    return dict(model=model, input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"), cost_usd=cost,
                cost_source=source, api_calls=1, fixture_calls=0)


def usage_data(response):
    usage = getattr(response, "usage", None)
    return usage.model_dump() if hasattr(usage, "model_dump") else dict(usage or {})


def completion(**kwargs):
    import litellm

    calls = _current.get()
    if calls is None:
        return litellm.completion(**kwargs)
    try:
        response = litellm.completion(**kwargs)
    except Exception:
        calls.append(api_call(kwargs["model"], {}))
        raise
    calls.append(api_call(kwargs["model"], usage_data(response)))
    return response


def fixture(usage):
    calls = _current.get()
    if calls is not None:
        calls.append(dict(input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"),
                          fixture_calls=usage.get("model_calls"), api_calls=0, cost_usd=0,
                          cost_source="simulated"))


def total(rows, field):
    values = [r.get(field) for r in rows]
    return None if None in values else sum(values)


def totals(rows):
    return {field: total(rows, field) for field in FIELDS}


def compare(root, method):
    src = root / runs.LOCALIZATION / method
    if not (src / "manifest.json").exists():
        return None
    manifest = runs.read(src / "manifest.json")
    if not manifest["complete"]:
        return None
    failed = {k: data["suspects"] for k in manifest["executions"]
              if (data := runs.read(src / f"{k}.json"))["failed"]}
    if not failed:
        return None
    rows = []
    for folder in (root / runs.DETECTION, src):
        path = folder / "metrics.json"
        data = runs.read(path)["executions"] if path.exists() else {}
        rows.extend(data.get(k, {}) for k in failed)
    n = len(failed)
    result = dict(failed_executions=n, top1_pass_rate=None)
    for field in ("latency_seconds", "cost_usd"):
        value = total(rows, field)
        result["avg_" + field] = value / n if value is not None else None
    trials = root / runs.EXPERIMENTS / method
    hits = 0
    reused = []
    for name, suspects in failed.items():
        if not suspects:
            continue
        attempt = trials / name / "attempt_1"
        if not (attempt / "result.json").exists():
            if not manifest.get("reuse_first_attempts") or trials.exists():
                return result
            attempt = root / runs.EXPERIMENTS / runs.LLM / name / "attempt_1"
            baseline = root / runs.LOCALIZATION / runs.LLM / f"{name}.json"
            if not baseline.exists() or not (attempt / "result.json").exists():
                return result
            other, current = runs.read(baseline), runs.read(src / f"{name}.json")
            if (any(other[k] != current[k] for k in ("events", "requests", "actual", "expected"))
                    or not other["suspects"] or other["suspects"][0]["location"] != suspects[0]["location"]):
                return result
            reused.append(name)
        if runs.read(attempt / "proposal.json")["location"] != suspects[0]["location"]:
            raise ValueError(f"First attempt changed location for {name}")
        hits += runs.read(attempt / "result.json")["outcome"] == "passed"
    if reused:
        result.update(reused_from=runs.LLM, reused_attempts=reused)
    result.update(top1_passes=hits, top1_pass_rate=hits / n)
    return result


def update(folder, operations):
    """Caller holds the run lock. Durations sum active work, excluding gaps between commands."""
    root = runs.root_for(folder)
    executions = {}
    for name, records in operations.items():
        executions[name] = dict(**totals(records), operations=records)
        attempts = {}
        for entry in records:
            parts = entry["operation"].split("/")
            for index, part in enumerate(parts):
                if part.startswith("attempt_"):
                    attempts.setdefault("/".join(parts[:index+1]), []).append(entry)
                    break
        if attempts:
            executions[name]["attempts"] = {k: totals(v) for k, v in attempts.items()}
    summary = totals(executions.values())
    summary["executions"] = len(executions)
    for field in ("latency_seconds", "cost_usd"):
        value = summary[field]
        summary["avg_" + field] = value / len(executions) if executions and value is not None else None
    runs.write(folder / "metrics.json", dict(run_id=root.name, summary=summary, executions=executions))
    path = root / "metrics.json"
    data = runs.read(path) if path.exists() else dict(run_id=root.name, steps={}, comparison={})
    data["steps"][str(folder.relative_to(root))] = summary
    if folder.parent.name in (runs.LOCALIZATION, runs.EXPERIMENTS):
        data["comparison"][folder.name] = compare(root, folder.name)
    runs.write(path, data)


def record(folder, name, entry=None):
    root = runs.root_for(folder)
    with (root / ".metrics.lock").open("a") as lock:
        flock(lock, LOCK_EX)
        path = folder / "metrics.json"
        saved = runs.read(path)["executions"] if path.exists() else {}
        operations = {k: v["operations"] for k, v in saved.items()}
        if entry is not None:
            operations.setdefault(name, []).append(entry)
        update(folder, operations)


@contextmanager
def measure(folder, name, operation):
    calls = []
    token = _current.set(calls)
    start = perf_counter()
    status = "interrupted"
    try:
        yield
        status = "complete"
    finally:
        elapsed = perf_counter() - start
        _current.reset(token)
        entry = totals(calls)
        entry.update(operation=operation, status=status, latency_seconds=elapsed, calls=calls)
        record(folder, name, entry)


def experiment(path_for):
    """Attribute thread and process worker calls to their execution and attempt."""
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            path = path_for(*args).resolve()
            folder = next((p for p in path.parents if p.parent.name == runs.EXPERIMENTS), None)
            if folder is None or _current.get() is not None:
                return fn(*args, **kwargs)
            name, *parts = path.relative_to(folder).parts
            with measure(folder, name, "/".join([*parts, fn.__name__])):
                return fn(*args, **kwargs)
        return wrapped
    return decorate
