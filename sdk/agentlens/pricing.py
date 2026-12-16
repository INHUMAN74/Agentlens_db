"""Model pricing tables ($ per 1M tokens) and cost calculation helpers."""

from typing import Dict, Tuple

# (input_usd_per_1m_tokens, output_usd_per_1m_tokens)
MODEL_PRICING_PER_1M: Dict[str, Tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-haiku-4-5": (0.80, 4.00),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "llama-3.3-70b": (0.59, 0.79),
}


def compute_llm_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Compute USD cost for an LLM call using the pricing table."""
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model.lower(), (1.00, 3.00))
    cost = (max(0, input_tokens) * in_rate + max(0, output_tokens) * out_rate) / 1_000_000.0
    return round(cost, 8)
