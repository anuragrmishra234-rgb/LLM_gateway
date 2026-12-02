"""
Model pricing calculator (USD per 1,000,000 tokens).

Keeping pricing in a dedicated module makes it easy to update or load from
a config file in Phase 8 (Smart Routing).
"""

# Format: model_name -> (input_usd_per_1m, output_usd_per_1m)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    # OpenAI
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4-turbo": (10.00, 30.00),
    "gpt-3.5-turbo": (0.50, 1.50),
    # Anthropic (used in Phase 4+)
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
    # Google Gemini (used in Phase 4+)
    "gemini-1.5-flash": (0.075, 0.30),
    "gemini-1.5-pro": (1.25, 5.00),
}

# Fallback when an unknown/custom model is requested
DEFAULT_PRICING_PER_1M: tuple[float, float] = (1.00, 3.00)


def calculate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Compute request cost in USD, rounded to 8 decimal places."""
    input_rate, output_rate = MODEL_PRICING_PER_1M.get(model, DEFAULT_PRICING_PER_1M)
    cost = (prompt_tokens * input_rate + completion_tokens * output_rate) / 1_000_000
    return round(cost, 8)
