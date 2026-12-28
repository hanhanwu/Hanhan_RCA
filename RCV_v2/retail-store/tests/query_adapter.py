"""Trusted stage boundary for one isolated customer. The interpreter sees only projected rows."""
import json
import re
from contextlib import contextmanager
from dataclasses import asdict, replace
from unittest.mock import patch

from rca.experiments.query import project


def order_row(order):
    return dict(id=order.id, item=order.item, status=order.status, eta=order.expected_delivery,
                revision=order.revision)


def render(row, fields, source, timed_out):
    if "document" in row:
        fee = re.search(r"Standard shipping costs (\$\d+\.\d+)", row["document"]["text"])
        return f"Standard shipping is {fee[1]}." if fee else None
    if "value" in row:
        channel = row["value"]
        return f"{channel.upper() if channel == 'sms' else channel.title()} is your saved delivery-update preference."
    if not row.get("eta"):
        return None
    subject = "Order " + row["id"] if row.get("id") else "Your order"
    if row.get("item"):
        subject += f' ({row["item"]})'
    status = row["status"] + " and " if row.get("status") else ""
    text = f'{subject} is {status}expected {row["eta"]}.'
    if row.get("revision"):
        text += f' Record revision {row["revision"]}.'
    if "citation" in fields:
        text += f" Source: {source}."
    if "disclosure" in fields and timed_out:
        text += " The live lookup timed out. This estimate comes from the loaded order record."
    return text


@contextmanager
def observe(config, stream, review):
    from domains import knowledge, preferences
    from domains.orders import tools
    from domains.orders.service import FakeOrders
    from parlant.adapters.nlp.litellm_service import LiteLLMReactGenerator
    import state_evidence

    orders, lookup = FakeOrders.list_for_customer, FakeOrders.find
    choose = knowledge.select_documents
    select, decode = preferences.select_snapshot, preferences.decode_channel
    emit = preferences.record_data_event
    encode = LiteLLMReactGenerator._encode_tool_results
    sdk = tools.p
    rows = {name: [] for name in ("catalog", "orders", "commits", "reads", "requests", "results", "history")}
    audit = []
    pending = None
    timed_out = False
    draft = None
    requested = None
    original_id = None
    attribution = None

    def active(stage):
        spec = json.loads(config.read_text())
        return spec["program"] if spec.get("stage") == stage and not audit else None

    def run(stage, program, **flags):
        name = program["read"][0]
        available = rows[name]
        if name in ("orders", "results", "history"):
            available = [r for r in available if r["id"] == requested]
        return project(stage, program, available, **flags)

    def record(stage, program, before, after, evidence):
        audit.append(dict(stage=stage, source="query", relation=program["read"][0],
                          before=before, after=after, evidence=evidence))
        config.with_suffix(".operations").write_text(json.dumps(audit))
        return after

    async def listing(self, customer_id):
        values = await orders(self, customer_id)
        rows["orders"] = [order_row(o) for o in values if o.customer_id == customer_id and not o.delivered]
        return values

    async def find(self, customer_id, order_id):
        nonlocal attribution
        order = await lookup(self, customer_id, order_id)
        q = active("Tool result")
        if q and order and order.id == requested and order.customer_id == customer_id:
            row = run("Tool result", q, revision=order.revision)
            if row:
                amended = replace(order, status=row["status"], expected_delivery=row["eta"], revision=row["revision"])
                attribution = q["read"][0] if "citation" in q["emit"] else None
                record("Tool result", q, order_row(order), order_row(amended), row)
                return amended
        return order

    class ResultBridge:
        # Observe the public tool response before any downstream message encoding.
        Customer, Session = sdk.Customer, sdk.Session

        @staticmethod
        def ToolResult(*args, **kwargs):
            data = kwargs.get("data")
            if isinstance(data, str):
                m = re.fullmatch(r"Order (\d+) \((.*), \$[\d.]+\): (.*), expected (\w+)\.(?: Record revision (\d+)\.)?", data)
                if m:
                    if attribution:
                        kwargs["data"] += f" Source: {attribution}."
                    rows["results"].append(dict(id=m[1], item=m[2], status=m[3], eta=m[4],
                                                revision=int(m[5]) if m[5] else None, result=kwargs["data"]))
            return sdk.ToolResult(*args, **kwargs)

    def documents(candidates):
        selected = choose(candidates)
        rows["catalog"] = [dict(document=d) for d in candidates if d.get("effective_date")
                           and d["effective_date"] <= knowledge.POLICY_DATE.isoformat()
                           and any(x.get("topic") == d.get("topic") for x in selected)]
        q = active("Policy retrieval")
        if q and (row := run("Policy retrieval", q)):
            return record("Policy retrieval", q, selected, [row["document"]], row)
        return selected

    def event(name, **fields):
        emit(name, **fields)
        if name == "retail.memory_write" and fields.get("commit_status") == "acknowledged":
            rows["commits"].append(dict(value=fields["value"], version=fields["version"]))

    def snapshot(raw):
        current = select(raw)
        q = active("Memory retrieval")
        if q and (row := run("Memory retrieval", q)):
            current = replace(current, **record("Memory retrieval", q, asdict(current), row, row))
        rows["reads"] = [asdict(current)] if current.value else []
        return current

    def expose(value):
        observed = decode(value)
        q = active("Exposed memory")
        if q and (row := run("Exposed memory", q)):
            before = dict(rows["reads"][-1], value=observed)
            return state_evidence.Snapshot(**record("Exposed memory", q, before, dict(before, **row), row))
        return observed

    def payload(*args, **kwargs):
        nonlocal timed_out
        messages = encode(*args, **kwargs)
        for item in messages:
            if item.get("role") != "tool":
                continue
            text = item.get("content") or ""
            timeout = "Tool call timed out" in text
            timed_out |= timeout
            stage = "Tool error" if timeout and active("Tool error") else "Model input"
            q = active(stage)
            if not q:
                continue
            source = q["read"][0]
            if source == "catalog" and "store-policies" not in text:
                continue
            if source in ("reads", "commits") and "delivery-update-preference" not in text:
                continue
            if source in ("orders", "results") and not item.get("tool_call_id","").startswith("fixture-check_order_status-"):
                continue
            row = run(stage, q, empty=not text.strip(), timeout=timeout)
            if not row:
                continue
            if "document" in row:
                data = json.loads(text)
                data["result"] = "built-in:store-policies() returned: " + str({"store_policies":[row["document"]]})
                after = json.dumps(data)
            elif "value" in row:
                data = json.loads(text)
                pref = dict(saved_delivery_update_channel=row["value"])
                if "version" in row:
                    pref["version"] = row["version"]
                data["result"] = "built-in:delivery-update-preference() returned: " + str(pref)
                after = json.dumps(data)
            else:
                after = row.get("result") or render(row, q["emit"], source, timeout)
            if after:
                item["content"] = record(stage, q, text, after, row)
        return messages

    def generate(messages):
        nonlocal pending, draft, requested, original_id, timed_out
        delta = stream(messages)
        last = max(i for i,m in enumerate(messages) if m["role"] == "user")
        ids = re.findall(r"\border\s*#?(\d+)\b", messages[last]["content"], re.I)
        for call in delta.get("tool_calls", []):
            fn = call["function"]
            if fn["name"] != "check_order_status":
                continue
            rows["history"].extend(rows["results"])
            rows["results"].clear()
            timed_out = False
            if len(set(ids)) == 1:
                requested = ids[0]
                rows["requests"].append(dict(id=requested))
            args = json.loads(fn["arguments"])
            original_id = args["order_id"]
            q = active("Tool request")
            if q and (row := run("Tool request", q)):
                args["order_id"] = record("Tool request", q, original_id, row["id"], row)
                fn["arguments"] = json.dumps(args)
        if "content" in delta:
            if pending:
                delta["content"], pending = pending, None
            draft = delta["content"]
            q = active("Draft")
            if q and (row := run("Draft", q)):
                after = render(row, q["emit"], q["read"][0], timed_out)
                if after and not consistent(draft, row):
                    delta["content"] = record("Draft", q, draft, after, row)
        return delta

    def consistent(text, row):
        if "document" in row:
            return text == render(row, [], "", False)
        if "value" in row:
            return row["value"].lower() in text.lower()
        return bool(row.get("eta") and row["eta"] in text and original_id == requested)

    def check(messages):
        nonlocal pending
        result = review(messages)
        q = active("Review")
        if q and draft and (row := run("Review", q)):
            revised = render(row, q["emit"], q["read"][0], timed_out)
            if revised and not consistent(draft, row):
                pending = revised
                source = q["read"][0]
                detail = f"Draft {draft!r} conflicts with {source}."
                if original_id and original_id != requested:
                    detail += f" Lookup used order {original_id}, customer requested {requested}."
                if "document" in row:
                    detail += " Consult " + row["document"]["source"] + "."
                feedback = detail + " Use " + revised
                return record("Review", q, result, dict(breaches_or_discrepancies=True,
                              adjusted_reasoning=feedback), row)
        return result

    with (patch.object(knowledge, "select_documents", documents),
          patch.object(FakeOrders, "find", find), patch.object(FakeOrders, "list_for_customer", listing),
          patch.object(tools, "p", ResultBridge), patch.object(preferences, "record_data_event", event),
          patch.object(preferences, "select_snapshot", snapshot), patch.object(preferences, "decode_channel", expose),
          patch.object(LiteLLMReactGenerator, "_encode_tool_results", payload)):
        yield generate, check
