"""Officer-approved findings -> the m04 corrective-action queue (JSON lines of CorrectiveAction)."""
from datetime import date
from pathlib import Path

from common.action_queue import append_actions, default_due_date, default_queue_path
from common.schemas import CorrectiveAction, Finding

__all__ = ["default_due_date", "default_queue_path", "enqueue_approved"]


def enqueue_approved(findings: list[Finding], owner: str, due_date: date,
                     path: Path | None = None) -> int:
    """Append ONLY findings with approved_by_officer=True. Returns how many were added.
    Already-queued findings (same action_id) are skipped, so re-sending is safe."""
    actions = [CorrectiveAction(action_id=f"F-{f.finding_id}", text=f"{f.hazard}: {f.suggested_action}",
                                owner=owner, due_date=due_date, source="finding",
                                source_ref=f.finding_id)
               for f in findings if f.approved_by_officer]
    return append_actions(actions, path or default_queue_path())
