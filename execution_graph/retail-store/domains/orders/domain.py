"""Everything this domain declares on the agent.

One `install`: glossary, canned responses, policies, observations, variables.
"""

import parlant.sdk as p

from domains.orders import tools


async def install(agent: p.Agent) -> None:
    # A glossary term: vocabulary the agent should read the way you mean it.
    await agent.create_term(
        name="delivery estimate",
        description=(
            "The day an order is currently expected to arrive. It is an "
            "estimate from the carrier, not a guarantee, and it can move."
        ),
        synonyms=["ETA", "expected delivery"],
    )

    # A context variable: loaded per customer, refreshed on a schedule, and
    # in the agent's context from the first turn.
    await agent.create_variable(
        name="open_orders",
        description=(
            "The customer's orders that have not been delivered yet, so the "
            "agent knows what they are most likely asking about."
        ),
        tool=tools.list_open_orders,
        freshness_rules="*/15 * * * *",
    )

    shipment_update = await agent.create_canned_response(
        template=(
            "Your {{ item }} is on its way with {{ carrier }} — tracking "
            "{{ tracking_number }}. It's expected {{ expected_delivery }}."
        ),
        # Declaring what the template needs keeps it out of turns where no
        # tool staged those values. Without this it would still be offered,
        # with its placeholders unfilled.
        field_dependencies=["item", "carrier", "tracking_number", "expected_delivery"],
        note=(
            "Give the tracking number in full. Say the delivery estimate as "
            "an estimate; never state it as a guaranteed date."
        ),
    )

    # A policy document: one complete section, given to the agent whole
    # whenever the situation comes up.
    await agent.create_policy(
        title="Order status and shipment",
        content="""\
When the customer asks where an order is, what is happening with it, or when
it will arrive:

1. If they haven't said which order, ask for the order number first.
2. Look the order up with `check_order_status`.
3. If they ask specifically about the shipment, the carrier, or tracking,
   also call `track_shipment` and give them the carrier and tracking number.
4. Tell them the current status and the delivery estimate. An order that has
   not shipped yet has no tracking number — say so plainly rather than
   apologizing for it.
""",
        tools=[tools.check_order_status, tools.track_shipment],
        canned_responses=[shipment_update],
    )

    # A steering guideline: how the agent talks, in force alongside whatever
    # else is going on.
    await agent.create_policy(
        "Always give delivery dates as estimates, and never promise an exact delivery date or time",
    )
