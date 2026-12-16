"""Unit tests for PII redaction, SHA-256 hashing, and LLM cost calculation."""

from agentlens.pricing import compute_llm_cost_usd
from agentlens.redact import hash_payload, prepare_io


def test_prepare_io_redacts_pii_but_hashes_raw() -> None:
    raw = "Contact alice@example.com with key sk-1234567890abcdef1234"
    display, digest = prepare_io(raw, redact=True, max_chars=200)

    assert "[REDACTED_EMAIL]" in display
    assert "[REDACTED_API_KEY]" in display
    assert "alice@example.com" not in display
    assert digest == hash_payload(raw)


def test_prepare_io_truncates_long_text() -> None:
    raw = "x" * 150
    display, digest = prepare_io(raw, redact=False, max_chars=50)

    assert len(display) == 50
    assert display.endswith("...")
    assert digest == hash_payload(raw)


def test_compute_llm_cost_usd() -> None:
    # gpt-4o: $2.50/1M input, $10.00/1M output
    cost = compute_llm_cost_usd("gpt-4o", input_tokens=1000, output_tokens=500)
    assert cost == round((1000 * 2.50 + 500 * 10.00) / 1_000_000.0, 8)
