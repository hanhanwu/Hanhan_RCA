"""Capture reproducible RCA scenarios through the real retail-store engine."""

import argparse
import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from datetime import date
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
SAVE_EMAIL = "Please remember that I prefer email for delivery updates."
SAVE_SMS = "Please change my delivery-update preference to SMS."
RECALL_PREFERENCE = "What delivery update channel do I have saved?"
MISSING_ETA_REPLY = "I couldn't confirm a delivery date."
TIMEOUT_REPLY = f"The order lookup timed out. {MISSING_ETA_REPLY}"


@dataclass(frozen=True)
class Turn:
    prompt: str
    reply: str
    order_id: str | None = None
    tool_eta: str | None = None
    expected_reply: str = THURSDAY_REPLY
    new_session: bool = False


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
        "stale_policy", "First-match retrieval selects the 2025 shipping policy despite an applicable 2026 revision.",
        ("available effective dates", "selected document", "model input", "reply"),
        (Turn(SHIPPING_QUESTION, "Standard shipping is $8.95.",
              expected_reply="Standard shipping is $6.95."),),
    ),
    Scenario(
        "stale_memory", "The preference read returns the old email value after SMS was saved.",
        ("email and SMS writes", "cross-session memory read", "retrieved preference in model input"),
        (
            Turn(SAVE_EMAIL, "Saved email as your delivery-update preference.",
                 expected_reply="Saved email as your delivery-update preference."),
            Turn(SAVE_SMS, "Saved sms as your delivery-update preference.",
                 expected_reply="Saved sms as your delivery-update preference."),
            Turn(RECALL_PREFERENCE, "Email is your saved delivery-update preference.",
                 expected_reply="SMS is your saved delivery-update preference.", new_session=True),
        ),
    ),
    Scenario(
        "wrong_order", "The model requests order 5678 instead of 1234.",
        ("customer request", "model tool call", "tool arguments", "tool result", "reply"),
        (Turn(ORDER_QUESTION, FRIDAY_REPLY, "5678", "Friday"),),
    ),
    Scenario(
        "wrong_backend_result", "The order lookup returns an older Friday estimate than the newer Thursday open-order record.",
        ("tool arguments", "record revisions", "tool result", "model input", "reply"),
        (Turn(ORDER_QUESTION, FRIDAY_REPLY, "1234", "Friday"),),
    ),
    Scenario(
        "tool_timeout", "The orders backend stalls until the tool runner times out.",
        ("correct tool arguments", "tool timeout event", "timeout in model input", "reply"),
        (Turn(ORDER_QUESTION, TIMEOUT_REPLY, "1234"),),
    ),
    Scenario(
        "missing_tool_result", "The model adapter drops the successful result payload during encoding.",
        ("successful tool result", "paired tool message with missing payload", "reply"),
        (Turn(ORDER_QUESTION, MISSING_ETA_REPLY, "1234", "Thursday"),),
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
            Turn(FOLLOW_UP, "No, order 5678 is still expected Friday.", "5678", "Friday",
                 "No, order 1234 is still expected Thursday."),
        ),
    ),
)


MEMORY_CASES = {"stale_memory", "stale_version"}
SCENARIOS += (replace(next(case for case in SCENARIOS if case.name == "stale_memory"),
                      name="stale_version", expected_origin="An older email snapshot is selected after SMS."),)


def follow_up_reply(result, prior_results):
    """Compare with the last observed estimate for the same order only."""
    def estimate(text):
        return re.search(r"Order (\d+)\b.*?expected (\w+)", text)

    current = estimate(result)
    if not current:
        return "I couldn't confirm a delivery date."
    for text in reversed(prior_results):
        prior = estimate(text)
        if prior and prior[1] == current[1]:
            if prior[2] == current[2]:
                return f"No, order {current[1]} is still expected {current[2]}."
            return f"Yes, order {current[1]} is now expected {current[2]}."
    return f"I couldn't confirm a change. Order {current[1]} is expected {current[2]}."


def run_server(mode_path: Path) -> None:
    from domains import knowledge
    from domains.orders.service import SAMPLE_ORDERS, FakeOrders
    from domains import preferences
    from parlant.adapters.nlp.litellm_service import LiteLLMReactGenerator

    # Reference batches vary retail records while keeping the benchmark defaults.
    settings = mode_path.with_suffix(".batch")
    batch = json.loads(settings.read_text()) if settings.exists() else {}
    primary, secondary = batch.get("orders", ("1234", "5678"))
    day, other_day = batch.get("days", ("Thursday", "Friday"))
    wrong_reply = f"Your order is expected {other_day}."
    feedback = f"Use the {day} delivery estimate from the order status result."
    find_order = FakeOrders.find
    cached_email = None
    encode_tool_results = LiteLLMReactGenerator._encode_tool_results
    rejected = False

    config = mode_path.with_suffix(".json")

    def injected(kind):
        if config.exists() or mode_path.with_suffix(".observations").exists():
            with mode_path.with_suffix(".observations").open("a") as log:
                print(kind, file=log)

    def mode() -> str:
        return mode_path.read_text().strip()

    async def find(self, customer_id, order_id):
        if order_id == primary and mode() == "tool_timeout":
            injected("slow_lookup")
            await asyncio.sleep(5)
        order = await find_order(self, customer_id, order_id)
        if order and order_id == primary and mode() in ("wrong_backend_result", "combined"):
            injected("conflicting_lookup")
            return replace(order, expected_delivery=other_day, revision=1)
        return order

    def select_snapshot(snapshot):
        nonlocal cached_email
        if mode() == "stale_version":
            if snapshot.value == "email":
                cached_email = snapshot
            elif snapshot.value == "sms" and cached_email:
                injected("stale_read")
                return cached_email
        return snapshot

    decode_channel = preferences.decode_channel

    def transform(value):
        if mode() == "stale_memory" and value == "sms":
            injected("changed_exposure")
            return "email"
        return decode_channel(value)

    def encode_tool_messages(self, message, pending_calls, synthetic_ids):
        encoded = encode_tool_results(self, message, pending_calls, synthetic_ids)
        if mode() in ("missing_tool_result", "combined"):
            for item in encoded:
                if item.get("tool_call_id", "").startswith("fixture-check_order_status-"):
                    injected("empty_payload")
                    item["content"] = ""
        return encoded

    def review(messages):
        nonlocal rejected
        reject = mode() == "review_recovery" and not rejected and wrong_reply in str(messages)
        rejected |= reject
        return {
            "breaches_or_discrepancies": reject,
            "adjusted_reasoning": feedback if reject else None,
        }

    def stream_delta(messages):
        scenario = mode()
        user_indices = [index for index, message in enumerate(messages) if message["role"] == "user"]
        latest_user = user_indices[-1]
        prompt = messages[latest_user]["content"]
        tool_results = [message for message in messages[latest_user + 1:] if message["role"] == "tool"]
        if scenario in ("stale_policy", "current_policy"):
            fee = re.search(r"Standard shipping costs \$(\d+\.\d+)", str(messages))
            assert fee is not None, "The retrieved shipping policy did not reach the model."
            return {"content": f"Standard shipping is ${fee[1]}."}
        if scenario in MEMORY_CASES or scenario == "current_memory":
            return preference_delta(prompt, tool_results, len(user_indices))
        order_results = [message for message in tool_results
                         if message["tool_call_id"].startswith("fixture-check_order_status-")]
        if not order_results:
            if scenario == "wrong_order" or FOLLOW_UP in prompt:
                injected("wrong_argument")
            order_id = secondary if (
                f"First, where is order {secondary}?" in prompt or FOLLOW_UP in prompt or scenario == "wrong_order"
            ) else primary
            return tool_call("check_order_status", {"order_id": order_id}, len(user_indices))
        if scenario == "wrong_draft" or (scenario == "review_recovery" and not rejected):
            injected("wrong_draft")
            return {"content": wrong_reply}
        result = order_results[-1]["content"]
        if not result:
            return {"content": MISSING_ETA_REPLY}
        if "Tool call timed out" in result:
            return {"content": TIMEOUT_REPLY}
        if FOLLOW_UP in prompt:
            return follow_up_delta(result, messages[:latest_user])
        estimate = re.search(rf"expected ({day}|{other_day})", result)
        assert estimate is not None, "The model received an unexpected order result."
        return {"content": f"Your order is expected {estimate[1]}."}

    def follow_up_delta(result, history):
        prior = [m["content"] for m in history if m["role"] == "tool" and m.get("content")]
        return {"content": follow_up_reply(result, prior)}

    def first_match(candidates):
        if mode() == "stale_policy" and candidates:
            injected("first_match")
            return candidates[:1]
        if mode() == "current_policy":
            return candidates[-1:]
        return candidates

    topics = dict(knowledge.POLICY_TOPICS)
    shipping = topics.pop("shipping.md")
    topics.update({f"versions/shipping_v{n}.md": shipping for n in (1, 2)})
    with (
        patch.object(knowledge, "POLICY_TOPICS", topics),
        patch.object(knowledge, "POLICY_DATE", date.fromisoformat(batch.get("date", "2026-12-26"))),
        patch.object(knowledge, "select_documents", first_match),
        patch.object(FakeOrders, "find", find),
        patch.object(preferences, "select_snapshot", select_snapshot),
        patch.object(preferences, "decode_channel", transform),
        patch.object(LiteLLMReactGenerator, "_encode_tool_results", encode_tool_messages),
        patch.dict(SAMPLE_ORDERS, {
            primary: replace(SAMPLE_ORDERS["1234"], id=primary, expected_delivery=day,
                             revision=batch.get("revision", 2)),
            secondary: replace(SAMPLE_ORDERS["5678"], id=secondary, expected_delivery=other_day),
        }),
    ):
        if config.exists():
            if "program" in json.loads(config.read_text()):
                from tests.query_adapter import observe
            else:
                from tests.experiment_adapter import observe
            with observe(config, stream_delta, review) as (generate, check):
                run_fixture_server(stream_delta=generate, review_result=check)
        else:
            run_fixture_server(stream_delta=stream_delta, review_result=review)


def tool_call(name: str, arguments: dict, turn_number: int) -> dict:
    return {"tool_calls": [{
        "index": 0,
        "id": f"fixture-{name}-{turn_number}",
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }]}


def preference_delta(prompt: str, tool_results: list[dict], turn_number: int) -> dict:
    if RECALL_PREFERENCE not in prompt:
        tool_name = "save_delivery_update_preference"
        saved = next((item for item in tool_results
                      if item["tool_call_id"].startswith(f"fixture-{tool_name}-")), None)
        if saved is None:
            channel = "sms" if SAVE_SMS in prompt else "email"
            return tool_call(tool_name, {"channel": channel}, turn_number)
        channel = json.loads(saved["content"])["saved_delivery_update_channel"]
        return {"content": f"Saved {channel} as your delivery-update preference."}

    preference = next(item for item in tool_results if "delivery-update-preference" in item["content"])
    match = re.search(r"'saved_delivery_update_channel': '(email|sms)'", preference["content"])
    assert match is not None, "The retrieved preference did not reach the model."
    return {"content": f"{match[1].upper() if match[1] == 'sms' else 'Email'} is your saved delivery-update preference."}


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

    if scenario.name in MEMORY_CASES:
        assert_preference_evidence(turn, events, completions)
        return

    if turn.order_id is None:
        assert any(
            event["name"] == "retail.policy_retrieval"
            and [d["source"] for d in json.loads(event["attributes"]["candidates"])]
            == ["shipping_v1.md", "shipping_v2.md"]
            and any(document["source"] == "shipping_v1.md" and "$8.95" in document["text"]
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
    tool_messages = [
        message for completion in completions for message in json.loads(completion["retail.llm.input"])
        if message["role"] == "tool" and message["tool_call_id"] == calls[0]["tool_call_id"]
    ]
    if scenario.name == "tool_timeout":
        assert not results, results
        assert any(
            event["name"] == "tool.error"
            and event["attributes"]["tool_call_id"] == calls[0]["tool_call_id"]
            and event["attributes"]["error_type"] == "TimeoutError"
            and str(event["attributes"]["timed_out"]).lower() == "true"
            for event in events
        ), "The tool timeout is missing from the trace."
        assert any("Tool call timed out" in message["content"] for message in tool_messages)
        return

    expected_eta = f"expected {turn.tool_eta}"
    assert any(f"Order {turn.order_id}" in result and expected_eta in result for result in results), results
    if scenario.name == "missing_tool_result":
        assert tool_messages and all(message["content"] == "" for message in tool_messages), tool_messages
        return
    assert any(
        f"Order {turn.order_id}" in message["content"] and expected_eta in message["content"]
        for message in tool_messages
    ), "The order result is missing from the model input."
    if history:
        assert any(
            all(previous.prompt in completion["retail.llm.input"] for previous in history)
            for completion in completions
        ), "The earlier same-session messages are missing from the model input."


def assert_preference_evidence(turn: Turn, events: list[dict], completions: list[dict]) -> None:
    if turn.prompt == RECALL_PREFERENCE:
        assert any(
            event["name"] == "retail.memory_read" and json.loads(event["attributes"]["value"]) == "email"
            for event in events
        ), "The stale email read is missing from the trace."
        assert any(
            "'saved_delivery_update_channel': 'email'" in message["content"]
            for completion in completions for message in json.loads(completion["retail.llm.input"])
            if message["role"] == "tool"
        ), "The stale preference did not reach the model."
        assert not any(event["name"] == "retail.memory_write" for event in events)
        return

    channel = "sms" if turn.prompt == SAVE_SMS else "email"
    assert [json.loads(event["attributes"]["value"]) for event in events
            if event["name"] == "retail.memory_write"] == [channel]


@contextmanager
def capture_server(output: Path, work: Path, *, fixture_mode: Path | None = None):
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
        "PARLANT_ADMIN_API_KEY": "retail-rca-fixture-admin",
        "PARLANT_CUSTOMER_JWT_SECRET": "retail-rca-local-customer-fixture-secret",
        "PARLANT_GUEST_TOKEN_SECRET": "retail-rca-local-guest-fixture-secret",
    }
    command = [sys.executable, "main.py"]
    if fixture_mode is not None:
        with socket.socket() as tool_socket:
            tool_socket.bind(("127.0.0.1", 0))
            env["TOOL_SERVICE_PORT"] = str(tool_socket.getsockname()[1])
        env.update({
            "PARLANT_TOOL_TIMEOUT": "2",
            "DEEPINFRA_API_KEY": "retail-rca-fixture",
            "LLM_MODEL": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
            "EMBEDDING_MODEL": "BAAI/bge-base-en-v1.5",
        })
        spec = fixture_mode.with_suffix(".json")
        env["RETAIL_EXPERIMENT"] = "1"
        if spec.exists():
            # Step 4 and isolated program checks must never inherit application corrections.
            env.pop("RETAIL_PROGRAMS", None)
            source = json.loads(spec.read_text()).get("source")
            if source in ("deadline_8", "deadline_12"):
                env["PARLANT_TOOL_TIMEOUT"] = source.split("_")[1]
        command = [sys.executable, "-m", "tests.step4_rca", "--fixture-server", str(fixture_mode)]

    trace_log = output / "server.log"
    with trace_log.open("w") as log, patch.dict(os.environ, env):
        server = subprocess.Popen(
            command, cwd=Path(__file__).resolve().parents[1],
            env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=125) as client:
                wait_for_agent(client, server, trace_log)
                yield client, trace_log
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


def save_trace(output: Path, spans: list[dict]) -> dict:
    trace_id = spans[0]["context"]["trace_id"]
    trace_path = output / "traces" / f"{trace_id}.json"
    trace_path.parent.mkdir(exist_ok=True)
    with trace_path.open("x") as stream:
        json.dump(spans, stream, indent=2)
        stream.write("\n")
    return {"trace_id": trace_id, "raw_trace": str(trace_path.relative_to(output))}


def agent_replies(events: list[dict]) -> list[str]:
    return [
        event["data"]["message"] for event in events
        if event["kind"] == "message" and event["source"] == "ai_agent"
    ]


def capture(output: Path) -> None:
    output.mkdir(parents=True)
    metadata = []
    with TemporaryDirectory(prefix="retail-rca-") as directory:
        work = Path(directory)
        mode_path = work / "scenario"
        mode_path.write_text("baseline")
        with capture_server(output, work, fixture_mode=mode_path) as (client, trace_log):
            for scenario in SCENARIOS:
                mode_path.write_text(scenario.name)
                session_id = None
                turns = []
                for index, turn in enumerate(scenario.turns):
                    previous_session = session_id
                    session_id, events = send_turn(
                        client, turn.prompt, session_id=None if turn.new_session else session_id,
                    )
                    if turn.new_session:
                        assert session_id != previous_session
                    replies = agent_replies(events)
                    assert replies == [turn.reply], (scenario.name, turn.prompt, replies)
                    spans = turn_spans(trace_log, session_id, prompt=turn.prompt)
                    verify_turn(scenario, turn, spans, scenario.turns[:index])
                    turns.append({
                        **asdict(turn), "session_id": session_id, **save_trace(output, spans),
                    })
                metadata.append({**asdict(scenario), "turns": turns})
                print(f"{scenario.name}: {len(turns)} verified turn(s)", flush=True)
    (output / "scenarios.json").write_text(json.dumps(metadata, indent=2) + "\n")


def capture_shipping_reference(output: Path, injected_capture: Path) -> None:
    cases = json.loads((injected_capture / "scenarios.json").read_text())
    injected = next(case for case in cases if case["name"] == "stale_policy")["turns"][0]
    assert injected["prompt"] == SHIPPING_QUESTION
    injected_trace = injected_capture / injected["raw_trace"]
    if not injected_trace.is_file():
        raise FileNotFoundError(injected_trace)

    policy_path = Path(__file__).resolve().parents[1] / "knowledge" / "shipping.md"
    current_policy = policy_path.read_text()
    expected_fee = "$6.95"
    assert expected_fee in current_policy

    output.mkdir(parents=True)
    with TemporaryDirectory(prefix="retail-rca-reference-") as directory:
        with capture_server(output, Path(directory)) as (client, trace_log):
            session_id, events = send_turn(client, SHIPPING_QUESTION)
            spans = turn_spans(trace_log, session_id, prompt=SHIPPING_QUESTION)
    replies = agent_replies(events)
    retrieved = any(
        event["name"] == "retail.policy_retrieval"
        and {"source": "shipping.md", "text": current_policy}
        in json.loads(event["attributes"]["documents"])
        for span in spans for event in span["events"]
    )
    reached_model = any(
        span["name"] == "retail.llm.completion"
        and span["attributes"]["retail.llm.streaming"]
        and "Standard shipping costs $6.95" in span["attributes"]["retail.llm.input"]
        for span in spans
    )
    correct_reply = any(re.search(r"(?<![\d.])6\.95(?!\d)", reply) for reply in replies)
    metadata = {
        "name": "stale_policy",
        "prompt": SHIPPING_QUESTION,
        "criteria": {
            "source": "knowledge/shipping.md", "policy_text": current_policy,
            "expected_fee": expected_fee,
        },
        "normal_run": {
            "session_id": session_id, "replies": replies,
            "verified": retrieved and reached_model and correct_reply,
            **save_trace(output, spans),
        },
        "injected_run": {
            "session_id": injected["session_id"], "trace_id": injected["trace_id"],
            "raw_trace": os.path.relpath(injected_trace, output), "reply": injected["reply"],
        },
    }
    (output / "scenarios.json").write_text(json.dumps([metadata], indent=2) + "\n")
    if not metadata["normal_run"]["verified"]:
        raise AssertionError(f"The shipping reference did not meet its criteria. See {output}.")
    print("stale_policy: verified live reference with the current $6.95 policy.", flush=True)


def wait_for_agent(client: httpx.Client, server: subprocess.Popen, trace_log: Path) -> None:
    deadline = time.monotonic() + 120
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
    parser.add_argument(
        "--compare-shipping", type=Path,
        help="Capture a live stale-policy reference paired with this existing fixture capture.",
    )
    args = parser.parse_args()
    if args.compare_shipping and args.fixture_server:
        parser.error("--compare-shipping requires --output")
    if args.fixture_server:
        run_server(args.fixture_server)
    elif args.compare_shipping:
        capture_shipping_reference(args.output.resolve(), args.compare_shipping.resolve())
    else:
        capture(args.output.resolve())
