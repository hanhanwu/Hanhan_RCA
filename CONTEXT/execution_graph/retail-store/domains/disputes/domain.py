"""Everything this domain declares on the agent.

Each authoring form appears once here: a policy document, a standard
operating procedure, steering guidelines, an observation that raises effort,
canned responses, and a glossary term.
"""

import parlant.sdk as p

from domains.disputes import tools


async def install(agent: p.Agent) -> None:
    # A glossary term: vocabulary the agent should read the way you mean it.
    await agent.create_term(
        name="dispute",
        description=(
            "A claim opened on a delivered order when something went wrong "
            "with it: damaged on arrival, never received, or the wrong item. "
            "An approved dispute refunds the order total."
        ),
        synonyms=["claim", "case"],
    )

    dispute_filed = await agent.create_canned_response(
        template=(
            "I've opened dispute {{ dispute_id }} for you. If it's approved, "
            "{{ refund_amount }} goes back to your original payment method "
            "within {{ refund_window }}."
        ),
        # Only offered on a turn where a dispute tool staged these values.
        field_dependencies=["dispute_id", "refund_amount", "refund_window"],
        note=(
            "Always state the refund window. Never promise the refund itself "
            "or an exact date — the dispute still has to be approved."
        ),
    )

    photo_request = await agent.create_canned_response(
        template=(
            "I'm sorry it arrived damaged. Could you attach a photo showing "
            "the damage? I need it to open the claim."
        ),
        signals=[
            "the agent needs a picture of a damaged item",
            "asking the customer to upload evidence",
        ],
    )

    # A policy document: the rules of the domain in one complete section.
    await agent.create_policy(
        title="Disputes and refunds",
        content="""\
Disputes cover a delivered order that arrived damaged, never arrived, or was
the wrong item.

- A dispute can only be opened on an order that has been delivered. If the
  order has not been delivered yet, say where it is and offer to help once it
  arrives.
- A damage claim requires a photo of the damage. This is not optional: the
  claim cannot be opened without one.
- One dispute per order. If a dispute already exists, tell the customer its
  current status instead of opening another.
- An approved dispute refunds the order total to the original payment method
  within 5-10 business days. Say the window; never promise an exact date, and
  never state that the refund has been approved while it is under review.
""",
        tools=[
            tools.check_dispute_eligibility,
            tools.file_dispute,
            tools.check_dispute_status,
        ],
        canned_responses=[dispute_filed],
    )

    # A standard operating procedure: a flow whose steps the agent tracks.
    await agent.create_policy(
        title="Filing a damage dispute",
        content="""\
When the customer says an item arrived damaged, broken, or cracked, follow
this procedure step by step, tracking which step the conversation is at:

1. Acknowledge the problem before anything else.
2. If they haven't said which order, ask for the order number.
3. Check with `check_dispute_eligibility` whether the order can be disputed
   at all. If it cannot — it hasn't been delivered, or it already has a
   dispute — tell them what it says and stop here. Do not ask for a photo for
   an order that cannot be disputed.
4. Ask the customer to attach a photo of the damage. This step is required:
   do not skip it, and do not promise that the claim is open before you have
   the photo.
5. Once you have the photo, summarize what you are about to file — the order
   and the refund amount — and get the customer's explicit confirmation.
   Opening a dispute is not something they can undo themselves.
6. After they confirm, file the dispute with `file_dispute` using the reason
   "damaged".
7. Tell them the dispute number and the refund window.
""",
        tools=[tools.check_dispute_eligibility, tools.file_dispute],
        canned_responses=[photo_request, dispute_filed],
    )

    # An observation: like a policy, except it never instructs the agent. It
    # scopes the rules that depend on it to the right turns, and changes how
    # those turns run — here, raising the effort level while it holds.
    upset = await agent.create_observation(
        condition=("the customer is requesting compensation or threatening legal action"),
        trigger_effort=p.Effort.HIGH,
    )

    # Steering guidelines: how the agent talks, in force alongside whatever
    # procedure is running.
    acknowledge_first = await agent.create_policy(
        "Acknowledge how the customer feels before proposing any solution",
    )

    # Considered only on turns where the observation holds.
    await acknowledge_first.depend_on(upset)

    await agent.create_policy(
        "Never tell a customer that a refund has been approved or issued "
        "while their dispute is still under review",
        weight=p.Weight.HIGH,
    )
