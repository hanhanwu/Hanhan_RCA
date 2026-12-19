"""Remember an explicitly supplied delivery-update channel across sessions."""

from enum import StrEnum

import parlant.sdk as p

import state_evidence

from runtime_tracing import record_data_event


PREFERENCE_KEY = "delivery_update_channel"
PREFERENCE_SCOPE = "preferences:delivery-updates"


class DeliveryUpdateChannel(StrEnum):
    EMAIL = "email"
    SMS = "sms"


@p.tool(narration="Saving your delivery-update preference")
async def save_delivery_update_preference(channel: DeliveryUpdateChannel) -> p.ToolResult:
    """Save the customer's explicit choice of email or SMS for delivery updates."""
    if not p.Session.current.authorization.has_scope(PREFERENCE_SCOPE):
        return p.ToolResult.authorization_required(
            scopes=[PREFERENCE_SCOPE], reason="save your delivery-update preference"
        )

    customer = p.Customer.current
    await state_evidence.save(customer.metadata, customer.id, PREFERENCE_KEY, channel.value, record_data_event)
    return p.ToolResult(
        data={"saved_delivery_update_channel": channel.value},
        canned_response_fields={"saved_delivery_update_channel": channel.value},
    )


def select_snapshot(snapshot):
    return snapshot


def decode_channel(value):
    return value if value in set(DeliveryUpdateChannel) else None


async def recall_delivery_update_preference(ctx: p.RetrieverContext) -> p.RetrieverResult | None:
    if not ctx.session.authorization.has_scope(PREFERENCE_SCOPE):
        return None

    with ctx.tracer.span("retail.recall_delivery_update_preference"):
        channel = await state_evidence.recall(
            ctx.customer.metadata, ctx.customer.id, PREFERENCE_KEY, record_data_event,
            select=select_snapshot, transform=decode_channel,
        )
    if channel is None:
        return None

    return p.RetrieverResult(data={"saved_delivery_update_channel": channel})


async def install(agent: p.Agent) -> None:
    await agent.attach_retriever(recall_delivery_update_preference, id="delivery-update-preference")
    preference_saved = await agent.create_canned_response(
        template="Saved {{ saved_delivery_update_channel }} as your delivery-update preference.",
        field_dependencies=["saved_delivery_update_channel"],
        note=(
            "Use after a successful preference save. Confirm only what was saved. "
            "Never promise that notifications will be sent or that a subscription was enabled."
        ),
    )
    await agent.create_policy(
        title="Delivery-update preferences",
        content=(
            "When the customer explicitly asks to save or change their preferred channel "
            "for delivery updates, use their stated choice of email or SMS and call "
            "save_delivery_update_preference. Ask them to choose if they did not specify a "
            "supported channel. Never infer a preference or call the tool for a question about "
            "an existing preference. Confirm a save only after the tool succeeds. When asked "
            "what preference is on file, use the retrieved saved_delivery_update_channel. "
            "If none is available, say you do not have a saved preference available in this chat. "
            "A successful save changes only the stored preference. Do not say or imply that "
            "updates will be sent, including statements like 'we'll send updates by email'."
        ),
        tools=[save_delivery_update_preference],
        canned_responses=[preference_saved],
    )
