"""All corrective actions (the seeded demo table plus the officer-approved items) and their closing.

The action's owner or the safety officer reports it done; only the officer closes it, after writing
how it was verified, or sends it back with a reason. Events are appended to
data/queue/action_events.jsonl and nothing is rewritten: an action's state is its last event.
"""
from datetime import date
from typing import Literal

from pydantic import BaseModel

from common import approvals, clock, data
from common.schemas import CorrectiveAction

EVENTS = "action_events.jsonl"


class ActionEvent(BaseModel):
    action_id: str
    kind: Literal["done", "returned", "closed"]
    by: str  # the owner's name, or the safety officer
    note: str = ""  # closed: how it was verified; returned: why
    on: date


def states() -> dict[str, ActionEvent]:
    """The last event of each action that has one."""
    return {e.action_id: e for e in approvals.read_rows(EVENTS, ActionEvent)}


def broken_lines() -> list[str]:
    """Unreadable lines of every queue file. An action whose last event is unreadable goes back to
    its state before that event, so it is never closed by mistake."""
    return approvals.broken_lines() + approvals.broken_in(EVENTS, ActionEvent)


def done_ids() -> set[str]:
    """Actions reported done and waiting for the officer to verify."""
    return {i for i, e in states().items() if e.kind == "done"}


def load_actions() -> list[CorrectiveAction]:
    rows = data.load_corrective_actions() + approvals.approved_actions()
    closed = {i for i, e in states().items() if e.kind == "closed"}
    return [a.model_copy(update={"status": "closed"}) if a.action_id in closed else a for a in rows]


def _open_action(action_id: str) -> CorrectiveAction | None:
    return next((a for a in load_actions() if a.action_id == action_id and a.status == "open"), None)


def _log(action_id: str, kind: str, by: str, note: str) -> bool:
    approvals.append_row(EVENTS, ActionEvent(action_id=action_id, kind=kind, by=by,
                                             note=note.strip(), on=clock.today()))
    return True


def report_done(action_id: str, by: str, note: str = "") -> bool:
    """False if the action is not open, or is already reported done."""
    with approvals.locked():
        action = _open_action(action_id)
        if action is None or action_id in done_ids():
            return False
        if by not in (action.owner, approvals.OFFICER):
            raise ValueError("Only the action's owner or the safety officer can report it done.")
        return _log(action_id, "done", by, note)


def close(action_id: str, by: str, verification: str) -> bool:
    """False if the action is not waiting for verification."""
    return _officer_decides(action_id, "closed", by, verification, "Write how it was verified.")


def send_back(action_id: str, by: str, reason: str) -> bool:
    """The officer found it is not done: the owner has to report it again. False as in close()."""
    return _officer_decides(action_id, "returned", by, reason, "Write why it is sent back.")


def _officer_decides(action_id: str, kind: str, by: str, note: str, missing: str) -> bool:
    with approvals.locked():
        if _open_action(action_id) is None or action_id not in done_ids():
            return False
        if by != approvals.OFFICER:
            raise ValueError("Only the safety officer verifies and closes an action.")
        if not note.strip():
            raise ValueError(missing)
        return _log(action_id, kind, by, note)
