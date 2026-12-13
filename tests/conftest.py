import pytest

from common import action_queue, approvals


@pytest.fixture(autouse=True)
def isolated_queue(tmp_path, monkeypatch):
    """No test reads or writes the real data/queue/."""
    queue = tmp_path / "queue"
    monkeypatch.setattr(approvals, "queue_dir", lambda: queue)
    monkeypatch.setattr(action_queue, "default_queue_path", lambda: queue / "actions.jsonl")
    return queue
