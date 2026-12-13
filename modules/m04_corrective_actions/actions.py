"""All corrective actions: the seeded demo table plus the queue written by m02."""
from pathlib import Path

from pydantic import ValidationError

from common import data
from common.schemas import CorrectiveAction
from modules.m02_photo_hazards.action_queue import default_queue_path


def load_queue(path: Path) -> list[CorrectiveAction]:
    """A missing file is an empty queue. A broken line is an error, never silently skipped."""
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(CorrectiveAction.model_validate_json(line))
        except ValidationError as e:
            raise ValueError(f"{path.name} line {number} is not a valid corrective action") from e
    return rows


def load_actions(queue_path: Path | None = None) -> list[CorrectiveAction]:
    return data.load_corrective_actions() + load_queue(queue_path or default_queue_path())
