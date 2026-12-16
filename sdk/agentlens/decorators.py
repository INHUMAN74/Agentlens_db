"""AgentLens instrumentation decorators backed by OpenTelemetry."""

from functools import wraps
import inspect
import json
import time
from typing import Any, Callable, Dict, Optional, TypeVar

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

from agentlens.context import get_run_id, get_session_id
from agentlens.pricing import compute_llm_cost_usd
from agentlens.redact import prepare_io, redact_text
from agentlens.schema import Attrs, SpanKind

F = TypeVar("F", bound=Callable[..., Any])

_TRACER_NAME = "agentlens.sdk"
_ACTIVE_PROVIDER: Optional[trace.TracerProvider] = None


def set_active_tracer_provider(provider: trace.TracerProvider) -> None:
    """Bind the TracerProvider used by AgentLens decorators."""
    global _ACTIVE_PROVIDER
    _ACTIVE_PROVIDER = provider


def _get_tracer() -> trace.Tracer:
    if _ACTIVE_PROVIDER is not None:
        return _ACTIVE_PROVIDER.get_tracer(_TRACER_NAME)
    return trace.get_tracer(_TRACER_NAME)


def _bind_arguments(func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> Dict[str, Any]:
    try:
        sig = inspect.signature(func)
        bound = sig.bind_partial(*args, **kwargs)
        bound.apply_defaults()
        return dict(bound.arguments)
    except Exception:
        return {"args": args, "kwargs": kwargs}


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def _set_common_start(span: Span, kind: SpanKind, raw_input: Any, redact: bool, max_chars: int) -> None:
    io_in, io_in_hash = prepare_io(raw_input, redact=redact, max_chars=max_chars)
    span.set_attribute(Attrs.SPAN_KIND, kind.value)
    span.set_attribute(Attrs.RUN_ID, get_run_id())
    span.set_attribute(Attrs.SESSION_ID, get_session_id())
    span.set_attribute(Attrs.IO_INPUT, io_in)
    span.set_attribute(Attrs.IO_INPUT_HASH, io_in_hash)


def _set_common_end(
    span: Span,
    start_perf: float,
    raw_output: Any,
    redact: bool,
    max_chars: int,
) -> float:
    latency_ms = round((time.perf_counter() - start_perf) * 1000.0, 3)
    io_out, io_out_hash = prepare_io(raw_output, redact=redact, max_chars=max_chars)
    span.set_attribute(Attrs.LATENCY_MS, latency_ms)
    span.set_attribute(Attrs.IO_OUTPUT, io_out)
    span.set_attribute(Attrs.IO_OUTPUT_HASH, io_out_hash)
    span.set_status(Status(StatusCode.OK))
    return latency_ms


def _record_error(span: Span, start_perf: float, exc: BaseException) -> None:
    latency_ms = round((time.perf_counter() - start_perf) * 1000.0, 3)
    span.set_attribute(Attrs.LATENCY_MS, latency_ms)
    span.set_attribute(Attrs.ERROR_TYPE, type(exc).__name__)
    span.set_attribute(Attrs.ERROR_MESSAGE, str(exc))
    span.record_exception(exc)
    span.set_status(Status(StatusCode.ERROR, str(exc)))


def _make_decorator(
    span_kind: SpanKind,
    span_name: Optional[str],
    on_start: Callable[[Span, Dict[str, Any]], None],
    on_success: Callable[[Span, Dict[str, Any], Any], None],
    on_error: Optional[Callable[[Span, BaseException], None]] = None,
    redact: bool = True,
    max_chars: int = 1000,
) -> Callable[[F], F]:
    """Shared decorator factory for sync and async AgentLens span decorators."""

    def decorator(func: F) -> F:
        resolved_name = span_name or f"{span_kind.value}.{func.__name__}"

        if inspect.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                bound_args = _bind_arguments(func, args, kwargs)
                tracer = _get_tracer()
                with tracer.start_as_current_span(resolved_name) as span:
                    start_perf = time.perf_counter()
                    _set_common_start(span, span_kind, bound_args, redact, max_chars)
                    on_start(span, bound_args)
                    try:
                        result = await func(*args, **kwargs)
                    except BaseException as exc:
                        if on_error:
                            on_error(span, exc)
                        _record_error(span, start_perf, exc)
                        raise
                    on_success(span, bound_args, result)
                    _set_common_end(span, start_perf, result, redact, max_chars)
                    return result

            return async_wrapper  # type: ignore[return-value]

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            bound_args = _bind_arguments(func, args, kwargs)
            tracer = _get_tracer()
            with tracer.start_as_current_span(resolved_name) as span:
                start_perf = time.perf_counter()
                _set_common_start(span, span_kind, bound_args, redact, max_chars)
                on_start(span, bound_args)
                try:
                    result = func(*args, **kwargs)
                except BaseException as exc:
                    if on_error:
                        on_error(span, exc)
                    _record_error(span, start_perf, exc)
                    raise
                on_success(span, bound_args, result)
                _set_common_end(span, start_perf, result, redact, max_chars)
                return result

        return sync_wrapper  # type: ignore[return-value]

    return decorator


def trace_llm(
    model: str = "gpt-4o",
    provider: str = "openai",
    temperature: Optional[float] = None,
    name: Optional[str] = None,
    redact: bool = True,
    max_chars: int = 1000,
) -> Callable[[F], F]:
    """Instrument an LLM call with `agentlens.span.kind = 'llm'`."""

    def on_start(span: Span, bound_args: Dict[str, Any]) -> None:
        span.set_attribute(Attrs.MODEL_NAME, model)
        span.set_attribute(Attrs.MODEL_PROVIDER, provider)
        if temperature is not None:
            span.set_attribute(Attrs.LLM_TEMPERATURE, float(temperature))

    def on_success(span: Span, bound_args: Dict[str, Any], result: Any) -> None:
        resolved_model = model
        in_tokens: Optional[int] = None
        out_tokens: Optional[int] = None
        finish_reason: Optional[str] = "stop"

        if isinstance(result, dict):
            resolved_model = str(result.get("model", model))
            in_tokens = result.get("input_tokens")
            out_tokens = result.get("output_tokens")
            finish_reason = result.get("finish_reason", "stop")
            text_out = str(result.get("content") or result.get("text") or result.get("output") or result)
        else:
            text_out = str(result or "")

        if in_tokens is None:
            in_tokens = _estimate_tokens(json.dumps(bound_args, default=str))
        if out_tokens is None:
            out_tokens = _estimate_tokens(text_out)

        cost_usd = compute_llm_cost_usd(resolved_model, int(in_tokens), int(out_tokens))
        span.set_attribute(Attrs.MODEL_NAME, resolved_model)
        span.set_attribute(Attrs.TOKENS_INPUT, int(in_tokens))
        span.set_attribute(Attrs.TOKENS_OUTPUT, int(out_tokens))
        span.set_attribute(Attrs.COST_USD, cost_usd)
        if finish_reason is not None:
            span.set_attribute(Attrs.LLM_FINISH_REASON, str(finish_reason))

    return _make_decorator(
        SpanKind.LLM,
        name,
        on_start,
        on_success,
        redact=redact,
        max_chars=max_chars,
    )


def trace_tool(
    name: Optional[str] = None,
    retry_count: int = 0,
    redact: bool = True,
    max_chars: int = 1000,
) -> Callable[[F], F]:
    """Instrument a tool/function invocation with `agentlens.span.kind = 'tool'`."""

    def on_start(span: Span, bound_args: Dict[str, Any]) -> None:
        span.set_attribute(Attrs.TOOL_NAME, name or span.name)
        args_json = redact_text(json.dumps(bound_args, default=str), enabled=redact)
        span.set_attribute(Attrs.TOOL_ARGS, args_json)
        span.set_attribute(Attrs.TOOL_RETRY_COUNT, int(retry_count))

    def on_success(span: Span, bound_args: Dict[str, Any], result: Any) -> None:
        success = True
        if isinstance(result, dict) and "success" in result:
            success = bool(result["success"])
        span.set_attribute(Attrs.TOOL_SUCCESS, success)

    def on_error(span: Span, exc: BaseException) -> None:
        span.set_attribute(Attrs.TOOL_SUCCESS, False)

    return _make_decorator(
        SpanKind.TOOL,
        name,
        on_start,
        on_success,
        on_error=on_error,
        redact=redact,
        max_chars=max_chars,
    )


def trace_retrieval(
    index: str = "default",
    top_k: int = 5,
    name: Optional[str] = None,
    redact: bool = True,
    max_chars: int = 1000,
) -> Callable[[F], F]:
    """Instrument a vector/keyword retrieval call with `agentlens.span.kind = 'retrieval'`."""

    def on_start(span: Span, bound_args: Dict[str, Any]) -> None:
        span.set_attribute(Attrs.RETRIEVAL_INDEX, index)
        query_val = bound_args.get("query") or bound_args.get("q") or next(iter(bound_args.values()), "")
        span.set_attribute(Attrs.RETRIEVAL_QUERY, redact_text(str(query_val), enabled=redact))
        span.set_attribute(Attrs.RETRIEVAL_TOP_K, int(bound_args.get("top_k", top_k)))

    def on_success(span: Span, bound_args: Dict[str, Any], result: Any) -> None:
        num_returned = 0
        relevance: Optional[float] = None
        if isinstance(result, list):
            num_returned = len(result)
            scores = [float(item["score"]) for item in result if isinstance(item, dict) and "score" in item]
            if scores:
                relevance = round(sum(scores) / len(scores), 4)
        elif isinstance(result, dict):
            docs = result.get("documents") or result.get("results") or []
            num_returned = int(result.get("num_returned", len(docs) if isinstance(docs, list) else 1))
            if "relevance" in result and result["relevance"] is not None:
                relevance = float(result["relevance"])
        span.set_attribute(Attrs.RETRIEVAL_NUM_RETURNED, num_returned)
        if relevance is not None:
            span.set_attribute(Attrs.RETRIEVAL_RELEVANCE, relevance)

    return _make_decorator(
        SpanKind.RETRIEVAL,
        name,
        on_start,
        on_success,
        redact=redact,
        max_chars=max_chars,
    )


def trace_asr(
    model: str = "whisper-large-v3",
    sample_rate: int = 16000,
    name: Optional[str] = None,
    redact: bool = True,
    max_chars: int = 1000,
) -> Callable[[F], F]:
    """Instrument a speech-to-text call with `agentlens.span.kind = 'asr'`."""

    def on_start(span: Span, bound_args: Dict[str, Any]) -> None:
        span.set_attribute(Attrs.AUDIO_MODEL, model)
        span.set_attribute(Attrs.AUDIO_SAMPLE_RATE, int(bound_args.get("sample_rate", sample_rate)))

    def on_success(span: Span, bound_args: Dict[str, Any], result: Any) -> None:
        duration = float(bound_args.get("duration_s", 0.0))
        wer: Optional[float] = None
        if isinstance(result, dict):
            duration = float(result.get("duration_s", duration))
            if result.get("wer") is not None:
                wer = float(result["wer"])
        span.set_attribute(Attrs.AUDIO_DURATION_S, duration)
        if wer is not None:
            span.set_attribute(Attrs.AUDIO_WER, wer)

    return _make_decorator(
        SpanKind.ASR,
        name,
        on_start,
        on_success,
        redact=redact,
        max_chars=max_chars,
    )


def trace_tts(
    model: str = "eleven-turbo-v2",
    sample_rate: int = 24000,
    name: Optional[str] = None,
    redact: bool = True,
    max_chars: int = 1000,
) -> Callable[[F], F]:
    """Instrument a text-to-speech call with `agentlens.span.kind = 'tts'`."""

    def on_start(span: Span, bound_args: Dict[str, Any]) -> None:
        span.set_attribute(Attrs.AUDIO_MODEL, model)
        span.set_attribute(Attrs.AUDIO_SAMPLE_RATE, int(bound_args.get("sample_rate", sample_rate)))

    def on_success(span: Span, bound_args: Dict[str, Any], result: Any) -> None:
        duration = float(bound_args.get("duration_s", 0.0))
        if isinstance(result, dict):
            duration = float(result.get("duration_s", duration))
        span.set_attribute(Attrs.AUDIO_DURATION_S, duration)

    return _make_decorator(
        SpanKind.TTS,
        name,
        on_start,
        on_success,
        redact=redact,
        max_chars=max_chars,
    )


def trace_agent_step(
    name: Optional[str] = None,
    redact: bool = True,
    max_chars: int = 1000,
) -> Callable[[F], F]:
    """Instrument a logical agent reasoning/planning step wrapping child spans."""

    return _make_decorator(
        SpanKind.AGENT_STEP,
        name,
        lambda span, args: None,
        lambda span, args, res: None,
        redact=redact,
        max_chars=max_chars,
    )
