"""Generate the public report from examples defined here, without reading traces."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from execution_graph import COMPLETION, build_graph
from execution_report import write_report

EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)
ORDER_REQUEST = "Where is my order 1234?"
FEEDBACK = "Use the Thursday delivery estimate from the order status result."


def timestamp(ms):
    return (EPOCH + timedelta(milliseconds=ms)).isoformat(timespec="milliseconds")


def event(name, time, **attributes):
    return {"name": name, "timestamp": timestamp(time), "attributes": attributes}


def completion_output(message):
    return {"retail.llm.streaming": True, "retail.llm.output": [{"index": 0, "delta": message}]}


def demo_turn(case, *, order_id="1234", tool_day="Thursday", first_draft=None, parallel=False, retry=False):
    trace_id = f"demo-{case.replace('_', '-')}"
    session_id = f"{trace_id}-session"
    final_time = 3900 if retry else 2900
    prompt = ("Where is order 1234, and what is its tracking number?" if parallel else ORDER_REQUEST)
    messages = [{"role": "user", "content": prompt}]
    spans = []
    draft = f"Your order is expected {first_draft or tool_day}."
    if parallel:
        draft += " Your tracking number is DEMO-1234."
    attempts = [(draft, not retry, 1900)]
    if retry:
        attempts.append((f"Your order is expected {tool_day}.", True, 2900))

    def span(span_id, name, start, end, *, parent="turn", attributes=None, events=()):
        spans.append({
            "name": name, "context": {"trace_id": trace_id, "span_id": span_id},
            "parent_id": parent, "start_time": timestamp(start), "end_time": timestamp(end),
            "attributes": attributes or {}, "events": events,
        })

    span(
        "turn", "compass.engine.process", 0, final_time + 260, parent=None,
        attributes={"session_id": session_id, "outcome": "completed", "reply_emitted": True},
        events=[event("retail.customer_message", 60, content=prompt)],
    )
    span("match", "compass.matcher.fill", 65, 770)

    item = "wool throw blanket" if order_id == "5678" else "ceramic table lamp"
    order_result = f"Order {order_id} ({item}): shipped, expected {tool_day}."
    tools = [("check_order_status", "order-call", order_result, 1420, 1700)]
    if parallel:
        tools.append(("track_shipment", "tracking-call", "Tracking number DEMO-1234.", 1490, 1800))
    arguments = {"order_id": order_id}
    tool_calls = [
        {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}
        for name, call_id, _, _, _ in tools
    ]
    requests = [
        event("tool.requested", 1405, tool_call_id=call_id, tool_name=name, arguments=arguments)
        for name, call_id, _, _, _ in tools
    ]
    span("respond", "compass.responder.respond", 795, final_time + 1, events=[
        event("retail.messages_emitted", final_time, messages=[attempts[-1][0]]),
    ])
    span("select", "compass.loop.step", 800, 1810, parent="respond", events=requests)
    span("choose-tools", COMPLETION, 805, 1400, parent="select", attributes={
        "retail.llm.input": messages, **completion_output({"tool_calls": tool_calls}),
    })
    draft_input = messages + [{"role": "assistant", "tool_calls": tool_calls}]
    for name, call_id, result, start, end in tools:
        span(call_id, "compass.tool_runner.run", start, end, parent="select", events=[
            event("tool.called", start, tool_name=name, tool_call_id=call_id, arguments=arguments),
            event("tool.result", end - 1, tool_name=name, tool_call_id=call_id, result=result),
        ])
        draft_input.append({"role": "tool", "tool_call_id": call_id, "content": result})

    for index, (text, passed, start) in enumerate(attempts, start=1):
        step_id = f"draft-step-{index}"
        span(step_id, "compass.loop.step", start - 1, start + 930, parent="respond", events=[
            event("retail.message_reviewed", start + 921, draft=text, passed=passed,
                  feedback=None if passed else FEEDBACK),
        ])
        model_input = draft_input if index == 1 else draft_input + [{"role": "system", "content": FEEDBACK}]
        span(f"draft-{index}", COMPLETION, start, start + 450, parent=step_id, attributes={
            "retail.llm.input": model_input, **completion_output({"content": text}),
        })
        span(f"review-{index}", "compass.reviewer.review_message", start + 480, start + 920, parent=step_id)

    span("prefill", "compass.rule_ranker.prefill", final_time + 20, final_time + 250)
    return build_graph(enumerate(spans), source="Synthetic demo trace", trace_id=trace_id, session_id=session_id)


def demo_graphs():
    return [
        ("baseline", 1, demo_turn("baseline")),
        ("wrong_order", 1, demo_turn("wrong_order", order_id="5678", tool_day="Friday")),
        ("wrong_backend_result", 1, demo_turn("wrong_backend_result", tool_day="Friday")),
        ("wrong_draft", 1, demo_turn("wrong_draft", first_draft="Friday")),
        ("review_recovery", 1, demo_turn("review_recovery", first_draft="Friday", retry=True)),
        ("parallel_tools", 1, demo_turn("parallel_tools", parallel=True)),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write_report(demo_graphs(), args.output, note="Synthetic traces · Illustrative timing")
    print(f"Rendered the synthetic demo to {args.output}")


if __name__ == "__main__":
    main()
