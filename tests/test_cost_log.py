import json

from common import cost_log


def test_log_call_appends_jsonl(tmp_path):
    p = tmp_path / "logs" / "llm_calls.jsonl"
    cost_log.log_call("claude", "claude-haiku-x", 1_000_000, 1_000_000, path=p)
    cost_log.log_call("gemini", "g", 10, 5, path=p)
    rows = [json.loads(line) for line in p.read_text().splitlines()]
    assert len(rows) == 2
    assert {"provider", "model", "input_tokens", "output_tokens",
            "estimated_cost_usd", "timestamp"} <= set(rows[0])
    assert rows[0]["estimated_cost_usd"] == 0.6  # 0.10 + 0.50 list price
    assert rows[1]["estimated_cost_usd"] == 0.0  # Gemini free tier


def test_unknown_claude_model_cost_is_none():
    assert cost_log.estimate_cost("claude", "mystery", 10, 10) is None
