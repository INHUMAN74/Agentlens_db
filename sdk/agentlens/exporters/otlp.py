"""OTLP gRPC/HTTP exporter wrapper for OpenTelemetry Collector integration."""

from opentelemetry.sdk.trace.export import SpanExporter


def create_otlp_exporter(endpoint: str = "http://localhost:4317") -> SpanExporter:
    """Create an OTLP SpanExporter if opentelemetry-exporter-otlp is installed."""
    try:
        if endpoint.startswith("http://") or endpoint.startswith("https://"):
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter as HttpOTLPSpanExporter,
            )

            return HttpOTLPSpanExporter(endpoint=endpoint)
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter as GrpcOTLPSpanExporter,
        )

        return GrpcOTLPSpanExporter(endpoint=endpoint)
    except ImportError as exc:
        raise ImportError(
            "OTLP export requires 'opentelemetry-exporter-otlp'. "
            "Install it or use exporter='sqlite:///agentlens.db' or exporter='console'."
        ) from exc
