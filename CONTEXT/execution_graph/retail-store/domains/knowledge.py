"""Retrieve the relevant synthetic store policies for a customer turn."""

import re
from pathlib import Path

import parlant.sdk as p

from runtime_tracing import record_data_event


POLICY_DIR = Path(__file__).resolve().parents[1] / "knowledge"
POLICY_TOPICS = {
    "shipping.md": {"domestic", "shipping", "postage", "subtotal"},
    "returns.md": {"return", "returns", "unopened", "mind"},
}


async def retrieve_store_policies(ctx: p.RetrieverContext) -> p.RetrieverResult | None:
    with ctx.tracer.span("retail.retrieve_store_policies"):
        return _retrieve_store_policies(ctx)


def _retrieve_store_policies(ctx: p.RetrieverContext) -> p.RetrieverResult | None:
    message = ctx.interaction.last_customer_message
    if message is None:
        return None

    words = set(re.findall(r"[a-z]+", message.content.lower()))
    sources = [filename for filename, topics in POLICY_TOPICS.items() if words & topics]
    if not sources:
        record_data_event("retail.policy_retrieval", documents=[])
        return None

    documents = [
        {"source": filename, "text": (POLICY_DIR / filename).read_text(encoding="utf-8")}
        for filename in sources
    ]
    record_data_event("retail.policy_retrieval", documents=documents)
    ctx.logger.info(f"Retrieved store policies for session {ctx.session.id}: {', '.join(sources)}")
    return p.RetrieverResult(
        data={"store_policies": documents},
        metadata={"sources": sources},
    )


async def install(agent: p.Agent) -> None:
    await agent.attach_retriever(retrieve_store_policies, id="store-policies")
    await agent.create_policy(
        title="Store policy questions",
        content=(
            "When asked about domestic shipping fees or change-of-mind returns, use the "
            "retrieved store policies for prices, thresholds, and deadlines. If those details "
            "are unavailable, say so. Keep general store policies distinct from an individual "
            "order's status and from claims for damaged, missing, or incorrect items."
        ),
    )
