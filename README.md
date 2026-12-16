# AgentLens — SDK & Span Explorer (Prototype)

OpenTelemetry-compatible observability SDK and trace dashboard for multimodal agentic pipelines (`llm`, `tool`, `retrieval`, `asr`, `tts`, `agent_step`).

## Quick Start

1. **Run unit tests**
   ```bash
   python -m pytest -v
   ```

2. **Start the Dashboard**
   ```bash
   python -m dashboard.backend.app
   ```
   Then open **http://127.0.0.1:5050** in your browser.

## Implemented Scope
- **Trace Schema (`sdk/agentlens/schema.py`, `docs/trace-schema.md`)**: `agentlens.span.kind` (`llm`, `tool`, `retrieval`, `asr`, `tts`, `agent_step`), common attributes, kind-specific attributes, PII redaction, and SHA-256 input/output hashing.
- **Python SDK (`sdk/agentlens/`)**: `AgentLens` client, `@trace_llm`, `@trace_tool`, `@trace_retrieval`, `@trace_asr`, `@trace_tts`, `@trace_agent_step` decorators, `contextvars` propagation (`run_context`, `session_context`), model pricing table, and OpenTelemetry exporters (`SQLiteSpanExporter`, `AgentLensConsoleExporter`, `create_otlp_exporter`).
- **Dashboard (`dashboard/`)**: Flask REST API + interactive Trace Waterfall Timeline, Span Attribute Inspector, and Live Demo Pipeline Runner.
