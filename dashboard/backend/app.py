"""Flask REST API and static frontend server for the AgentLens SDK prototype."""

import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

ROOT_DIR = Path(__file__).resolve().parents[2]
SDK_DIR = ROOT_DIR / "sdk"
FRONTEND_DIR = ROOT_DIR / "dashboard" / "frontend"

if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agentlens import AgentLens, Attrs  # noqa: E402
from examples.demo_pipelines import execute_named_pipeline  # noqa: E402

DB_PATH = Path(os.environ.get("AGENTLENS_DB_PATH", str(ROOT_DIR / "agentlens_traces.db")))

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
CORS(app)

_lens = AgentLens(service_name="agentlens-demo-agent", exporter=f"sqlite:///{DB_PATH}")


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _seed_if_empty() -> None:
    with _get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM spans").fetchone()[0]
    if count > 0:
        return

    execute_named_pipeline("react", run_id="run-baseline-v1", session_id="sess-demo-01")
    execute_named_pipeline("rag", run_id="run-baseline-v1", session_id="sess-demo-02")
    execute_named_pipeline("multimodal", run_id="run-multimodal-v2", session_id="sess-voice-01")
    execute_named_pipeline("failure", run_id="run-multimodal-v2", session_id="sess-voice-02")
    _lens.flush()


def _parse_attrs(raw: str) -> Dict[str, Any]:
    try:
        return json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}


@app.get("/")
def serve_index() -> Any:
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/api/health")
def health() -> Any:
    return jsonify({"status": "ok", "db_path": str(DB_PATH)})


@app.get("/api/runs")
def list_runs() -> Any:
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                run_id,
                COUNT(DISTINCT trace_id) AS trace_count,
                COUNT(*) AS span_count,
                SUM(CASE WHEN status_code = 'ERROR' THEN 1 ELSE 0 END) AS error_spans,
                MAX(created_at) AS latest_at,
                MIN(start_time_ns) AS first_start_ns,
                MAX(end_time_ns) AS last_end_ns
            FROM spans
            GROUP BY run_id
            ORDER BY latest_at DESC
            """
        ).fetchall()

        all_llm_rows = conn.execute(
            "SELECT run_id, attributes_json FROM spans WHERE span_kind = 'llm'"
        ).fetchall()

    cost_by_run: Dict[str, float] = {}
    for r in all_llm_rows:
        attrs = _parse_attrs(r["attributes_json"])
        cost_by_run[r["run_id"]] = cost_by_run.get(r["run_id"], 0.0) + float(
            attrs.get(Attrs.COST_USD, 0.0)
        )

    runs = [
        {
            "run_id": r["run_id"],
            "trace_count": r["trace_count"],
            "span_count": r["span_count"],
            "error_spans": r["error_spans"],
            "total_cost_usd": round(cost_by_run.get(r["run_id"], 0.0), 6),
            "latest_at": r["latest_at"],
        }
        for r in rows
    ]
    return jsonify({"runs": runs})


@app.get("/api/runs/<run_id>/traces")
def list_traces_for_run(run_id: str) -> Any:
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM spans
            WHERE run_id = ?
            ORDER BY start_time_ns ASC
            """,
            (run_id,),
        ).fetchall()

    traces_map: Dict[str, List[sqlite3.Row]] = {}
    for row in rows:
        traces_map.setdefault(row["trace_id"], []).append(row)

    traces: List[Dict[str, Any]] = []
    for trace_id, span_rows in traces_map.items():
        min_start = min(r["start_time_ns"] for r in span_rows)
        max_end = max(r["end_time_ns"] for r in span_rows)
        duration_ms = round((max_end - min_start) / 1_000_000.0, 3)

        root = next((r for r in span_rows if r["parent_span_id"] is None), span_rows[0])
        has_error = any(r["status_code"] == "ERROR" for r in span_rows)

        total_cost = 0.0
        total_tokens = 0
        kinds: Dict[str, int] = {}
        for r in span_rows:
            k = r["span_kind"]
            kinds[k] = kinds.get(k, 0) + 1
            attrs = _parse_attrs(r["attributes_json"])
            total_cost += float(attrs.get(Attrs.COST_USD, 0.0))
            total_tokens += int(attrs.get(Attrs.TOKENS_INPUT, 0)) + int(
                attrs.get(Attrs.TOKENS_OUTPUT, 0)
            )

        traces.append(
            {
                "trace_id": trace_id,
                "run_id": run_id,
                "session_id": root["session_id"],
                "root_name": root["name"],
                "service_name": root["service_name"],
                "span_count": len(span_rows),
                "duration_ms": duration_ms,
                "total_cost_usd": round(total_cost, 6),
                "total_tokens": total_tokens,
                "status": "ERROR" if has_error else "OK",
                "kinds": kinds,
                "created_at": root["created_at"],
            }
        )

    traces.sort(key=lambda t: t["created_at"], reverse=True)
    return jsonify({"run_id": run_id, "traces": traces})


@app.get("/api/traces/<trace_id>")
def get_trace_detail(trace_id: str) -> Any:
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM spans
            WHERE trace_id = ?
            ORDER BY start_time_ns ASC
            """,
            (trace_id,),
        ).fetchall()

    if not rows:
        return jsonify({"error": f"Trace {trace_id} not found"}), 404

    min_start = min(r["start_time_ns"] for r in rows)
    max_end = max(r["end_time_ns"] for r in rows)
    total_duration_ms = max(0.001, round((max_end - min_start) / 1_000_000.0, 3))

    by_id: Dict[str, Dict[str, Any]] = {}
    children_map: Dict[str | None, List[str]] = {}
    total_cost = 0.0
    total_tokens = 0

    for r in rows:
        attrs = _parse_attrs(r["attributes_json"])
        total_cost += float(attrs.get(Attrs.COST_USD, 0.0))
        total_tokens += int(attrs.get(Attrs.TOKENS_INPUT, 0)) + int(
            attrs.get(Attrs.TOKENS_OUTPUT, 0)
        )
        start_offset_ms = round((r["start_time_ns"] - min_start) / 1_000_000.0, 3)
        span_dur_ms = round((r["end_time_ns"] - r["start_time_ns"]) / 1_000_000.0, 3)

        item = {
            "span_id": r["span_id"],
            "trace_id": r["trace_id"],
            "parent_span_id": r["parent_span_id"],
            "name": r["name"],
            "service_name": r["service_name"],
            "span_kind": r["span_kind"],
            "run_id": r["run_id"],
            "session_id": r["session_id"],
            "start_offset_ms": start_offset_ms,
            "duration_ms": span_dur_ms,
            "latency_ms": r["latency_ms"],
            "status_code": r["status_code"],
            "status_message": r["status_message"],
            "attributes": attrs,
            "depth": 0,
        }
        by_id[r["span_id"]] = item
        children_map.setdefault(r["parent_span_id"], []).append(r["span_id"])

    # Compute tree-ordered list with depth for waterfall rendering
    ordered_spans: List[Dict[str, Any]] = []
    visited = set()

    def dfs(span_id: str, depth: int) -> None:
        if span_id in visited:
            return
        visited.add(span_id)
        node = by_id[span_id]
        node["depth"] = depth
        ordered_spans.append(node)
        for child_id in children_map.get(span_id, []):
            dfs(child_id, depth + 1)

    roots = [r["span_id"] for r in rows if r["parent_span_id"] not in by_id]
    for root_id in roots:
        dfs(root_id, 0)
    for r in rows:
        if r["span_id"] not in visited:
            dfs(r["span_id"], 0)

    return jsonify(
        {
            "trace_id": trace_id,
            "run_id": rows[0]["run_id"],
            "session_id": rows[0]["session_id"],
            "total_duration_ms": total_duration_ms,
            "total_cost_usd": round(total_cost, 6),
            "total_tokens": total_tokens,
            "span_count": len(ordered_spans),
            "spans": ordered_spans,
        }
    )


@app.post("/api/demo/run")
def run_demo_pipeline() -> Any:
    body = request.get_json(silent=True) or {}
    pipeline = str(body.get("pipeline", "multimodal"))
    run_id = body.get("run_id") or None
    session_id = body.get("session_id") or None
    try:
        result = execute_named_pipeline(pipeline, run_id=run_id, session_id=session_id)
        _lens.flush()
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


_seed_if_empty()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    app.run(host="127.0.0.1", port=port, debug=False)
