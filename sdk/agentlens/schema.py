"""AgentLens OpenTelemetry span schema definitions and attribute keys."""

from enum import Enum


class SpanKind(str, Enum):
    """Supported AgentLens span kinds (`agentlens.span.kind`)."""

    LLM = "llm"
    TOOL = "tool"
    ASR = "asr"
    TTS = "tts"
    RETRIEVAL = "retrieval"
    AGENT_STEP = "agent_step"


class Attrs:
    """Standardized `agentlens.*` OpenTelemetry span attribute keys."""

    # Common attributes
    SPAN_KIND = "agentlens.span.kind"
    RUN_ID = "agentlens.run.id"
    SESSION_ID = "agentlens.session.id"
    LATENCY_MS = "agentlens.latency_ms"
    ERROR_TYPE = "agentlens.error.type"
    ERROR_MESSAGE = "agentlens.error.message"
    IO_INPUT = "agentlens.io.input"
    IO_OUTPUT = "agentlens.io.output"
    IO_INPUT_HASH = "agentlens.io.input_hash"
    IO_OUTPUT_HASH = "agentlens.io.output_hash"

    # LLM attributes
    MODEL_NAME = "agentlens.model.name"
    MODEL_PROVIDER = "agentlens.model.provider"
    TOKENS_INPUT = "agentlens.tokens.input"
    TOKENS_OUTPUT = "agentlens.tokens.output"
    COST_USD = "agentlens.cost.usd"
    LLM_TEMPERATURE = "agentlens.llm.temperature"
    LLM_FINISH_REASON = "agentlens.llm.finish_reason"

    # Tool attributes
    TOOL_NAME = "agentlens.tool.name"
    TOOL_ARGS = "agentlens.tool.args"
    TOOL_SUCCESS = "agentlens.tool.success"
    TOOL_RETRY_COUNT = "agentlens.tool.retry_count"

    # Retrieval attributes
    RETRIEVAL_INDEX = "agentlens.retrieval.index"
    RETRIEVAL_QUERY = "agentlens.retrieval.query"
    RETRIEVAL_TOP_K = "agentlens.retrieval.top_k"
    RETRIEVAL_NUM_RETURNED = "agentlens.retrieval.num_returned"
    RETRIEVAL_RELEVANCE = "agentlens.retrieval.relevance"

    # ASR / TTS audio attributes
    AUDIO_DURATION_S = "agentlens.audio.duration_s"
    AUDIO_SAMPLE_RATE = "agentlens.audio.sample_rate"
    AUDIO_MODEL = "agentlens.audio.model"
    AUDIO_WER = "agentlens.audio.wer"
