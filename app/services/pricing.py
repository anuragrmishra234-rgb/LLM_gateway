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


def get_pricing(model: str) -> tuple[float, float]:
    """
    Return (input, output) USD per 1M tokens for a model.

    Providers often reply with a dated name, e.g. "gpt-4o-mini-2024-07-18".
    So after an exact match we take the LONGEST table key the name starts
    with: "gpt-4o-mini-2024-07-18" matches "gpt-4o-mini", not "gpt-4o".
    """
    if model in MODEL_PRICING_PER_1M:
        return MODEL_PRICING_PER_1M[model]
    matches = [key for key in MODEL_PRICING_PER_1M if model.startswith(key)]
    if matches:
        return MODEL_PRICING_PER_1M[max(matches, key=len)]
    return DEFAULT_PRICING_PER_1M


def calculate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Compute request cost in USD, rounded to 8 decimal places."""
    input_rate, output_rate = get_pricing(model)
    cost = (prompt_tokens * input_rate + completion_tokens * output_rate) / 1_000_000
    return round(cost, 8)
