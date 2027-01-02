"""Retrieve the relevant synthetic store policies for a customer turn."""

import re
from datetime import date
from pathlib import Path

import parlant.sdk as p

from rca.verification import runtime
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
    candidates = policy_documents(words)
    documents = runtime.active.policies(select_documents(candidates), candidates, POLICY_DATE)
    metadata = {}
    if any("effective_date" in d for d in candidates):
        metadata = dict(as_of=POLICY_DATE.isoformat(), candidates=[
            {k: d[k] for k in ("source", "effective_date")} for d in candidates
            if "effective_date" in d])
    sources = [doc["source"] for doc in documents]
    record_data_event("retail.policy_retrieval", documents=documents, **metadata)
    if not documents:
        return None
    ctx.logger.info(f"Retrieved store policies for session {ctx.session.id}: {', '.join(sources)}")
    return p.RetrieverResult(
        data={"store_policies": documents},
        metadata={"sources": sources},
    )


POLICY_DATE = date.today()


def policy_documents(words):
    documents = []
    for filename, topics in POLICY_TOPICS.items():
        if not words & topics:
            continue
        path = POLICY_DIR / filename
        text = path.read_text(encoding="utf-8")
        doc = {"source": path.name, "text": text}
        match = re.search(r"^Effective date: (\S+)$", text, re.M)
        if match:
            doc.update(effective_date=date.fromisoformat(match[1]).isoformat(),
                       topic=path.stem.split("_v")[0])
        documents.append(doc)
    return documents


def select_documents(candidates):
    return candidates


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
