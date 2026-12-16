"""Demo multimodal agentic pipelines instrumented with the AgentLens SDK.

Implements the three canonical pipelines from the AgentLens Technical Design Document:
1. ReAct: LLM -> Tool -> LLM
2. RAG + Tool: Retrieval -> LLM -> Tool -> LLM
3. Multimodal: ASR -> LLM -> Retrieval/Tool -> LLM -> TTS
Plus a Failure Scenario to demonstrate error & exception span capture.
"""

import time
from typing import Any, Dict, List

from agentlens import (
    run_context,
    session_context,
    trace_agent_step,
    trace_asr,
    trace_llm,
    trace_retrieval,
    trace_tool,
    trace_tts,
)


@trace_asr(model="whisper-large-v3", sample_rate=16000)
def transcribe_audio(audio_clip: str, duration_s: float = 3.8) -> Dict[str, Any]:
    time.sleep(0.035)
    return {
        "transcript": "Check order #4821 status and email alice@example.com with the ETA.",
        "duration_s": duration_s,
        "wer": 0.04,
    }


@trace_retrieval(index="support-kb-v2", top_k=3)
def retrieve_knowledge(query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    time.sleep(0.025)
    return [
        {"doc_id": "kb-104", "title": "Order ETA Policy", "score": 0.94},
        {"doc_id": "kb-219", "title": "Shipping Carrier SLAs", "score": 0.87},
        {"doc_id": "kb-301", "title": "Customer Notification Rules", "score": 0.81},
    ]


@trace_llm(model="gpt-4o", provider="openai", temperature=0.2)
def plan_with_llm(prompt: str, context: str = "") -> Dict[str, Any]:
    time.sleep(0.055)
    return {
        "content": "Invoke lookup_order(order_id='4821') to fetch live shipment status.",
        "input_tokens": 185,
        "output_tokens": 34,
        "finish_reason": "tool_calls",
    }


@trace_tool(name="lookup_order", retry_count=0)
def lookup_order(order_id: str) -> Dict[str, Any]:
    time.sleep(0.03)
    return {
        "success": True,
        "order_id": order_id,
        "status": "In Transit",
        "eta": "2026-12-17",
        "carrier": "BlueDart Express",
    }


@trace_tool(name="payment_gateway_refund", retry_count=2)
def failing_tool(order_id: str) -> Dict[str, Any]:
    time.sleep(0.04)
    raise TimeoutError(f"Upstream payment gateway timed out after 2 retries for order {order_id}")


@trace_llm(model="claude-sonnet-4-6", provider="anthropic", temperature=0.3)
def synthesize_response(prompt: str, tool_result: Dict[str, Any]) -> Dict[str, Any]:
    time.sleep(0.06)
    return {
        "content": (
            f"Order #{tool_result.get('order_id')} is currently {tool_result.get('status')} "
            f"via {tool_result.get('carrier')}, expected by {tool_result.get('eta')}."
        ),
        "input_tokens": 240,
        "output_tokens": 42,
        "finish_reason": "stop",
    }


@trace_tts(model="eleven-turbo-v2", sample_rate=24000)
def synthesize_speech(text: str) -> Dict[str, Any]:
    time.sleep(0.03)
    return {
        "audio_bytes": 48200,
        "duration_s": 2.9,
        "format": "pcm_24000",
    }


@trace_agent_step(name="react_pipeline")
def run_react_pipeline(query: str) -> str:
    plan_with_llm(prompt=query)
    order = lookup_order(order_id="4821")
    final = synthesize_response(prompt=query, tool_result=order)
    return str(final["content"])


@trace_agent_step(name="rag_tool_pipeline")
def run_rag_tool_pipeline(query: str) -> str:
    docs = retrieve_knowledge(query=query, top_k=3)
    plan_with_llm(prompt=query, context=str(docs))
    order = lookup_order(order_id="4821")
    final = synthesize_response(prompt=query, tool_result=order)
    return str(final["content"])


@trace_agent_step(name="multimodal_voice_pipeline")
def run_multimodal_pipeline(audio_clip: str) -> Dict[str, Any]:
    asr_res = transcribe_audio(audio_clip=audio_clip, duration_s=3.8)
    transcript = asr_res["transcript"]
    docs = retrieve_knowledge(query=transcript, top_k=3)
    plan_with_llm(prompt=transcript, context=str(docs))
    order = lookup_order(order_id="4821")
    final = synthesize_response(prompt=transcript, tool_result=order)
    speech = synthesize_speech(text=str(final["content"]))
    return {"text": final["content"], "audio": speech}


@trace_agent_step(name="failing_tool_pipeline")
def run_failure_pipeline(query: str) -> None:
    plan_with_llm(prompt=query)
    failing_tool(order_id="9910")


def execute_named_pipeline(pipeline_name: str, run_id: str | None = None, session_id: str | None = None) -> Dict[str, Any]:
    """Execute one of the demo pipelines inside an AgentLens run & session context."""
    with run_context(run_id=run_id) as active_run, session_context(session_id=session_id) as active_sess:
        if pipeline_name == "react":
            out = run_react_pipeline("Where is order #4821?")
            return {"run_id": active_run, "session_id": active_sess, "status": "OK", "output": out}
        if pipeline_name == "rag":
            out = run_rag_tool_pipeline("What is the ETA policy and status for order #4821?")
            return {"run_id": active_run, "session_id": active_sess, "status": "OK", "output": out}
        if pipeline_name == "multimodal":
            out = run_multimodal_pipeline("voice_query_order_4821.wav")
            return {"run_id": active_run, "session_id": active_sess, "status": "OK", "output": out["text"]}
        if pipeline_name == "failure":
            try:
                run_failure_pipeline("Issue refund for order #9910")
            except TimeoutError as exc:
                return {"run_id": active_run, "session_id": active_sess, "status": "ERROR", "error": str(exc)}
        raise ValueError(f"Unknown pipeline: {pipeline_name}")
