"""AgentLens SDK: OpenTelemetry-compatible observability for multimodal agentic pipelines."""

from typing import Optional

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter

from agentlens.context import (
    get_run_id,
    get_session_id,
    run_context,
    session_context,
    set_run_id,
    set_session_id,
)
from agentlens.decorators import (
    set_active_tracer_provider,
    trace_agent_step,
    trace_asr,
    trace_llm,
    trace_retrieval,
    trace_tool,
    trace_tts,
)
from agentlens.exporters import AgentLensConsoleExporter, SQLiteSpanExporter, create_otlp_exporter
from agentlens.schema import Attrs, SpanKind


def _resolve_exporter(exporter: str | SpanExporter) -> SpanExporter:
    if isinstance(exporter, SpanExporter):
        return exporter
    if exporter == "console":
        return AgentLensConsoleExporter()
    if exporter.startswith("sqlite:///"):
        return SQLiteSpanExporter(db_path=exporter.removeprefix("sqlite:///"))
    if exporter.startswith("sqlite://"):
        return SQLiteSpanExporter(db_path=exporter.removeprefix("sqlite://"))
    if exporter.endswith(".db") or exporter.endswith(".sqlite"):
        return SQLiteSpanExporter(db_path=exporter)
    if exporter.startswith("otlp://") or exporter.startswith("http://") or exporter.startswith("https://"):
        endpoint = exporter.replace("otlp://", "http://", 1) if exporter.startswith("otlp://") else exporter
        return create_otlp_exporter(endpoint=endpoint)
    raise ValueError(f"Unsupported AgentLens exporter specification: {exporter!r}")


class AgentLens:
    """Configures OpenTelemetry tracing and span export for an agent application."""

    def __init__(
        self,
        service_name: str = "agentlens-app",
        exporter: str | SpanExporter = "sqlite:///agentlens_traces.db",
    ) -> None:
        self.service_name = service_name
        self.exporter = _resolve_exporter(exporter)
        resource = Resource.create({"service.name": service_name})
        self.provider = TracerProvider(resource=resource)
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        set_active_tracer_provider(self.provider)
        if not isinstance(trace.get_tracer_provider(), TracerProvider):
            trace.set_tracer_provider(self.provider)

    def flush(self) -> None:
        """Force-flush buffered spans to the configured exporter."""
        self.provider.force_flush()

    def shutdown(self) -> None:
        """Flush and shut down the underlying OpenTelemetry TracerProvider."""
        self.provider.shutdown()


__all__ = [
    "AgentLens",
    "Attrs",
    "SpanKind",
    "AgentLensConsoleExporter",
    "SQLiteSpanExporter",
    "get_run_id",
    "get_session_id",
    "run_context",
    "session_context",
    "set_run_id",
    "set_session_id",
    "trace_agent_step",
    "trace_asr",
    "trace_llm",
    "trace_retrieval",
    "trace_tool",
    "trace_tts",
]
