"""The m04 corrective-action queue: JSON lines of CorrectiveAction."""
import json
from datetime import date, timedelta
from pathlib import Path

from pydantic import ValidationError

from common import clock
from common.config import get_settings
from common.schemas import CorrectiveAction

DAYS_BY_RISK = {"critical": 3, "high": 7, "medium": 30, "low": 60}  # default only; officer may change


def default_queue_path() -> Path:
    return get_settings(load_env=False).data_dir / "queue" / "m04_corrective_actions.jsonl"


def default_due_date(risk_level: str, today: date | None = None) -> date:
    return (today or clock.today()) + timedelta(days=DAYS_BY_RISK[risk_level])


def _existing_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["action_id"] for line in path.read_text(encoding="utf-8").split("\n")
            if line.strip()}


def append_actions(actions: list[CorrectiveAction], path: Path) -> int:
    """Append the actions whose action_id is not queued yet. Returns how many were added."""
    seen = _existing_ids(path)
    rows = [a.model_dump_json() for a in actions if a.action_id not in seen]
    if rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(rows) + "\n")
    return len(rows)


def load_queue(path: Path) -> list[CorrectiveAction]:
    """A missing file is an empty queue. A broken line is an error, never silently skipped."""
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            rows.append(CorrectiveAction.model_validate_json(line))
        except ValidationError as e:
            raise ValueError(f"{path.name} line {number} is not a valid corrective action") from e
    return rows
