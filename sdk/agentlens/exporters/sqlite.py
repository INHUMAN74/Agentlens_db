"""SQLite OpenTelemetry SpanExporter for local MVP trace storage."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, Sequence

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from agentlens.schema import Attrs


def _format_trace_id(trace_id: int) -> str:
    return format(trace_id, "032x")


def _format_span_id(span_id: int) -> str:
    return format(span_id, "016x")


class SQLiteSpanExporter(SpanExporter):
    """Persists OpenTelemetry spans and agentlens.* attributes into SQLite."""

    def __init__(self, db_path: str = "agentlens_traces.db") -> None:
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS spans (
                    span_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    parent_span_id TEXT,
                    name TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    span_kind TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    start_time_ns INTEGER NOT NULL,
                    end_time_ns INTEGER NOT NULL,
                    latency_ms REAL NOT NULL,
                    status_code TEXT NOT NULL,
                    status_message TEXT,
                    attributes_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_spans_run_id ON spans(run_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_spans_trace_id ON spans(trace_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_spans_kind ON spans(span_kind)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_spans_session ON spans(session_id)")
            conn.commit()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        if not spans:
            return SpanExportResult.SUCCESS

        rows = []
        now_iso = datetime.now(timezone.utc).isoformat()
        for span in spans:
            ctx = span.get_span_context()
            trace_id = _format_trace_id(ctx.trace_id)
            span_id = _format_span_id(ctx.span_id)
            parent_span_id = (
                _format_span_id(span.parent.span_id) if span.parent is not None else None
            )

            attrs: Dict[str, Any] = dict(span.attributes) if span.attributes else {}
            start_ns = span.start_time or 0
            end_ns = span.end_time or start_ns
            latency_ms = float(attrs.get(Attrs.LATENCY_MS, (end_ns - start_ns) / 1_000_000.0))

            service_name = "unknown-service"
            if span.resource and span.resource.attributes:
                service_name = str(span.resource.attributes.get("service.name", service_name))

            rows.append(
                (
                    span_id,
                    trace_id,
                    parent_span_id,
                    span.name,
                    service_name,
                    str(attrs.get(Attrs.SPAN_KIND, "unknown")),
                    str(attrs.get(Attrs.RUN_ID, "default-run")),
                    str(attrs.get(Attrs.SESSION_ID, "default-session")),
                    start_ns,
                    end_ns,
                    round(latency_ms, 3),
                    span.status.status_code.name,
                    span.status.description,
                    json.dumps(attrs, default=str),
                    now_iso,
                )
            )

        with self._lock, self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO spans (
                    span_id, trace_id, parent_span_id, name, service_name,
                    span_kind, run_id, session_id, start_time_ns, end_time_ns,
                    latency_ms, status_code, status_message, attributes_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
