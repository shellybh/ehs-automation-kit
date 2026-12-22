import os

import pytest

from common import action_queue, approvals, config

# Tests never read the developer's .env: no key, no live call, the same result on every machine.
# Done at import, before the test modules are collected (some compute dates at import time).
ENV_VARS = ("EHS_MODE", "EHS_LLM_PROVIDER", "EHS_GEMINI_MODEL", "EHS_CLAUDE_MODEL",
            "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "EHS_MIN_CALL_INTERVAL")
config.load_dotenv = lambda *a, **kw: False
for _var in ENV_VARS:
    os.environ.pop(_var, None)


@pytest.fixture(autouse=True)
def isolated_queue(tmp_path, monkeypatch):
    """No test reads or writes the real data/queue/."""
    queue = tmp_path / "queue"
    monkeypatch.setattr(approvals, "queue_dir", lambda: queue)
    monkeypatch.setattr(action_queue, "default_queue_path", lambda: queue / "actions.jsonl")
    return queue
