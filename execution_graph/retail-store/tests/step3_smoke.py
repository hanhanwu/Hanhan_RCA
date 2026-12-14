"""Exercise local turn tracing with the real Parlant engine."""

import argparse
import asyncio
import json
import os
import re
import time
from pathlib import Path
from unittest.mock import patch

import httpx
from dotenv import load_dotenv

from tests.step2_smoke import ORDER_QUESTION, WRONG_DRAFT, send_turn

PARALLEL_QUESTION = "What is the order status and tracking number for order 1234?"
SEQUENTIAL_QUESTION = "For order 1234, check the status before looking up the tracking number."
FAILURE_QUESTION = "Show the status of order 1234 (trace failure fixture)."
SHIPPING_QUESTION = "How much is standard shipping on a $60 merchandise subtotal?"


def run_fixture_server(*, stream_delta=None, review_result=None):
    """Use deterministic LiteLLM responses while running the real engine."""
    from contextvars import ContextVar

    import litellm
    from litellm.types.utils import ModelResponseStream
    from parlant.adapters.nlp.litellm_service import LiteLLMSchematicGenerator

    from main import main

    schema = ContextVar("fixture_schema", default="")
    original_generate = LiteLLMSchematicGenerator.do_generate
    order_drafted = False
    review_rejected = False
    usage = {"prompt_tokens": 18, "completion_tokens": 9, "total_tokens": 27}

    async def generate(generator, *args, **kwargs):
        token = schema.set(generator.schema.__name__)
        try:
            return await original_generate(generator, *args, **kwargs)
        finally:
            schema.reset(token)

    async def embed(*, input, dimensions=768, **kwargs):
        return litellm.EmbeddingResponse(
            data=[{"index": index, "embedding": [1.0] + [0.0] * (dimensions - 1)}
                  for index, _ in enumerate(input)],
            usage=usage,
        )

    async def complete(*, model, messages, stream=False, **kwargs):
        nonlocal order_drafted, review_rejected
        if not stream:
            outputs = {
                "RuleSignalPropositionSchema": {
                    "rationale": "fixture",
                    "signals": [f"retail storefront topic {i}" for i in range(10)],
                    "anti_signals": [f"unrelated topic {i}" for i in range(10)],
                },
                "RuleRelativityPropositionSchema": {
                    "rationale": "fixture", "references_other_policies": False,
                },
                "RuleTitlePropositionSchema": {"title": "Fixture rule", "rationale": "fixture"},
                "RuleRankSchema": {"s": 5},
            }
            if schema.get() == "ReviewSchema":
                if review_result is None:
                    rejected = not review_rejected and WRONG_DRAFT in str(messages)
                    review_rejected |= rejected
                    result = {
                        "breaches_or_discrepancies": rejected,
                        "adjusted_reasoning": "Use the order status result." if rejected else None,
                    }
                else:
                    result = review_result(messages)
            else:
                result = outputs[schema.get()]
            return litellm.ModelResponse(
                model=model,
                choices=[{"message": {"role": "assistant", "content": json.dumps(result)}}],
                usage=usage,
            )

        if stream_delta is not None:
            return streamed_response(model, stream_delta(messages))

        prompt = next(message["content"] for message in reversed(messages) if message["role"] == "user")
        completed_tools = {
            message["tool_call_id"].removeprefix("fixture-")
            for message in messages
            if message["role"] == "tool" and message.get("tool_call_id", "").startswith("fixture-")
        }
        if FAILURE_QUESTION in prompt:
            raise RuntimeError("Trace smoke test: controlled provider failure.")

        calls = []
        if not completed_tools:
            if PARALLEL_QUESTION in prompt:
                calls = [("check_order_status", {"order_id": "1234"}),
                         ("track_shipment", {"order_id": "1234"})]
            elif ORDER_QUESTION in prompt:
                calls = [("check_order_status", {"order_id": "1234"})]
            elif "Please remember" in prompt:
                calls = [("save_delivery_update_preference", {"channel": "email"})]
            elif SEQUENTIAL_QUESTION in prompt:
                calls = [("check_order_status", {"order_id": "1234"})]
        elif SEQUENTIAL_QUESTION in prompt and "track_shipment" not in completed_tools:
            calls = [("track_shipment", {"order_id": "1234"})]

        if calls:
            delta = {"tool_calls": [
                {"index": index, "id": f"fixture-{name}", "type": "function",
                 "function": {"name": name, "arguments": json.dumps(args)}}
                for index, (name, args) in enumerate(calls)
            ]}
        else:
            answer = "Your ceramic table lamp shipped and is expected Thursday."
            if SHIPPING_QUESTION in prompt:
                answer = "Standard shipping is $6.95."
            elif "Please remember" in prompt:
                answer = "Saved email as your delivery-update preference."
            elif "What delivery update channel" in prompt:
                answer = "Email is your saved delivery-update preference."
            elif ORDER_QUESTION in prompt and not order_drafted:
                order_drafted = True
                answer = WRONG_DRAFT
            delta = {"content": answer}

        return streamed_response(model, delta)

    def streamed_response(model, delta):
        async def chunks():
            yield ModelResponseStream(
                model=model,
                choices=[{"index": 0, "delta": delta,
                          "finish_reason": "tool_calls" if "tool_calls" in delta else "stop"}],
                usage=usage,
            )

        return chunks()

    with (
        patch.object(litellm, "acompletion", complete),
        patch.object(litellm, "aembedding", embed),
        patch.object(LiteLLMSchematicGenerator, "do_generate", generate),
    ):
        asyncio.run(main())


def read_spans(path: Path) -> list[dict]:
    output = path.read_text()
    decoder = json.JSONDecoder()
    spans = []
    for match in re.finditer(r'^\{\n    "name":', output, re.MULTILINE):
        try:
            span, _ = decoder.raw_decode(output, match.start())
        except json.JSONDecodeError:
            continue
        spans.append(span)
    return spans


def turn_spans(path: Path, session_id: str, *, prompt: str | None = None) -> list[dict]:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        spans = read_spans(path)
        turn = next(
            (span for span in spans if span["name"] == "compass.engine.process"
             and span["attributes"].get("session_id") == session_id
             and (prompt is None or any(
                 event["name"] == "retail.customer_message"
                 and json.loads(event["attributes"]["content"]) == prompt
                 for candidate in spans
                 if candidate["context"]["trace_id"] == span["context"]["trace_id"]
                 for event in candidate["events"]
             ))),
            None,
        )
        if turn:
            return [span for span in spans if span["context"]["trace_id"] == turn["context"]["trace_id"]]
        time.sleep(0.25)
    raise AssertionError(f"No complete trace for session {session_id}")


def check_traces(path: Path):
    load_dotenv(".env")
    scenarios = [
        ("shipping", SHIPPING_QUESTION, "ready"),
        ("save", "Please remember that I prefer email for delivery updates.", "ready"),
        ("recall", "What delivery update channel do I have saved?", "ready"),
        ("order", ORDER_QUESTION, "ready"),
        ("parallel", PARALLEL_QUESTION, "ready"),
        ("sequential", SEQUENTIAL_QUESTION, "ready"),
        ("failure", FAILURE_QUESTION, "error"),
    ]
    with httpx.Client(base_url=f"http://127.0.0.1:{os.getenv('PORT', '8800')}", timeout=125) as client:
        previous_trace_ids = set()
        for label, prompt, expected_status in scenarios:
            session_id, _ = send_turn(client, prompt, expected_status=expected_status)
            spans = turn_spans(path, session_id)
            trace_id = spans[0]["context"]["trace_id"]
            assert trace_id not in previous_trace_ids
            previous_trace_ids.add(trace_id)
            span_ids = {span["context"]["span_id"] for span in spans}
            events = [event for span in spans for event in span["events"]]
            event_names = {event["name"] for event in events}
            assert all(span["start_time"] and span["end_time"] for span in spans)
            assert "retail.customer_message" in event_names
            if label == "failure":
                assert "process.failed" in event_names
                assert any(
                    span["name"] == "retail.llm.completion"
                    and span["status"]["status_code"] == "ERROR"
                    for span in spans
                )
                print(f"{label}: {session_id}", flush=True)
                continue

            model_spans = [span for span in spans if span["name"] == "retail.llm.completion"]
            assert model_spans and all(span["parent_id"] in span_ids for span in model_spans)
            assert any(
                {"retail.llm.input", "retail.llm.output", "gen_ai.usage.input_tokens"}
                <= span["attributes"].keys() for span in model_spans
            )
            assert "retail.messages_emitted" in event_names
            assert "retail.message_reviewed" in event_names

            tools = [
                (span, event["attributes"])
                for span in spans for event in span["events"] if event["name"] == "tool.called"
            ]
            if label == "shipping":
                assert not tools
                assert "retail.open_orders_loaded" in event_names
                assert any(
                    event["name"] == "retail.policy_retrieval"
                    and "shipping.md" in event["attributes"]["documents"]
                    for event in events
                )
            elif label in {"save", "recall"}:
                operation = "write" if label == "save" else "read"
                assert any(
                    event["name"] == f"retail.memory_{operation}"
                    and json.loads(event["attributes"]["value"]) == "email"
                    for event in events
                )
            elif label == "order":
                assert [attrs["tool_name"] for _, attrs in tools] == ["check_order_status"]
                assert json.loads(tools[0][1]["arguments"]) == {"order_id": "1234"}
                assert any(
                    event["name"] == "tool.result" and "shipped" in event["attributes"]["result"]
                    for event in events
                )
                assert any(
                    event["name"] == "retail.message_reviewed"
                    and not json.loads(event["attributes"]["passed"])
                    for event in events
                )
                assert any(
                    event["name"] == "retail.message_reviewed"
                    and json.loads(event["attributes"]["passed"])
                    for event in events
                )
            elif label == "parallel":
                assert {attrs["tool_name"] for _, attrs in tools} == {
                    "check_order_status", "track_shipment"
                }
                assert len(tools) == 2
                assert tools[0][0]["parent_id"] == tools[1][0]["parent_id"]
                assert tools[0][0]["context"]["span_id"] != tools[1][0]["context"]["span_id"]
                assert max(span["start_time"] for span, _ in tools) < min(
                    span["end_time"] for span, _ in tools
                )
            elif label == "sequential":
                first, second = sorted(tools, key=lambda item: item[0]["start_time"])
                assert [first[1]["tool_name"], second[1]["tool_name"]] == [
                    "check_order_status", "track_shipment"
                ]
                assert first[0]["parent_id"] != second[0]["parent_id"]
                assert first[0]["end_time"] <= second[0]["start_time"]
            print(f"{label}: {session_id}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture-server", action="store_true")
    mode.add_argument("--trace-log", type=Path)
    arguments = parser.parse_args()
    if arguments.fixture_server:
        run_fixture_server()
    else:
        check_traces(arguments.trace_log)
