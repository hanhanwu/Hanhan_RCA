"""Server-scoped, opt-in bindings for restricted retail correction programs."""
from collections import OrderedDict
from dataclasses import replace
from datetime import date
import json
from pathlib import Path

from ..experiments.query import validate
from .program import apply

# Each binding supplies precisely one authorized relation and consumes specific fields.
BINDINGS = {
    "Policy retrieval": ("catalog", "document"),
    "Memory retrieval": ("commits", "value version"),
    "Exposed memory": ("commits", "value version"),
    "Tool request": ("requests", "id"),
    "Tool result": ("orders", "id status eta revision"),
    "Model input": ("results", "result"),
    "Draft": ("results", "eta"),
}


class Runtime:
    def __init__(self, specs=()):
        self.programs = {}
        self._writes = OrderedDict()
        for spec in specs:
            if not isinstance(spec, dict) or set(spec) != {"stage", "program"}:
                raise ValueError("Expected a stage and program only")
            stage = spec["stage"]
            if stage not in BINDINGS:
                raise ValueError(f"Unsupported correction stage: {stage}")
            query = validate(stage, spec["program"])
            relation, fields = BINDINGS[stage]
            if (query["read"] != [relation] or
                    set(query["emit"]) - {"citation", "conflict"} != set(fields.split())):
                raise ValueError(f"Incompatible runtime projection for {stage}")
            if stage in self.programs and self.programs[stage] != spec:
                raise ValueError(f"Conflicting corrections for {stage}")
            self.programs[stage] = spec

    def policies(self, selected, candidates, as_of):
        spec = self.programs.get("Policy retrieval")
        if not spec:
            return selected
        rows = [dict(document=d) for d in candidates]
        result = []
        for doc in selected:
            if doc.get("effective_date"):
                doc = apply(spec, doc, rows, as_of=as_of)
                if date.fromisoformat(doc["effective_date"]) > as_of:
                    continue
            if doc not in result:
                result.append(doc)
        return result

    def acknowledge(self, customer, key, snapshot):
        if "Memory retrieval" in self.programs or "Exposed memory" in self.programs:
            scope = (customer, key)
            self._writes[scope] = snapshot
            self._writes.move_to_end(scope)
            if len(self._writes) > 1024:
                self._writes.popitem(last=False)

    def memory(self, stage, customer, key, stored, current):
        spec = self.programs.get(stage)
        # Never replace an unseen newer write with a cached acknowledgement.
        if not spec or not stored.version or self._writes.get((customer, key)) != stored:
            return current
        rows = [dict(value=stored.value, version=stored.version, acknowledged=True)]
        return replace(current, **apply(spec, vars(current), rows))

    async def reconcile(self, orders, customer, order_id, order):
        spec = self.programs.get("Tool result")
        if (not spec or not order or order.customer_id != customer or order.id != order_id
                or order.revision is None or order.delivered):
            return order

        def row(item):
            return dict(id=item.id, revision=item.revision, status=item.status, eta=item.expected_delivery)

        rows = [row(item) for item in await orders.list_for_customer(customer)
                if item.customer_id == customer and item.id == order_id
                and not item.delivered and item.revision is not None]
        data = apply(spec, row(order), rows, order_id=order_id)
        return replace(order, status=data["status"], expected_delivery=data["eta"], revision=data["revision"])


RELEASE = Path("/opt/retail/programs.json")
active = Runtime()


def configure(path, role):
    global active
    active = Runtime()
    if path and role != "sandbox":
        raise ValueError("Unreleased correction files are restricted to the sandbox")
    if role in {"prod", "sandbox"} and RELEASE.is_file():
        if path:
            raise ValueError("Cannot override a packaged release")
        path = RELEASE
    if path:
        specs = json.loads(Path(path).read_text())
        if not isinstance(specs, list) or not specs:
            raise ValueError("Expected a nonempty list of programs")
        active = Runtime(specs)
