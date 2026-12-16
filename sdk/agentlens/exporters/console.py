"""Human-readable console OpenTelemetry SpanExporter for local debugging."""

import json
import sys
from typing import Sequence, TextIO

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from agentlens.schema import Attrs


class AgentLensConsoleExporter(SpanExporter):
    """Prints concise structured span summaries to stdout/stream."""

    def __init__(self, stream: TextIO = sys.stdout) -> None:
        self._stream = stream

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        for span in spans:
            ctx = span.get_span_context()
            attrs = dict(span.attributes) if span.attributes else {}
            kind = attrs.get(Attrs.SPAN_KIND, "unknown")
            latency = attrs.get(Attrs.LATENCY_MS, 0.0)
            run_id = attrs.get(Attrs.RUN_ID, "-")
            payload = {
                "trace_id": format(ctx.trace_id, "032x"),
                "span_id": format(ctx.span_id, "016x"),
                "parent_span_id": format(span.parent.span_id, "016x") if span.parent else None,
                "name": span.name,
                "kind": kind,
                "run_id": run_id,
                "latency_ms": latency,
                "status": span.status.status_code.name,
            }
            self._stream.write(f"[AgentLens Span] {json.dumps(payload)}\n")
        self._stream.flush()
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
