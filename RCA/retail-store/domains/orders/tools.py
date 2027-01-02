"""The domain's tools: read the service, call it, wrap the result.

Keep them thin — the logic worth testing belongs in service.py.
"""

import parlant.sdk as p
import services

from rca.verification import runtime
from runtime_tracing import record_data_event

# What the customer allows when they sign in; the tools check it in code.
READ_ORDERS = "orders:read"


def sign_in_to_read_orders() -> p.ToolResult | None:
    """Ask a customer who hasn't allowed reading their orders to sign in."""
    if p.Session.current.authorization.has_scope(READ_ORDERS):
        return None

    return p.ToolResult.authorization_required(
        scopes=[READ_ORDERS],
        reason="look up your orders",
    )


@p.tool(narration="Checking your order")
async def check_order_status(order_id: str) -> p.ToolResult:
    """Look up one order's current status.

    The order number comes from the conversation; the customer's identity
    comes from the session. Never take identity from the conversation.
    """
    if sign_in := sign_in_to_read_orders():
        return sign_in

    orders = services.orders()

    customer = p.Customer.current.id
    order = await orders.find(customer, order_id)
    order = await runtime.active.reconcile(orders, customer, order_id, order)

    if order is None:
        # The same answer whether it doesn't exist or belongs to someone else.
        return p.ToolResult(
            data=(f"This customer has no order {order_id}. Ask them to double-check the number.")
        )

    return p.ToolResult(
        data=(
            f"Order {order.id} ({order.item}, ${order.total:.2f}): "
            f"{order.status}, expected {order.expected_delivery}.{order.revision_note}"
        )
    )


@p.tool(narration="Looking up your open orders")
async def list_open_orders(context: p.ToolContext) -> p.ToolResult:
    """Every order of this customer's that hasn't been delivered yet.

    Backs the `open_orders` context variable, so it takes no conversation
    arguments and runs on a schedule for whoever the customer is.
    """
    record_data_event("retail.open_orders_refresh_started", tool="list_open_orders", arguments={})
    orders = services.orders()

    open_orders = [
        order
        for order in await orders.list_for_customer(context.customer_id)
        if not order.delivered
    ]

    data = (
        [
            f"Order {order.id} ({order.item}): {order.status}, expected {order.expected_delivery}.{order.revision_note}"
            for order in open_orders
        ]
        if open_orders
        else "This customer has no open orders."
    )
    record_data_event("retail.open_orders_refreshed", tool="list_open_orders", result=data)
    return p.ToolResult(data=data)


@p.tool(narration="Tracking your shipment")
async def track_shipment(order_id: str) -> p.ToolResult:
    """Look up the carrier and tracking number for an order's shipment."""
    if sign_in := sign_in_to_read_orders():
        return sign_in

    orders = services.orders()

    order = await orders.find(p.Customer.current.id, order_id)

    if order is None:
        return p.ToolResult(
            data=(f"This customer has no order {order_id}. Ask them to double-check the number.")
        )

    if not order.tracking_number:
        return p.ToolResult(
            data=(
                f"Order {order.id} is {order.status} and has no tracking "
                f"number yet. It is expected {order.expected_delivery}."
            )
        )

    # Fields fill the `{{ }}` placeholders in this turn's canned responses.
    return p.ToolResult(
        data=(
            f"Order {order.id} is on its way with {order.carrier}, "
            f"tracking {order.tracking_number}, expected "
            f"{order.expected_delivery}."
        ),
        canned_response_fields={
            "item": order.item,
            "carrier": order.carrier or "",
            "tracking_number": order.tracking_number,
            "expected_delivery": order.expected_delivery,
        },
    )
