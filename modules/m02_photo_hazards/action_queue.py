"""Officer-approved findings -> the m04 corrective-action queue (JSON lines of CorrectiveAction)."""
import json
from datetime import date, timedelta
from pathlib import Path

from common.config import get_settings
from common.schemas import CorrectiveAction, Finding

DAYS_BY_RISK = {"critical": 3, "high": 7, "medium": 30, "low": 60}  # default only; officer may change


def default_queue_path() -> Path:
    return get_settings(load_env=False).data_dir / "queue" / "m04_corrective_actions.jsonl"


def default_due_date(risk_level: str, today: date | None = None) -> date:
    return (today or date.today()) + timedelta(days=DAYS_BY_RISK[risk_level])


def _existing_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["action_id"] for line in path.read_text(encoding="utf-8").splitlines()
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


def enqueue_approved(findings: list[Finding], owner: str, due_date: date,
                     path: Path | None = None) -> int:
    """Append ONLY findings with approved_by_officer=True. Returns how many were added.
    Already-queued findings (same action_id) are skipped, so re-sending is safe."""
    actions = [CorrectiveAction(action_id=f"F-{f.finding_id}", text=f"{f.hazard}: {f.suggested_action}",
                                owner=owner, due_date=due_date, source="finding",
                                source_ref=f.finding_id)
               for f in findings if f.approved_by_officer]
    return append_actions(actions, path or default_queue_path())
