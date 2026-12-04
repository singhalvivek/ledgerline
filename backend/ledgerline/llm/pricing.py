"""Token pricing for the cost dashboard and the llm_calls table."""
from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

# USD per million tokens: (input, output), standard rates. Checked on the providers' own pages on 2026-12-04:
#   https://platform.claude.com/docs/en/about-claude/pricing
#   https://aistudio.google.com/docs/pricing                      (output includes thinking tokens)
#   https://developers.openai.com/api/docs/models/gpt-4o-mini
# Until then this table held prices per *thousand* tokens, so every cost was 1,000 times too low.
USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),  # prompts up to 100,000 tokens; ours are about 3,000
    "claude-opus-4-5": (5.00, 25.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "fake": (0.0, 0.0),
}


def _price(model: str) -> tuple[float, float] | None:
    if model in USD_PER_MTOK:
        return USD_PER_MTOK[model]
    setting = os.getenv("LLM_USD_PER_MTOK", "").strip()  # "input,output", for a model that isn't listed
    if not setting:
        return None
    input_price, output_price = (float(part) for part in setting.split(","))
    return input_price, output_price


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """None when the model's price isn't known. An unknown cost must never look like a free one."""
    price = _price(model)
    if price is None:
        logger.warning("[no price] %s isn't in llm/pricing.py: add it, or set LLM_USD_PER_MTOK=input,output", model)
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000
