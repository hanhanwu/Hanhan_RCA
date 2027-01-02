"""Finite query interpreter. Input is plain data, outputs are projections, never literals."""
RELATIONS = {
    "catalog": {"document"}, "commits": {"value", "version"}, "reads": {"value", "version"},
    "requests": {"id"}, **dict.fromkeys(("orders", "results", "history"),
                                        {"id", "item", "status", "eta", "revision", "result"}),
}
ACCESS = {
    "Policy retrieval": {"catalog"}, "Memory retrieval": {"commits"},
    "Exposed memory": {"commits", "reads"}, "Tool request": {"requests", "history"},
    "Tool result": {"orders"}, "Tool error": {"orders"},
    "Model input": {"catalog", "commits", "reads", "results", "orders"},
    "Draft": set(RELATIONS) - {"requests"}, "Review": set(RELATIONS) - {"requests"},
}


def validate(stage, program):
    if not isinstance(program, dict) or set(program) != {"read", "select", "when", "emit"}:
        raise ValueError("Must include read, select, when and emit")
    sources, fields = program["read"], program["emit"]
    for values in (sources, fields):
        if (not isinstance(values, list) or not 1 <= len(values) <= 10 or
                not all(type(x) is str for x in values) or len(set(values)) != len(values)):
            raise ValueError("Expected bounded lists of distinct field names")
    if len(sources) != 1:
        raise ValueError("read must contain EXACTLY ONE source, the one to copy from")
    if not set(sources) <= ACCESS.get(stage, set()):
        raise ValueError("Source unavailable at target stage")
    allowed = RELATIONS[sources[0]]
    if program["select"] not in ("last", "highest", "newest") or program["when"] not in (
            "different", "older", "empty", "timeout"):
        raise ValueError("Unknown selector or guard")
    if ("document" in allowed) != (program["select"] == "newest"):
        raise ValueError("Date selection required for documents only")
    if program["select"] == "highest" and "revision" not in allowed:
        raise ValueError("No revision field")
    if (program["when"] == "timeout") != (stage == "Tool error"):
        raise ValueError("Timeout guard is for Tool error only")
    if program["when"] == "older" and stage != "Tool result":
        raise ValueError("Revision comparison requires a tool result")
    if program["when"] == "empty" and stage != "Model input":
        raise ValueError("Empty payload guard requires Model input")
    extras = {"citation", "disclosure", "conflict"}
    if "result" in fields and (stage != "Model input" or sources != ["results"]):
        raise ValueError("Full payload requires a successful result at Model input")
    if not set(fields) <= allowed | extras or not (set(fields) & allowed):
        raise ValueError("Output fields must belong to runtime rows")
    required = {"Tool request": {"id"}, "Tool result": {"status", "eta", "revision"},
                "Memory retrieval": {"value", "version"}, "Exposed memory": {"value"},
                "Tool error": {"eta"}}.get(stage, set())
    if not required <= set(fields) or (stage == "Tool request" and fields != ["id"]):
        raise ValueError("Target requires " + ", ".join(sorted(required)))
    if stage in ("Draft", "Review", "Model input") and not set(fields) & {"document","value","eta","result"}:
        raise ValueError("Need a customer-facing value")
    return program


def project(stage, program, rows, *, empty=False, timeout=False, revision=None):
    validate(stage, program)
    guard = program["when"]
    if not rows or (guard == "empty" and not empty) or (guard == "timeout" and not timeout):
        return {}
    if program["select"] == "highest":
        row = max(rows, key=lambda r: r.get("revision") or 0)
    elif program["select"] == "newest":
        row = max(rows, key=lambda r: r["document"]["effective_date"])
    else:
        row = rows[-1]
    if guard == "older" and (revision is None or (row.get("revision") or 0) <= revision):
        return {}
    return {k: row[k] for k in program["emit"] if k in row and row[k] is not None}
