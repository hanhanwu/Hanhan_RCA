"""Parlant 4.0.9 ReAct integration. Per-inference history stays inside the active turn."""
import re

from parlant.adapters.nlp.litellm_service import LiteLLMReactGenerator
from parlant.core.nlp.react import Role, StepCompleted, TextDelta, TextPart

from .program import apply

STAGES = {"Tool request", "Model input", "Draft"}
ORDER = re.compile(r"\border\s*#?(\d+)\b", re.I)
RESULT = re.compile(r"Order (\d+) \(.*\): .*, expected (\w+)\.(?: Record revision \d+\.)?")


def requested(messages):
    """Resolve a single explicit ID or a direct reference to the preceding request."""
    if not messages:
        return None
    text = messages[-1]
    if len(messages) > 1 and re.search(r"\bthat order\b", text, re.I) and not re.search(r"\d", text):
        text = messages[-2]
    ids = set(ORDER.findall(text))
    if len(ids) == 1 and set(re.findall(r"\b\d+\b", text)) == ids:
        return ids.pop()
    return None


def result_row(part):
    if part.name != "check_order_status" or part.is_error or not isinstance(part.content, str):
        return None
    match = RESULT.fullmatch(part.content)
    if match:
        return dict(id=match[1], eta=match[2], result=part.content)


class RetailGenerator(LiteLLMReactGenerator):
    def __init__(self, programs, order_id, **kwargs):
        super().__init__(**kwargs)
        self.programs = programs
        self.order_id = order_id

    def _encode_tool_results(self, message, pending_calls, synthetic_ids):
        encoded = super()._encode_tool_results(message, pending_calls, synthetic_ids)
        spec = self.programs.get("Model input")
        if spec and self.order_id:
            rows = {p.call_id: row for p in message.tool_results if (row := result_row(p))}
            for item in encoded:
                row = rows.get(item.get("tool_call_id"))
                if row and not item.get("content"):
                    item["content"] = apply(spec, "", [row], order_id=self.order_id)
        return encoded

    async def stream_step(self, history, *args, **kwargs):
        rows = []
        for message in history:
            if message.role == Role.USER:
                rows.clear()
            for part in message.tool_results:
                row = result_row(part)
                if row and row["id"] == self.order_id:
                    rows.append(row)
        draft = self.programs.get("Draft") if len(rows) == 1 else None
        request = self.programs.get("Tool request")
        async for event in super().stream_step(history, *args, **kwargs):
            if draft and isinstance(event, TextDelta):
                continue  # Wait for the full draft before emitting any text.
            if isinstance(event, StepCompleted):
                message = event.result.message
                calls = message.tool_calls
                if request and self.order_id and len(calls) == 1 and calls[0].name == "check_order_status":
                    call = calls[0]
                    if set(call.args) == {"order_id"}:
                        selected = apply(request, call.args["order_id"], [dict(id=self.order_id)])
                        call.args = dict(order_id=selected)
                if draft and message.text:
                    text = message.text
                    # Only replace a single, unambiguous delivery estimate.
                    match = re.fullmatch(r"Your order is expected (\w+)\.", text)
                    if match and not calls:
                        eta = apply(draft, match[1], rows, order_id=self.order_id)
                        text = f"Your order is expected {eta}."
                        message.parts = [p for p in message.parts if not isinstance(p, TextPart)]
                        message.parts.append(TextPart(text=text))
                    yield TextDelta(text=text)
            yield event


def provider(model, programs):
    async def build(context):
        texts = [m.content for m in context.interaction.messages if m.source.value == "user"]
        return RetailGenerator(programs, requested(texts), model=model, logger=context.logger)
    return build
