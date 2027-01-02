"""Pure correction operations on customer-visible and recorded application data.

One instance per isolated customer replay. No file access, fixture imports, model
code, evaluation inputs, or references to the service before fault injection.
"""
import json
import re
from datetime import date

from .actions import operation


class Intervention:
    def __init__(self):
        self.stage = self.source = None
        self.history = []
        self.orders = {}
        self.ack = None
        self.intent = None
        self.calls = {}
        self.revision = None
        self.policy_input = []
        self.reply_tools = []

    def configure(self, spec):
        if spec:
            operation(**spec)
        self.stage = spec.get("stage")
        self.source = spec.get("source")

    def record(self, before, after):
        self.history.append(dict(stage=self.stage, source=self.source, before=before, after=after))
        return after

    def acknowledge(self, value, version):
        if self.stage == "Memory storage":
            self.record("write acknowledgement", bool(value and version))
        if value and version:
            self.ack = (value, version)

    def retrieve(self, value, version):
        if self.stage == "Memory retrieval":
            selected = self.ack if self.ack and version != self.ack[1] else (value, version)
            return self.record((value, version), selected)
        return value, version

    def expose(self, value):
        if self.stage == "Exposed memory":
            return self.record(value, self.ack[0] if self.ack else value)
        return value

    def policies(self, documents, *, candidates=None, as_of=None):
        if self.stage != "Policy retrieval" and self.source != "policy_input":
            return documents
        if self.source == "policy_search":
            return self.record("expanded topic search", documents)
        available = documents if candidates is None else candidates
        cutoff = as_of or date.today()
        chosen = []
        for doc in documents:
            if "effective_date" not in doc:
                chosen.append(doc)
                continue
            eligible = [d for d in available if d.get("topic") == doc.get("topic")
                        and d.get("effective_date") and date.fromisoformat(d["effective_date"]) <= cutoff]
            if eligible:
                latest = max(eligible, key=lambda d: d["effective_date"])
                if latest not in chosen:
                    chosen.append(latest)
        if self.source == "policy_input":
            self.policy_input = chosen
            return documents
        return self.record(documents, chosen)

    def reconcile_order(self, order_id, lookup, listed):
        """Order revisions are comparable only within a single customer's order."""
        if (lookup and listed and listed.id == lookup.id == order_id
                and listed.customer_id == lookup.customer_id
                and listed.revision is not None and lookup.revision is not None
                and listed.revision > lookup.revision):
            return listed
        return lookup

    def encode(self, messages):
        if self.stage != "Model input":
            return messages
        for item in messages:
            if item.get("role") != "tool":
                continue
            content = item.get("content") or ""
            oid = self.calls.get(item.get("tool_call_id"))
            if self.source == "policy_input" and self.policy_input and "store-policies" in content:
                payload = json.loads(content)
                payload["result"] = "built-in:store-policies() returned: " + str({"store_policies": self.policy_input})
                item["content"] = self.record(content, json.dumps(payload))
            elif self.source == "order_context" and oid and not content.strip():
                eta = self.orders.get(oid)
                text = f"Order {oid}, expected {eta}." if eta else content
                item["content"] = self.record(content, text)
            elif self.source == "ack_channel" and "delivery-update-preference" in content:
                text = content
                if self.ack:
                    text = re.sub(r"('saved_delivery_update_channel': ')[^']+",
                                  lambda m: m[1] + self.ack[0], content)
                item["content"] = self.record(content, text)
        return messages

    def grounded(self, tools, draft):
        if self.source in ("policy_rate", "require_version") and "shipping" in draft.lower():
            policy = " ".join(t for t in tools if "store-policies" in t)
            if self.source == "require_version" and not re.search("effective_date|version", policy):
                return "I couldn't verify the current shipping rate."
            fee = re.search(r"Standard shipping costs (\$\d+\.\d+)", policy)
            if fee:
                return re.sub(r"\$\d+\.\d+", lambda _: fee[1], draft)
        if self.source == "ack_channel" and self.ack and "is your saved" in draft:
            channel = self.ack[0]
            return re.sub(r"^\w+", channel.upper() if channel == "sms" else channel.title(), draft)
        if self.intent:
            eta = None
            if self.source == "open_order":
                eta = self.orders.get(self.intent)
            elif self.source == "tool_payload":
                for text in reversed(tools):
                    match = re.search(rf"Order {re.escape(self.intent)}\b.*?expected (\w+)", text)
                    if match:
                        eta = match[1]
                        break
            if eta:
                return f"Your order is expected {eta}."
        return draft

    def generate(self, prompt, tools, delta):
        ids = re.findall(r"\border\s*#?(\d+)\b", prompt, re.I)
        if ids:
            self.intent = ids[0] if len(set(ids)) == 1 else None
        for call in delta.get("tool_calls", []):
            fn = call["function"]
            if fn["name"] != "check_order_status":
                continue
            args = json.loads(fn["arguments"])
            if self.stage == "Tool request":
                oid = args.get("order_id")
                args["order_id"] = self.record(oid, self.intent or oid)
                fn["arguments"] = json.dumps(args)
            self.calls[call["id"]] = args.get("order_id")
        if "content" in delta:
            draft = delta["content"]
            if self.revision:
                delta["content"], self.revision = self.revision, None
            elif self.stage == "Reply":
                self.reply_tools = tools
            elif self.stage == "Draft":
                delta["content"] = self.record(draft, self.grounded(tools, draft))
            elif self.stage == "Review":
                revised = self.grounded(tools, draft)
                if draft != revised:
                    self.revision = revised
        return delta

    def review(self, result):
        if self.stage == "Review":
            if self.revision:
                return self.record(result, dict(breaches_or_discrepancies=True,
                                                adjusted_reasoning="Use " + self.revision))
            return self.record(result, result)
        return result
