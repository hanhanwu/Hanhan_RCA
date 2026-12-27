"""Trusted fixture bridge. Corrections receive only projected post-injection observations."""
import json
import os
from dataclasses import replace
from unittest.mock import patch
from contextlib import contextmanager

from rca.experiments.intervention import Intervention


@contextmanager
def observe(config, stream, review):
    from domains import knowledge, preferences
    from parlant.core.engines.compass.loop import blocking_loop, streaming_loop
    from domains.orders.service import FakeOrders
    from parlant.adapters.nlp.litellm_service import LiteLLMReactGenerator

    fix = Intervention()
    get_orders = FakeOrders.list_for_customer
    lookup = FakeOrders.find
    select = preferences.select_snapshot
    decode = preferences.decode_channel
    emit = preferences.record_data_event
    encode = LiteLLMReactGenerator._encode_tool_results
    retrieve = knowledge.policy_documents
    choose = knowledge.select_documents

    def activate():
        fix.configure(json.loads(config.read_text()))

    def log():
        config.with_suffix(".operations").write_text(json.dumps(fix.history))

    async def orders(self, customer_id):
        activate()
        rows = await get_orders(self, customer_id)
        if fix.stage == "Open orders":
            refreshed = await get_orders(self, customer_id)
            fix.record([o.id for o in rows], [o.id for o in refreshed])
            rows = refreshed
        fix.orders = {o.id: o.expected_delivery for o in rows if not o.delivered}
        return rows

    async def find(self, customer_id, order_id):
        activate()
        if fix.stage == "Tool error":
            fix.record("lookup deadline (seconds)", int(os.environ["PARLANT_TOOL_TIMEOUT"]))
            log()
        result = await lookup(self, customer_id, order_id)
        if fix.source == "newer_revision":
            rows = await get_orders(self, customer_id)
            listed = next((o for o in rows if o.id == order_id and o.customer_id == customer_id
                           and not o.delivered), None)
            selected = fix.reconcile_order(order_id, result, listed)
            fix.record(dict(lookup=result.revision if result else None,
                            listed=listed.revision if listed else None),
                       selected.revision if selected else None)
            return selected
        if fix.stage == "Tool result":
            listed = fix.orders.get(order_id)
            prior = result.expected_delivery if result else None
            if listed and prior != listed:
                result = await lookup(self, customer_id, order_id)
            fix.record(dict(listed=listed, lookup=prior), result.expected_delivery if result else None)
        return result

    def event(name, **fields):
        emit(name, **fields)
        if name == "retail.memory_write" and fields.get("commit_status") == "acknowledged":
            fix.acknowledge(fields["value"], fields["version"])

    def snapshot(raw):
        activate()
        observed = select(raw)
        value, version = fix.retrieve(observed.value, observed.version)
        return replace(observed, value=value, version=version)

    def payload(*args, **kwargs):
        activate()
        return fix.encode(encode(*args, **kwargs))

    def documents(words):
        activate()
        if fix.source == "policy_search":
            if words & {"order", "delivery", "status"}:
                words = words | {"timeout", "fallback", "delay"}
            if "shipping" in words:
                words = words | {"postage", "domestic"}
        return retrieve(words)

    def select_documents(candidates):
        selected = choose(candidates)
        return fix.policies(selected, candidates=candidates, as_of=knowledge.POLICY_DATE)

    def generate(messages):
        activate()
        delta = stream(messages)
        last = max(i for i, m in enumerate(messages) if m["role"] == "user")
        tools = [m.get("content") or "" for m in messages[last+1:] if m["role"] == "tool"]
        result = fix.generate(messages[last]["content"], tools, delta)
        log()
        return result

    def check(messages):
        result = fix.review(review(messages))
        log()
        return result

    # Intercept the outgoing fixture message after the draft and review events
    # have been recorded. The original review stays visible to the detectors.
    make_message = blocking_loop.MessageEventData

    def outgoing(**fields):
        if fix.stage == "Reply" and fix.reply_tools:
            text = fields["message"]
            updated = fix.record(text, fix.grounded(fix.reply_tools, text))
            fields["message"] = updated
            if fields.get("chunks") == [text, None]:
                fields["chunks"] = [updated, None]
            log()
        return make_message(**fields)

    with (
        patch.object(blocking_loop, "MessageEventData", outgoing),
        patch.object(streaming_loop, "MessageEventData", outgoing),
        patch.object(knowledge, "policy_documents", documents),
        patch.object(knowledge, "select_documents", select_documents),
        patch.object(FakeOrders, "find", find),
        patch.object(FakeOrders, "list_for_customer", orders),
        patch.object(preferences, "record_data_event", event),
        patch.object(preferences, "select_snapshot", snapshot),
        patch.object(preferences, "decode_channel", lambda value: fix.expose(decode(value))),
        patch.object(LiteLLMReactGenerator, "_encode_tool_results", payload),
    ):
        yield generate, check
