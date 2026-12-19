"""Pricing lookup: exact names, dated names, and unknown models."""
from app.services.pricing import DEFAULT_PRICING_PER_1M, calculate_cost_usd, get_pricing


def test_exact_model_name():
    assert get_pricing("gpt-4o") == (2.50, 10.00)


def test_dated_model_name_uses_longest_prefix():
    # Must match "gpt-4o-mini", not the shorter "gpt-4o".
    assert get_pricing("gpt-4o-mini-2024-07-18") == (0.15, 0.60)


def test_unknown_model_uses_default():
    assert get_pricing("some-new-model") == DEFAULT_PRICING_PER_1M


def test_cost_for_one_million_tokens_each():
    assert calculate_cost_usd("gpt-4o-mini", 1_000_000, 1_000_000) == 0.75
