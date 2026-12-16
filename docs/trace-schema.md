# AgentLens Trace Schema Specification

AgentLens extends the standard OpenTelemetry span model rather than replacing it, ensuring traces remain interoperable with Jaeger, Grafana Tempo, and other OTel-native backends.

## 1. Span Kinds (`agentlens.span.kind`)

| Value | Description |
| :--- | :--- |
| `llm` | A call to a language model (chat / completion) |
| `tool` | A function / tool invocation triggered by the agent |
| `asr` | Speech-to-text call |
| `tts` | Text-to-speech call |
| `retrieval` | Vector / keyword search against a knowledge base |
| `agent_step` | A logical reasoning / planning step wrapping child spans |

## 2. Common Span Attributes

Every AgentLens span carries these attributes in addition to standard OTel fields (`trace_id`, `span_id`, `parent_span_id`, `start_time`, `end_time`, `status`):

- `agentlens.span.kind` (`string`): One of the span kinds above.
- `agentlens.run.id` (`string`): Groups spans into a benchmark or pipeline run.
- `agentlens.session.id` (`string`): Groups spans into a conversation/session.
- `agentlens.latency_ms` (`float`): Span execution duration in milliseconds.
- `agentlens.error.type` (`string | null`): Exception class name on failure.
- `agentlens.error.message` (`string | null`): Exception message on failure.
- `agentlens.io.input` (`string`): Input payload (truncated to N chars, redactable).
- `agentlens.io.output` (`string`): Output payload (truncated to N chars, redactable).
- `agentlens.io.input_hash` (`string`): SHA-256 hex digest of raw input (always present even if redacted).
- `agentlens.io.output_hash` (`string`): SHA-256 hex digest of raw output (always present even if redacted).

## 3. Kind-Specific Attributes

### `llm`
- `agentlens.model.name` (`string`): e.g. `"gpt-4o"`, `"claude-sonnet-4-6"`
- `agentlens.model.provider` (`string`): e.g. `"openai"`, `"anthropic"`
- `agentlens.tokens.input` (`int`)
- `agentlens.tokens.output` (`int`)
- `agentlens.cost.usd` (`float`): Computed via pricing table.
- `agentlens.llm.temperature` (`float | null`)
- `agentlens.llm.finish_reason` (`string | null`)

### `tool`
- `agentlens.tool.name` (`string`)
- `agentlens.tool.args` (`string` / JSON, redactable)
- `agentlens.tool.success` (`bool`)
- `agentlens.tool.retry_count` (`int`)

### `retrieval`
- `agentlens.retrieval.index` (`string`)
- `agentlens.retrieval.query` (`string`)
- `agentlens.retrieval.top_k` (`int`)
- `agentlens.retrieval.num_returned` (`int`)
- `agentlens.retrieval.relevance` (`float | null`, 0–1 if scorer available)

### `asr` / `tts`
- `agentlens.audio.duration_s` (`float`)
- `agentlens.audio.sample_rate` (`int`)
- `agentlens.audio.model` (`string`)
- `agentlens.audio.wer` (`float | null`, word error rate if ground truth known)
