"""The approval queue of photo findings and incident reports: the reporter's direct manager,
then the safety officer. A reporter with no manager (or no employee id) goes to the officer only.

data/queue/approval_items.jsonl      one submitted item per line
data/queue/approval_decisions.jsonl  one decision per line; an item's status is derived from these
data/queue/images/                   downscaled photos, named by content hash
Both files are append-only: the m03 endpoint and the app are separate processes, so nothing is
rewritten. A broken line is an error, never skipped.
"""
import hashlib
import threading
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError, model_validator

from common import action_queue, clock
from common.config import get_settings
from common.data import load_employees
from common.schemas import CorrectiveAction, Employee, Finding, Incident

OFFICER = "ממונה בטיחות"
Stage = Literal["manager", "officer"]
ITEMS, DECISIONS = "approval_items.jsonl", "approval_decisions.jsonl"
_LOCK = threading.RLock()  # the endpoint is threaded


class Item(BaseModel):
    item_id: str  # "I-<incident_id>" | "F-<finding_id>", also the corrective action's id
    reporter_id: str | None = None  # kept out of the payload, so it never reaches a prompt
    submitted_on: date
    incident: Incident | None = None
    finding: Finding | None = None
    image_name: str | None = None

    @model_validator(mode="after")
    def _one_payload(self) -> "Item":
        if (self.incident is None) == (self.finding is None):
            raise ValueError("an item holds exactly one incident or finding")
        return self


class Decision(BaseModel):
    item_id: str
    stage: Stage
    approve: bool
    action_text: str = ""
    owner: str = ""
    due_date: date | None = None
    reason: str = ""  # required when approve is False
    decided_on: date


def queue_dir() -> Path:
    return get_settings(load_env=False).data_dir / "queue"


def employees() -> dict[str, Employee]:
    return {e.employee_id: e for e in load_employees()}


def manager_of(employee_id: str | None) -> str | None:
    """The direct manager's employee id, or None: the safety officer approves."""
    employee = employees().get(employee_id)
    return employee.manager_id if employee else None


def person_name(employee_id: str | None) -> str:
    if not employee_id:
        return OFFICER
    employee = employees().get(employee_id)
    return employee.name if employee else employee_id


def owner_options() -> list[str]:
    """Who can own a corrective action: every employee, then the safety officer."""
    return [e.name for e in load_employees()] + [OFFICER]


def _read(name: str, model) -> list:
    path = queue_dir() / name
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            rows.append(model.model_validate_json(line))
        except ValidationError as e:
            raise ValueError(f"{name} line {number} is not valid") from e
    return rows


def _append(name: str, row: BaseModel) -> None:
    path = queue_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(row.model_dump_json() + "\n")


def _items() -> dict[str, Item]:
    return {i.item_id: i for i in _read(ITEMS, Item)}


def _decisions() -> dict[str, list[Decision]]:
    out: dict[str, list[Decision]] = {}
    for d in _read(DECISIONS, Decision):
        out.setdefault(d.item_id, []).append(d)
    return out


def _status_of(item: Item, decisions: list[Decision]) -> str:
    if any(not d.approve for d in decisions):
        return "rejected"
    if any(d.stage == "officer" for d in decisions):
        return "approved"
    if decisions or manager_of(item.reporter_id) is None:
        return "officer"
    return "manager"


def status(item_id: str) -> str | None:
    """"manager" | "officer" | "approved" | "rejected", or None for an unknown item."""
    item = _items().get(item_id)
    return None if item is None else _status_of(item, _decisions().get(item_id, []))


def _submit(item: Item, image: bytes | None = None) -> str:
    with _LOCK:
        state = status(item.item_id)
        if state is not None:
            return "already_pending" if state in ("manager", "officer") else f"already_{state}"
        if image is not None:
            item.image_name = f"{hashlib.sha256(image).hexdigest()[:16]}.jpg"
            path = queue_dir() / "images" / item.image_name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(image)
        _append(ITEMS, item)
    return "queued"


def submit_incident(incident: Incident, reporter_id: str | None = None) -> str:
    """"queued" | "already_pending" | "already_approved" | "already_rejected"; only "queued"
    writes."""
    return _submit(Item(item_id=f"I-{incident.incident_id}", reporter_id=reporter_id,
                        submitted_on=clock.today(), incident=incident))


def submit_finding(finding: Finding, reporter_id: str | None, image: bytes | None = None) -> str:
    """Like submit_incident. `image` is the already downscaled photo."""
    return _submit(Item(item_id=f"F-{finding.finding_id}", reporter_id=reporter_id,
                        submitted_on=clock.today(), finding=finding), image)


def waiting() -> dict[str, list[Item]]:
    """Items waiting for a decision, by approver id; "" is the safety officer."""
    decisions = _decisions()
    out: dict[str, list[Item]] = {}
    for item in _items().values():
        state = _status_of(item, decisions.get(item.item_id, []))
        if state == "manager":
            out.setdefault(manager_of(item.reporter_id), []).append(item)
        elif state == "officer":
            out.setdefault("", []).append(item)
    return out


def last_decision(item_id: str) -> Decision | None:
    rows = _decisions().get(item_id)
    return rows[-1] if rows else None


def rejection_reason(item_id: str) -> str | None:
    return next((d.reason for d in _decisions().get(item_id, []) if not d.approve), None)


def level(item: Item) -> str:
    return item.incident.severity if item.incident else item.finding.risk_level


def days_waiting(item: Item, today: date | None = None) -> int:
    return ((today or clock.today()) - item.submitted_on).days


def prefill(item: Item, today: date | None = None) -> tuple[str, str, date | None]:
    """(action, owner, due date) shown to the current approver. A passed date is dropped."""
    today = today or clock.today()
    previous = last_decision(item.item_id)
    if previous is not None:
        action, owner, due = previous.action_text, previous.owner, previous.due_date
    else:
        manager = manager_of(item.reporter_id)
        action = item.finding.suggested_action if item.finding else ""
        owner = person_name(manager)
        due = (action_queue.default_due_date(item.finding.risk_level, today)
               if item.finding else None)
    return action, owner, due if due and due >= today else None


def approve(item_id: str, stage: Stage, action_text: str, owner: str,
            due_date: date | None) -> bool:
    """False if the item is not waiting at `stage`. The officer's approval writes the corrective
    action before the decision, so a retry after a failure skips the action already queued."""
    with _LOCK:
        if status(item_id) != stage:
            return False
        action_text = action_text.strip()
        if not action_text:
            raise ValueError("A corrective action is required.")
        if owner not in owner_options():
            raise ValueError("Choose an owner from the list.")
        if due_date is None or due_date < clock.today():
            raise ValueError("A due date that is not in the past is required.")
        if stage == "officer":
            item = _items()[item_id]
            source = "incident" if item.incident else "finding"
            ref = item.incident.incident_id if item.incident else item.finding.finding_id
            action_queue.append_actions(
                [CorrectiveAction(action_id=item_id, text=action_text, owner=owner,
                                  due_date=due_date, source=source, source_ref=ref)],
                action_queue.default_queue_path())
        _append(DECISIONS, Decision(item_id=item_id, stage=stage, approve=True,
                                    action_text=action_text, owner=owner, due_date=due_date,
                                    decided_on=clock.today()))
    return True


def reject(item_id: str, stage: Stage, reason: str) -> bool:
    """False if the item is not waiting at `stage`. Rejection is final and needs a reason."""
    with _LOCK:
        if status(item_id) != stage:
            return False
        if not reason.strip():
            raise ValueError("Write why the item is rejected.")
        _append(DECISIONS, Decision(item_id=item_id, stage=stage, approve=False,
                                    reason=reason.strip(), decided_on=clock.today()))
    return True


def approved() -> list[tuple[Item, Decision]]:
    """Officer-approved items, each with the officer's decision."""
    items = _items()
    return [(items[item_id], d) for item_id, rows in _decisions().items() for d in rows
            if d.stage == "officer" and d.approve and item_id in items]


def approved_incidents() -> list[Incident]:
    return [item.incident for item, _ in approved() if item.incident]


def image_path(item: Item) -> Path | None:
    if not item.image_name:
        return None
    path = queue_dir() / "images" / item.image_name
    return path if path.exists() else None
