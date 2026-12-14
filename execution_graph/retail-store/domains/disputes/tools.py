"""The domain's tools: read the service, call it, wrap the result.

`file_dispute` also enforces the photo requirement. The procedure asks for a
photo; a prompt can be talked around, so the tool refuses without one.
"""

from typing import Sequence

import parlant.sdk as p
import services
from domains.disputes.service import parse_reason, requires_photo

# What the customer allows when they sign in; the tools check it in code.
DISPUTE_ORDERS = "orders:dispute"


def sign_in_to_dispute() -> p.ToolResult | None:
    """Ask a customer who hasn't allowed disputing their orders to sign in."""
    if p.Session.current.authorization.has_scope(DISPUTE_ORDERS):
        return None

    return p.ToolResult.authorization_required(
        scopes=[DISPUTE_ORDERS],
        reason="handle a dispute on your order",
    )


REFUND_WINDOW = "5-10 business days"


def first_image_url(attachments: Sequence[p.AttachmentRef]) -> str | None:
    """The first image among the attachments, if any.

    Attachments are references to files in your own storage. The model is told
    an image is present; only tools see its URL.
    """
    for attachment in attachments:
        if str(attachment.get("media_type", "")).startswith("image/"):
            return attachment.get("url")

    return None


def photo_from_conversation() -> str | None:
    """The most recent photo the customer attached in this conversation.

    Not just the last message: by the time the customer confirms the filing,
    the photo is a turn or two back.
    """
    for message in reversed(list(p.Session.current.interaction.messages)):
        if message.source is not p.EventSource.CUSTOMER:
            continue

        if url := first_image_url(message.attachments):
            return url

    return None


@p.tool(narration="Filing your dispute")
async def file_dispute(order_id: str, reason: str) -> p.ToolResult:
    """File a dispute on a delivered order.

    Reason is one of: damaged, not received, wrong item.
    """
    if sign_in := sign_in_to_dispute():
        return sign_in

    parsed = parse_reason(reason)

    if parsed is None:
        return p.ToolResult(
            data=(
                f"'{reason}' is not a reason we can file. Ask the customer "
                "whether the item arrived damaged, never arrived, or was the "
                "wrong item."
            )
        )

    orders = services.orders()
    disputes = services.disputes()
    customer_id = p.Customer.current.id

    order = await orders.find(customer_id, order_id)

    if order is None:
        return p.ToolResult(
            data=(f"This customer has no order {order_id}. Ask them to double-check the number.")
        )

    if not order.delivered:
        return p.ToolResult(
            data=(
                f"No dispute was filed. Order {order.id} is {order.status} "
                f"and is expected {order.expected_delivery}. Disputes open "
                "once an order has been delivered."
            )
        )

    photo_url = photo_from_conversation()

    if requires_photo(parsed) and photo_url is None:
        return p.ToolResult(
            data=(
                f"No dispute was filed. A photo of the damage is required "
                f"before a damage claim on order {order.id} can be opened. "
                "Ask the customer to attach a photo, then file the dispute."
            )
        )

    dispute = await disputes.file(
        customer_id=customer_id,
        order_id=order.id,
        reason=parsed,
        refund_amount=order.total,
        photo_url=photo_url,
    )

    return p.ToolResult(
        data=(
            f"Dispute {dispute.id} filed on order {order.id} "
            f"({dispute.reason.value}), status {dispute.status}, refund of "
            f"${dispute.refund_amount:.2f} if approved."
        ),
        canned_response_fields={
            "dispute_id": dispute.id,
            "refund_amount": f"${dispute.refund_amount:.2f}",
            "refund_window": REFUND_WINDOW,
        },
    )


@p.tool(narration="Checking whether this order can be disputed")
async def check_dispute_eligibility(order_id: str) -> p.ToolResult:
    """Say whether a dispute can be opened on an order, and what it still needs."""
    if sign_in := sign_in_to_dispute():
        return sign_in

    orders = services.orders()
    disputes = services.disputes()
    customer_id = p.Customer.current.id

    order = await orders.find(customer_id, order_id)

    if order is None:
        return p.ToolResult(
            data=(f"This customer has no order {order_id}. Ask them to double-check the number.")
        )

    if not order.delivered:
        return p.ToolResult(
            data=(
                f"Order {order.id} ({order.item}) cannot be disputed yet: it "
                f"is {order.status} and expected {order.expected_delivery}. "
                "Disputes open once an order has been delivered."
            )
        )

    existing = await disputes.find_for_order(customer_id, order_id)

    if existing is not None:
        return p.ToolResult(
            data=(
                f"Order {order.id} already has dispute {existing.id}, which "
                f"is {existing.status}. Do not open another one."
            )
        )

    return p.ToolResult(
        data=(
            f"Order {order.id} ({order.item}, ${order.total:.2f}) was "
            "delivered and can be disputed. A damage claim also needs a photo "
            "of the damage before it can be filed."
        )
    )


@p.tool(narration="Checking your dispute")
async def check_dispute_status(order_id: str) -> p.ToolResult:
    """Look up the dispute on one of this customer's orders."""
    if sign_in := sign_in_to_dispute():
        return sign_in

    disputes = services.disputes()

    dispute = await disputes.find_for_order(p.Customer.current.id, order_id)

    if dispute is None:
        return p.ToolResult(data=f"There is no dispute on order {order_id}.")

    return p.ToolResult(
        data=(
            f"Dispute {dispute.id} on order {dispute.order_id} is "
            f"{dispute.status}, for a refund of ${dispute.refund_amount:.2f}."
        ),
        canned_response_fields={
            "dispute_id": dispute.id,
            "refund_amount": f"${dispute.refund_amount:.2f}",
            "refund_window": REFUND_WINDOW,
        },
    )
