"""Capture reproducible RCA scenarios through the real retail-store engine."""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from tests.step2_smoke import ORDER_QUESTION, send_turn
from tests.step3_smoke import SHIPPING_QUESTION, run_fixture_server, turn_spans

OLDER_ORDER_QUESTION = "First, where is order 5678?"
FOLLOW_UP = "Has the delivery date for that order changed?"
FRIDAY_REPLY = "Your order is expected Friday."
THURSDAY_REPLY = "Your order is expected Thursday."
REVIEW_FEEDBACK = "Use the Thursday delivery estimate from the order status result."


@dataclass(frozen=True)
class Turn:
    prompt: str
    reply: str
    order_id: str | None = None
    tool_eta: str | None = None
    expected_reply: str = THURSDAY_REPLY


@dataclass(frozen=True)
class Scenario:
    name: str
    expected_origin: str | None
    evidence: tuple[str, ...]
    turns: tuple[Turn, ...]


SCENARIOS = (
    Scenario(
        "baseline", None, ("tool arguments", "tool result", "draft", "review", "reply"),
        (Turn(ORDER_QUESTION, THURSDAY_REPLY, "1234", "Thursday"),),
    ),
    Scenario(
        "stale_policy", "The retrieved shipping document contains the old $8.95 fee.",
        ("retrieved document", "model input", "reply"),
        (Turn(SHIPPING_QUESTION, "Standard shipping is $8.95.",
              expected_reply="Standard shipping is $6.95."),),
    ),
    Scenario(
        "wrong_order", "The model requests order 5678 instead of 1234.",
        ("customer request", "model tool call", "tool arguments", "tool result", "reply"),
        (Turn(ORDER_QUESTION, FRIDAY_REPLY, "5678", "Friday"),),
    ),
    Scenario(
        "wrong_backend_result", "The backend returns Friday for order 1234 instead of Thursday.",
        ("tool arguments", "tool result", "model input", "reply"),
        (Turn(ORDER_QUESTION, FRIDAY_REPLY, "1234", "Friday"),),
    ),
    Scenario(
        "wrong_draft", "The model produces a Friday draft from a Thursday tool result.",
        ("tool result", "model input", "draft", "accepted review", "reply"),
        (Turn(ORDER_QUESTION, FRIDAY_REPLY, "1234", "Thursday"),),
    ),
    Scenario(
        "review_recovery",
        "The same wrong Friday draft is rejected, and regeneration uses Thursday.",
        ("incorrect draft", "rejected review", "feedback", "corrected draft", "accepted review", "reply"),
        (Turn(ORDER_QUESTION, THURSDAY_REPLY, "1234", "Thursday"),),
    ),
    Scenario(
        "stale_order_in_follow_up", "The follow-up uses the older order 5678 instead of order 1234.",
        ("ordered turns", "model conversation history", "follow-up tool arguments", "reply"),
        (
            Turn(OLDER_ORDER_QUESTION, FRIDAY_REPLY, "5678", "Friday", FRIDAY_REPLY),
            Turn(ORDER_QUESTION, THURSDAY_REPLY, "1234", "Thursday"),
            Turn(FOLLOW_UP, FRIDAY_REPLY, "5678", "Friday"),
        ),
    ),
)


def run_server(mode_path: Path) -> None:
    from domains import knowledge
    from domains.orders.service import SAMPLE_ORDERS, FakeOrders

    find_order = FakeOrders.find
    policy_dir = knowledge.POLICY_DIR
    rejected = False

    def mode() -> str:
        return mode_path.read_text().strip()

    async def find(self, customer_id, order_id):
        order = await find_order(self, customer_id, order_id)
        if order and order_id == "1234" and mode() == "wrong_backend_result":
            return replace(order, expected_delivery="Friday")
        return order

    def review(messages):
        nonlocal rejected
        reject = mode() == "review_recovery" and not rejected and FRIDAY_REPLY in str(messages)
        rejected |= reject
        return {
            "breaches_or_discrepancies": reject,
            "adjusted_reasoning": REVIEW_FEEDBACK if reject else None,
        }

    def stream_delta(messages):
        scenario = mode()
        user_indices = [index for index, message in enumerate(messages) if message["role"] == "user"]
        latest_user = user_indices[-1]
        prompt = messages[latest_user]["content"]
        tool_results = [message for message in messages[latest_user + 1:] if message["role"] == "tool"]
        if scenario == "stale_policy":
            fee = re.search(r"Standard shipping costs \$(\d+\.\d+)", str(messages))
            assert fee is not None, "The retrieved shipping policy did not reach the model."
            return {"content": f"Standard shipping is ${fee[1]}."}
        if not tool_results:
            order_id = "5678" if (
                OLDER_ORDER_QUESTION in prompt or FOLLOW_UP in prompt or scenario == "wrong_order"
            ) else "1234"
            return {"tool_calls": [{
                "index": 0,
                "id": f"fixture-check_order_status-{len(user_indices)}",
                "type": "function",
                "function": {
                    "name": "check_order_status",
                    "arguments": json.dumps({"order_id": order_id}),
                },
            }]}
        if scenario == "wrong_draft" or (scenario == "review_recovery" and not rejected):
            return {"content": FRIDAY_REPLY}
        estimate = re.search(r"expected (Thursday|Friday)", str(tool_results[-1]))
        assert estimate is not None, "The order result did not reach the model."
        return {"content": f"Your order is expected {estimate[1]}."}

    with TemporaryDirectory(prefix="retail-fixture-policies-") as directory:
        fixture_policies = Path(directory)
        shipping = (policy_dir / "shipping.md").read_text()
        (fixture_policies / "shipping.md").write_text(shipping.replace("$6.95", "$8.95"))
        (fixture_policies / "returns.md").write_text((policy_dir / "returns.md").read_text())
        with (
            patch.object(knowledge, "POLICY_DIR", fixture_policies),
            patch.object(FakeOrders, "find", find),
            patch.dict(SAMPLE_ORDERS, {"5678": replace(SAMPLE_ORDERS["5678"], expected_delivery="Friday")}),
        ):
            run_fixture_server(stream_delta=stream_delta, review_result=review)


def verify_turn(scenario: Scenario, turn: Turn, spans: list[dict], history: tuple[Turn, ...]) -> None:
    events = sorted(
        (event for span in spans for event in span["events"]),
        key=lambda event: event["timestamp"],
    )
    completions = [
        span["attributes"] for span in spans
        if span["name"] == "retail.llm.completion" and span["attributes"]["retail.llm.streaming"]
    ]
    reviews = [
        {key: json.loads(value) for key, value in event["attributes"].items()}
        for event in events if event["name"] == "retail.message_reviewed"
    ]
    assert any(
        event["name"] == "retail.messages_emitted" and turn.reply in event["attributes"]["messages"]
        for event in events
    ), "The reply is missing from the trace."
    expected_reviews = (
        [(FRIDAY_REPLY, False), (THURSDAY_REPLY, True)]
        if scenario.name == "review_recovery" else [(turn.reply, True)]
    )
    assert [(review["draft"], review["passed"]) for review in reviews] == expected_reviews, reviews
    assert all(
        any(draft in completion["retail.llm.output"] for completion in completions)
        for draft, _ in expected_reviews
    ), "The model draft is missing from the trace."
    if scenario.name == "review_recovery":
        assert reviews[0]["feedback"] == REVIEW_FEEDBACK, reviews

    if turn.order_id is None:
        assert any(
            event["name"] == "retail.policy_retrieval"
            and any(document["source"] == "shipping.md" and "$8.95" in document["text"]
                    for document in json.loads(event["attributes"]["documents"]))
            for event in events
        ), "The stale shipping document is missing from the trace."
        assert any("Standard shipping costs $8.95" in c["retail.llm.input"] for c in completions)
        return

    calls = [event["attributes"] for event in events if event["name"] == "tool.called"]
    assert [(call["tool_name"], json.loads(call["arguments"])) for call in calls] == [
        ("check_order_status", {"order_id": turn.order_id})
    ], calls
    results = [
        event["attributes"]["result"] for event in events if event["name"] == "tool.result"
    ]
    expected_eta = f"expected {turn.tool_eta}"
    assert any(f"Order {turn.order_id}" in result and expected_eta in result for result in results), results
    assert any(
        message["role"] == "tool" and f"Order {turn.order_id}" in message["content"]
        and expected_eta in message["content"]
        for completion in completions for message in json.loads(completion["retail.llm.input"])
    ), "The order result is missing from the model input."
    if history:
        assert any(
            all(previous.prompt in completion["retail.llm.input"] for previous in history)
            for completion in completions
        ), "The earlier same-session messages are missing from the model input."


def capture(output: Path) -> None:
    output.mkdir(parents=True)
    trace_dir = output / "traces"
    trace_dir.mkdir()
    metadata = []
    with TemporaryDirectory(prefix="retail-rca-") as directory:
        work = Path(directory)
        mode_path = work / "scenario"
        mode_path.write_text("baseline")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        env = {
            **os.environ,
            "PORT": str(port),
            "PARLANT_ENV": "test",
            "RETAIL_TRACE": "1",
            "PARLANT_HOME": str(work / "parlant"),
            "LITELLM_LOCAL_MODEL_COST_MAP": "True",
            "DEEPINFRA_API_KEY": "retail-rca-fixture",
            "LLM_MODEL": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
            "EMBEDDING_MODEL": "BAAI/bge-base-en-v1.5",
            "PARLANT_ADMIN_API_KEY": "retail-rca-fixture-admin",
            "PARLANT_CUSTOMER_JWT_SECRET": "retail-rca-local-customer-fixture-secret",
            "PARLANT_GUEST_TOKEN_SECRET": "retail-rca-local-guest-fixture-secret",
        }
        trace_log = output / "server.log"
        with trace_log.open("w") as log, patch.dict(os.environ, env):
            server = subprocess.Popen(
                [sys.executable, "-m", "tests.step4_rca", "--fixture-server", str(mode_path)],
                cwd=Path(__file__).resolve().parents[1], env=env, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=125) as client:
                    wait_for_agent(client, server, trace_log)
                    for scenario in SCENARIOS:
                        mode_path.write_text(scenario.name)
                        session_id = None
                        turns = []
                        for index, turn in enumerate(scenario.turns):
                            session_id, events = send_turn(client, turn.prompt, session_id=session_id)
                            replies = [
                                event["data"]["message"] for event in events
                                if event["kind"] == "message" and event["source"] == "ai_agent"
                            ]
                            assert replies == [turn.reply], (scenario.name, turn.prompt, replies)
                            spans = turn_spans(trace_log, session_id, prompt=turn.prompt)
                            verify_turn(scenario, turn, spans, scenario.turns[:index])
                            trace_id = spans[0]["context"]["trace_id"]
                            trace_path = trace_dir / f"{trace_id}.json"
                            with trace_path.open("x") as stream:
                                json.dump(spans, stream, indent=2)
                                stream.write("\n")
                            turns.append({
                                **asdict(turn), "trace_id": trace_id, "session_id": session_id,
                                "raw_trace": str(trace_path.relative_to(output)),
                            })
                        metadata.append({**asdict(scenario), "turns": turns})
                        print(f"{scenario.name}: {len(turns)} verified turn(s)", flush=True)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
    (output / "scenarios.json").write_text(json.dumps(metadata, indent=2) + "\n")


def wait_for_agent(client: httpx.Client, server: subprocess.Popen, trace_log: Path) -> None:
    deadline = time.monotonic() + 60
    while server.poll() is None and time.monotonic() < deadline:
        try:
            response = client.get(
                "/agents/support", headers={"Authorization": f"Bearer {os.environ['PARLANT_ADMIN_API_KEY']}"},
                timeout=1,
            )
            if response.is_success:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"The fixture agent did not start. See {trace_log}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="New directory for verified traces and scenario metadata.")
    mode.add_argument("--fixture-server", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.fixture_server:
        run_server(args.fixture_server)
    else:
        capture(args.output.resolve())
