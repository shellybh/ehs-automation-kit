"""One JSON line per LLM call: provider, model, tokens, estimated cost."""
import json
from datetime import datetime, timezone
from pathlib import Path

from common.config import get_settings

# USD per 1M tokens (input, output), list prices from SPEC §3. Gemini free tier = $0.
CLAUDE_PRICES = {"haiku": (0.10, 0.50), "sonnet": (2.0, 10.0)}


def estimate_cost(provider: str, model: str, tokens_in: int, tokens_out: int) -> float | None:
    if provider == "gemini":
        return 0.0
    for key, (p_in, p_out) in CLAUDE_PRICES.items():
        if key in model.lower():
            return round((tokens_in * p_in + tokens_out * p_out) / 1_000_000, 6)
    return None  # unknown model: say so rather than guess


def log_call(provider: str, model: str, tokens_in: int, tokens_out: int,
             path: Path | None = None) -> None:
    path = path or get_settings(load_env=False).log_path
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"timestamp": datetime.now(timezone.utc).isoformat(), "provider": provider,
           "model": model, "input_tokens": tokens_in, "output_tokens": tokens_out,
           "estimated_cost_usd": estimate_cost(provider, model, tokens_in, tokens_out)}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
