"""End-to-end tests for AgentLens decorators, parent-child spans, and SQLite exporter."""

import json
from pathlib import Path
import sqlite3

from agentlens import (
    AgentLens,
    Attrs,
    SpanKind,
    run_context,
    trace_agent_step,
    trace_asr,
    trace_llm,
    trace_retrieval,
    trace_tool,
    trace_tts,
)


def test_nested_spans_and_sqlite_export(tmp_path: Path) -> None:
    db_file = tmp_path / "test_traces.db"
    lens = AgentLens(service_name="test-agent", exporter=f"sqlite:///{db_file}")

    @trace_asr(model="whisper-large-v3")
    def asr_step(clip: str) -> dict:
        return {"transcript": "hello", "duration_s": 1.5, "wer": 0.02}

    @trace_retrieval(index="kb", top_k=2)
    def rag_step(query: str) -> list:
        return [{"id": "1", "score": 0.9}, {"id": "2", "score": 0.8}]

    @trace_llm(model="gpt-4o", provider="openai", temperature=0.1)
    def llm_step(prompt: str) -> dict:
        return {"content": "use tool", "input_tokens": 100, "output_tokens": 20}

    @trace_tool(name="calc")
    def tool_step(x: int) -> dict:
        return {"success": True, "value": x * 2}

    @trace_tts(model="eleven-turbo-v2")
    def tts_step(text: str) -> dict:
        return {"duration_s": 2.1}

    @trace_agent_step(name="root_pipeline")
    def pipeline() -> None:
        asr_step("audio.wav")
        rag_step("query")
        llm_step("prompt")
        tool_step(21)
        tts_step("done")

    with run_context("run-test-1", session_id="sess-test-1"):
        pipeline()

    lens.flush()

    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM spans ORDER BY start_time_ns ASC").fetchall()
    conn.close()

    assert len(rows) == 6
    kinds = {r["span_kind"] for r in rows}
    assert kinds == {
        SpanKind.AGENT_STEP.value,
        SpanKind.ASR.value,
        SpanKind.RETRIEVAL.value,
        SpanKind.LLM.value,
        SpanKind.TOOL.value,
        SpanKind.TTS.value,
    }

    trace_ids = {r["trace_id"] for r in rows}
    assert len(trace_ids) == 1

    root = next(r for r in rows if r["span_kind"] == SpanKind.AGENT_STEP.value)
    assert root["parent_span_id"] is None
    for child in rows:
        if child["span_id"] != root["span_id"]:
            assert child["parent_span_id"] == root["span_id"]
            assert child["run_id"] == "run-test-1"
            assert child["session_id"] == "sess-test-1"

    llm_row = next(r for r in rows if r["span_kind"] == SpanKind.LLM.value)
    llm_attrs = json.loads(llm_row["attributes_json"])
    assert llm_attrs[Attrs.MODEL_NAME] == "gpt-4o"
    assert llm_attrs[Attrs.TOKENS_INPUT] == 100
    assert llm_attrs[Attrs.TOKENS_OUTPUT] == 20
    assert llm_attrs[Attrs.COST_USD] > 0


def test_error_span_captures_exception(tmp_path: Path) -> None:
    db_file = tmp_path / "err_traces.db"
    lens = AgentLens(service_name="test-err", exporter=f"sqlite:///{db_file}")

    @trace_tool(name="broken_tool")
    def broken() -> None:
        raise RuntimeError("boom")

    with run_context("run-err"):
        try:
            broken()
        except RuntimeError:
            pass

    lens.flush()

    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM spans").fetchone()
    conn.close()

    assert row["status_code"] == "ERROR"
    attrs = json.loads(row["attributes_json"])
    assert attrs[Attrs.ERROR_TYPE] == "RuntimeError"
    assert attrs[Attrs.ERROR_MESSAGE] == "boom"
    assert attrs[Attrs.TOOL_SUCCESS] is False
