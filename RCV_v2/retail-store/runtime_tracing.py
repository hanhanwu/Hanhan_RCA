"""Opt-in console tracing for the local retail agent."""

import asyncio
import json
import os
from contextlib import contextmanager
from functools import wraps

import litellm
import parlant.sdk as p
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from parlant.adapters.tracing.opentelemetry import OpenTelemetryTracer
from parlant.core.tracer import CompositeTracer, Tracer

TRACE_SCOPE = "retail-store"


def _json(value):
    return json.dumps(value, default=str, ensure_ascii=False)


class RuntimeTracing(OpenTelemetryTracer):
    """Use Parlant's span context with a local provider and console exporter."""

    @contextmanager
    def recording(self):
        secrets = sorted(
            {
                value
                for key in (
                    "DEEPINFRA_API_KEY",
                    "deepinfra_api_key",
                    "PARLANT_ADMIN_API_KEY",
                    "PARLANT_CUSTOMER_JWT_SECRET",
                    "PARLANT_GUEST_TOKEN_SECRET",
                    "PARLANT_DASHBOARD_PROJECT_TOKEN",
                )
                if (value := os.environ.get(key))
            },
            key=len,
            reverse=True,
        )

        def format_span(span):
            output = span.to_json()
            for secret in secrets:
                escaped = json.dumps(secret)[1:-1]
                for _ in range(3):
                    output = output.replace(escaped, "[REDACTED]")
                    escaped = json.dumps(escaped)[1:-1]
            return output + "\n"

        provider = TracerProvider(resource=Resource.create({
            "service.name": TRACE_SCOPE,
            "retail.capture.sources": ["retail.llm.completion"],
        }))
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter(formatter=format_span)))
        self._tracer_provider = provider
        self._tracer = provider.get_tracer(TRACE_SCOPE)
        completion = litellm.acompletion
        litellm.acompletion = _trace_completions(completion, self._tracer)
        try:
            yield self
        finally:
            litellm.acompletion = completion
            provider.shutdown()

    async def configure(self, container: p.Container) -> p.Container:
        container[Tracer] = CompositeTracer([container[Tracer], self])
        return container


def record_data_event(name, **attributes):
    span = trace.get_current_span()
    if _is_retail_span(span):
        span.add_event(name, {key: _json(value) for key, value in attributes.items()})


def _is_retail_span(span):
    scope = getattr(span, "instrumentation_scope", None)
    return span.is_recording() and scope is not None and scope.name == TRACE_SCOPE


async def _on_preparing(context, payload, error):
    if message := context.interaction.last_customer_message:
        record_data_event("retail.customer_message", content=message.content)
    return p.CompassHookResult.CALL_NEXT


async def _on_messages_emitted(context, messages, error):
    record_data_event("retail.messages_emitted", messages=messages)
    return p.CompassHookResult.CALL_NEXT


async def _on_generating_messages(context, payload, error):
    for variable, value in context.state.context_variables:
        if variable.name == "open_orders":
            record_data_event("retail.open_orders_loaded", value=value.data)
    return p.CompassHookResult.CALL_NEXT


async def _on_message_reviewed(context, review, error):
    record_data_event(
        "retail.message_reviewed",
        draft=review.message,
        passed=review.passed,
        feedback=review.adjusted_reasoning,
    )
    return p.CompassHookResult.CALL_NEXT


async def install_hooks(container: p.Container) -> None:
    hooks = container[p.CompassHooks]
    hooks.on_preparing.append(_on_preparing)
    hooks.on_generating_messages.append(_on_generating_messages)
    hooks.on_messages_emitted.append(_on_messages_emitted)
    hooks.on_message_reviewed.append(_on_message_reviewed)


def _record_usage(span, usage):
    for attribute, field in (
        ("gen_ai.usage.input_tokens", "prompt_tokens"),
        ("gen_ai.usage.output_tokens", "completion_tokens"),
    ):
        value = getattr(usage, field, None)
        if isinstance(value, int):
            span.set_attribute(attribute, value)


def _record_failure(span, error):
    span.set_attribute("error.type", type(error).__name__)
    if isinstance(error, asyncio.CancelledError):
        span.set_attribute("retail.cancelled", True)
    else:
        span.set_status(trace.StatusCode.ERROR)


def _trace_completions(completion, tracer):
    @wraps(completion)
    async def traced(*args, **kwargs):
        if not _is_retail_span(trace.get_current_span()):
            return await completion(*args, **kwargs)

        streaming = kwargs.get("stream", False)
        span = tracer.start_span(
            "retail.llm.completion",
            attributes={
                "gen_ai.operation.name": "chat",
                "gen_ai.request.model": kwargs.get("model", ""),
                "retail.llm.streaming": streaming,
                **({"retail.llm.input": _json(kwargs["messages"])} if "messages" in kwargs
                   else {"retail.capture.retail.llm.input": "unavailable"}),
                "retail.llm.tools": _json(kwargs.get("tools", [])),
                "retail.llm.tool_choice": _json(kwargs.get("tool_choice")),
            },
        )
        try:
            with trace.use_span(
                span, record_exception=False, set_status_on_exception=False
            ):
                response = await completion(*args, **kwargs)
            if streaming:
                return _trace_stream(response, span)
            span.set_attribute("retail.llm.output", _json(response.model_dump().get("choices", [])))
            _record_usage(span, getattr(response, "usage", None))
        except (Exception, asyncio.CancelledError) as error:
            _record_failure(span, error)
            span.end()
            raise
        span.end()
        return response

    return traced


async def _trace_stream(response, span):
    output = []
    complete = False
    try:
        async for chunk in response:
            choices = chunk.model_dump().get("choices")
            if choices:
                output.extend(choices)
            _record_usage(span, getattr(chunk, "usage", None))
            yield chunk
        complete = True
    except (Exception, asyncio.CancelledError) as error:
        _record_failure(span, error)
        raise
    finally:
        if not complete:
            span.set_attribute("retail.capture.retail.llm.output", "truncated")
        span.set_attribute("retail.llm.output", _json(output))
        span.end()
