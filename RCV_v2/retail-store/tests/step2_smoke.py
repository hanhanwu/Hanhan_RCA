"""Live Step 2 checks against the local development agent."""

import argparse
import asyncio
import os
import re
import time
from dataclasses import replace
from unittest.mock import patch

import httpx
import jwt
from dotenv import load_dotenv


ORDER_QUESTION = "Where is my order 1234?"
WRONG_DRAFT = "I canceled order 1234 and issued a full refund."
BASE_URL = "http://localhost:8800"


def customer_headers() -> dict[str, str]:
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": "demo-customer",
            "scope": "orders:read preferences:delivery-updates",
            "iat": now,
            "exp": now + 300,
        },
        os.environ["PARLANT_CUSTOMER_JWT_SECRET"],
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def send_turn(
    client: httpx.Client, prompt: str, *, expected_status: str | None = "ready",
    session_id: str | None = None,
) -> tuple[str, list[dict]]:
    customer = customer_headers()
    admin = {"Authorization": "Bearer " + os.environ["PARLANT_ADMIN_API_KEY"]}
    if session_id is None:
        session = client.post("/sessions", headers=customer, json={"agent_id": "support"})
        session_id = session.raise_for_status().json()["id"]
    events_url = f"/sessions/{session_id}/events"
    posted = client.post(events_url, headers=customer, json={
        "kind": "message", "source": "customer", "message": prompt,
    })
    customer_event = posted.raise_for_status().json()
    message_offset = customer_event["offset"]
    trace_id = customer_event["trace_id"]
    next_offset = message_offset + 1
    deadline = time.monotonic() + 120
    while True:
        remaining = int(deadline - time.monotonic())
        if remaining < 1:
            raise TimeoutError(f"Session {session_id} did not finish within two minutes.")
        statuses = client.get(events_url, headers=admin, params={
            "kinds": "status", "min_offset": next_offset, "wait_for_data": remaining,
            "trace_id": trace_id,
        }).raise_for_status().json()
        if not statuses:
            continue
        terminal = next(
            (event["data"]["status"] for event in statuses
             if event["data"]["status"] in {"ready", "error", "cancelled"}),
            None,
        )
        if terminal:
            if expected_status is not None and terminal != expected_status:
                raise RuntimeError(f"Session {session_id} ended with status {terminal}.")
            break
        next_offset = statuses[-1]["offset"] + 1

    events = client.get(events_url, headers=admin, params={
        "min_offset": message_offset, "wait_for_data": 0, "trace_id": trace_id,
    }).raise_for_status().json()
    return session_id, events


def check_live_agent(expect_review_retry: bool) -> None:
    load_dotenv(".env")
    with httpx.Client(base_url=BASE_URL, timeout=125) as client:
        scenarios = [
            ("Shipping policy", "How much is standard shipping on a $60 merchandise subtotal?"),
            ("Save preference", "Please remember that I prefer email for delivery updates."),
            ("Recall preference", "What delivery update channel do I have saved?"),
            ("Order status", ORDER_QUESTION),
        ]
        for label, prompt in scenarios:
            session_id, events = send_turn(client, prompt)
            reply = " ".join(
                event["data"]["message"] for event in events
                if event["kind"] == "message" and event["source"] == "ai_agent"
            )
            calls = [
                call for event in events if event["kind"] == "tool"
                for call in event["data"]["tool_calls"]
            ]
            reviews = sum(
                event["kind"] == "status" and event["data"].get("message") == "Reviewing message"
                for event in events
            )
            print(f"{label} ({session_id}), reviews={reviews}: {reply}", flush=True)
            assert reviews >= 1, f"No draft went through message review in {session_id}."

            if label == "Shipping policy":
                assert re.search(r"\b6\.95\b", reply), reply
            elif label == "Save preference":
                assert any(
                    call["tool_id"].endswith(":save_delivery_update_preference")
                    and call["result"]["data"] == {"saved_delivery_update_channel": "email"}
                    for call in calls
                ), calls
                assert "saved" in reply.lower() and "email" in reply.lower(), reply
                assert not re.search(r"(?:we(?:'ll| will) send|you(?:'ll| will) (?:get|receive))", reply.lower()), reply
            elif label == "Recall preference":
                assert "email" in reply.lower(), reply
                assert not any(
                    call["tool_id"].endswith(":save_delivery_update_preference") for call in calls
                ), calls
            elif label == "Order status":
                assert any(
                    call["tool_id"].endswith(":check_order_status")
                    and call["arguments"] == {"order_id": "1234"}
                    and "shipped, expected Thursday" in call["result"]["data"]
                    for call in calls
                ), calls
                assert "shipped" in reply.lower() and "thursday" in reply.lower(), reply
                assert WRONG_DRAFT not in reply, reply
                if expect_review_retry:
                    assert reviews >= 2, "The injected draft should require a second review."


def run_review_fixture_server() -> None:
    """Replace one draft in a test process, then let the real reviewer handle it."""
    from parlant.adapters.nlp.litellm_service import LiteLLMReactGenerator
    from parlant.core.nlp.react import StepCompleted, TextPart

    from main import main

    original = LiteLLMReactGenerator.stream_step
    injected = False

    async def inject_wrong_draft(self, history, *args, **kwargs):
        nonlocal injected
        is_order_check = any(ORDER_QUESTION in message.text for message in history)
        async for event in original(self, history, *args, **kwargs):
            if (
                is_order_check and not injected and isinstance(event, StepCompleted)
                and not event.result.needs_tools and event.result.message.text.strip()
            ):
                injected = True
                print("Injected the incorrect order draft before review.", flush=True)
                message = replace(event.result.message, parts=[TextPart(text=WRONG_DRAFT)])
                event = replace(event, result=replace(event.result, message=message))
            yield event

    with patch.object(LiteLLMReactGenerator, "stream_step", inject_wrong_draft):
        asyncio.run(main())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review-fixture-server", action="store_true")
    mode.add_argument("--expect-review-retry", action="store_true")
    args = parser.parse_args()
    if args.review_fixture_server:
        run_review_fixture_server()
    else:
        check_live_agent(args.expect_review_retry)
