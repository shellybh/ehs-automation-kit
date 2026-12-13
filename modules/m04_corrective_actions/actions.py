"""All corrective actions: the seeded demo table plus the approval queue."""
from pathlib import Path

from common import action_queue, data
from common.action_queue import load_queue
from common.schemas import CorrectiveAction

__all__ = ["load_actions", "load_queue"]


def load_actions(queue_path: Path | None = None) -> list[CorrectiveAction]:
    return data.load_corrective_actions() + load_queue(queue_path or action_queue.default_queue_path())
