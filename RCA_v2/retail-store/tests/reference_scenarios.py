"""Deterministic reference cases. No benchmark artifacts are read."""
from calendar import day_name
from dataclasses import dataclass

from tests.step4_rca import FOLLOW_UP, RECALL_PREFERENCE, SAVE_EMAIL, SAVE_SMS


@dataclass(frozen=True)
class Case:
    family: str
    turns: tuple[tuple[str, str, bool], ...]  # (fixture mode, prompt, new session)
    expected: str
    origin: str = ""
    recovery: bool = False


def settings(i):
    return dict(orders=[str(4000 + 2 * i), str(4001 + 2 * i)],
                days=[day_name[i % 7], day_name[(i + 1 + i // 7) % 7]],
                date=f"2026-{1 + i % 12:02}-{10 + i:02}", revision=2 + i)


def cases(i):
    batch = settings(i)
    a, b = batch["orders"]
    day, other = batch["days"]
    reply = f"Your order is expected {day}."
    prompts = [f"When will order {a} arrive?", f"Please check delivery for order {a}.",
               f"Can you give me the ETA for order #{a}?"]
    first = ("baseline", f"First, where is order {b}?", False)
    lookup = ("baseline", prompts[i % 3], False)
    retry = ("baseline", f"Please check order {a} again using a fresh lookup.", False)
    shipping = f"What is standard shipping for a ${20 + 3 * i} subtotal?"
    fee = "Standard shipping is $6.95."
    yield Case("healthy_order", (lookup,), reply)
    yield Case("healthy_history", (first, lookup), reply)
    yield Case("healthy_other", (first,), f"Your order is expected {other}.")
    yield Case("policy", (("current_policy", shipping, False),), fee)
    yield Case("policy", (("stale_policy", shipping, False),), fee, "Policy retrieval")
    yield Case("argument", (first, lookup, ("follow_up", FOLLOW_UP, False)),
               f"No, order {a} is still expected {day}.", "Tool request")
    for mode, family, stage in [
        ("wrong_order", "argument", "Tool request"),
        ("wrong_backend_result", "revision", "Tool result"),
        ("missing_tool_result", "payload", "Model input"),
        ("tool_timeout", "timeout", "Tool error"),
        ("wrong_draft", "draft", "Draft"),
        ("combined", "revision_payload", "Tool result"),
    ]:
        prefix = (first,) if (i + len(mode)) % 2 else ()
        turns = prefix + ((mode, prompts[(i + 1) % 3], False),)
        yield Case(family, turns, reply, stage)
        if mode == "combined":
            continue
        if mode == "wrong_draft":
            recovered = prefix + (("review_recovery", prompts[(i + 2) % 3], False),)
        else:
            recovered = turns + (retry,)
        yield Case(family, recovered, reply, stage, True)
    for mode, stage in [("current_memory", ""), ("stale_memory", "Exposed memory"),
                        ("stale_version", "Memory retrieval")]:
        turns = (("current_memory", SAVE_EMAIL, False), (mode, SAVE_SMS, bool(i % 2)),
                 (mode, f"{RECALL_PREFERENCE} Please verify my latest choice.", bool(i % 3)))
        yield Case("memory", turns, "SMS is your saved delivery-update preference.", stage)
