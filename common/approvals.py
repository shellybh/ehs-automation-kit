"""The approval queue of photo findings and incident reports: the reporter's direct manager,
then the safety officer. A reporter with no manager (or no employee id) goes to the officer only.
Only the officer ends an item: a manager's rejection is a recommendation. A serious or critical
accident, or a near miss, hazard or photo finding with a critical risk, waits at both from the
start; the officer may decide first.

data/queue/approval_items.jsonl      one submitted item per line
data/queue/approval_decisions.jsonl  one decision per line; an item's status is derived from these
data/queue/images/                   downscaled photos, named by content hash
Both files are append-only: the m03 endpoint and the app are separate processes, so nothing is
rewritten. A broken line does not stop the rest, and is always reported (broken_lines): a report in it
is missing until the line is fixed, and an item whose decision is in it waits for a decision again.
The corrective action of an approved item is read from the officer's decision, so there is no second
file that a failed write can leave behind.
"""
import hashlib
from datetime import date
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ValidationError, model_validator

from common import action_queue, clock, file_lock
from common.config import get_settings
from common.data import load_employees
from common.schemas import (
    CorrectiveAction,
    Employee,
    Finding,
    Incident,
    ReportType,
    RiskLevel,
    Severity,
)

OFFICER = "ממונה בטיחות"
Stage = Literal["manager", "officer"]
URGENT_SEVERITY = ("serious", "critical")  # accidents the officer sees at once
URGENT_RISK = ("critical",)  # near misses, hazards and photo findings, likewise
ITEMS, DECISIONS = "approval_items.jsonl", "approval_decisions.jsonl"
LOCK_FILE = ".lock"


class Item(BaseModel):
    item_id: str  # "I-<incident_id>" | "F-<finding_id>", also the corrective action's id
    reporter_id: str | None = None  # kept out of the payload, so it never reaches a prompt
    submitted_on: date
    source_text: str | None = None  # the report as written, for the approvers only: it may hold names
    incident: Incident | None = None
    finding: Finding | None = None
    image_name: str | None = None
    sent_with: str | None = None  # the same for all findings of one analysis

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
    report_type: ReportType | None = None  # the officer's corrected type; None = unchanged
    level: str | None = None  # the officer's corrected severity or risk level; None = unchanged
    location: str | None = None  # the officer's corrected place; None = unchanged, "" = not known
    description: str | None = None  # the officer's corrected description; None = unchanged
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


def _read(name: str, model) -> tuple[list, list[str]]:
    """(rows, broken lines as "file line n"). Bytes, so a line cut inside a letter breaks only itself."""
    path = queue_dir() / name
    if not path.exists():
        return [], []
    rows, broken = [], []
    for number, line in enumerate(path.read_bytes().split(b"\n"), 1):
        if not line.strip():
            continue
        try:
            rows.append(model.model_validate_json(line))
        except ValidationError:
            broken.append(f"{name} line {number}")
    return rows, broken


def read_rows(name: str, model) -> list:
    """The readable rows. Whoever shows them also shows broken_lines()."""
    return _read(name, model)[0]


def broken_in(name: str, model) -> list[str]:
    return _read(name, model)[1]


def broken_lines() -> list[str]:
    """Lines of the queue files that cannot be read, by file and number, without their content."""
    return broken_in(ITEMS, Item) + broken_in(DECISIONS, Decision)


def locked():
    """Held from the check to the write, by one process and one thread at a time."""
    return file_lock.locked(queue_dir() / LOCK_FILE)


def append_row(name: str, row: BaseModel) -> None:
    path = queue_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as fh:
        if fh.tell():
            fh.seek(-1, 2)
            if fh.read(1) != b"\n":  # the last write was cut: do not glue this row to it
                fh.write(b"\n")
        fh.write(row.model_dump_json().encode("utf-8") + b"\n")


def _items() -> dict[str, Item]:
    return {i.item_id: i for i in read_rows(ITEMS, Item)}


def _decisions() -> dict[str, list[Decision]]:
    out: dict[str, list[Decision]] = {}
    for d in read_rows(DECISIONS, Decision):
        out.setdefault(d.item_id, []).append(d)
    return out


def is_urgent(payload: Incident | Finding) -> bool:
    if isinstance(payload, Incident) and payload.severity:
        return payload.severity in URGENT_SEVERITY
    return payload.risk_level in URGENT_RISK


def _open_stages(item: Item, decisions: list[Decision]) -> tuple[Stage, ...]:
    """Who may decide now. Empty once the officer decided."""
    if any(d.stage == "officer" for d in decisions):
        return ()
    if decisions or manager_of(item.reporter_id) is None:
        return ("officer",)
    if is_urgent(item.incident or item.finding):
        return ("officer", "manager")
    return ("manager",)


def _status_of(item: Item, decisions: list[Decision]) -> str:
    if stages := _open_stages(item, decisions):
        return stages[0]
    final = next(d for d in decisions if d.stage == "officer")
    return "approved" if final.approve else "rejected"


def _is_open_at(item_id: str, stage: Stage) -> bool:
    item = _items().get(item_id)
    return item is not None and stage in _open_stages(item, _decisions().get(item_id, []))


def status(item_id: str) -> str | None:
    """"manager" | "officer" | "approved" | "rejected", or None for an unknown item. An urgent
    item is "officer" from the start, even while its manager may still propose an action."""
    item = _items().get(item_id)
    return None if item is None else _status_of(item, _decisions().get(item_id, []))


def _add(item: Item, image: bytes | None = None) -> str:
    """Call inside locked()."""
    state = status(item.item_id)
    if state is not None:
        return "already_pending" if state in ("manager", "officer") else f"already_{state}"
    if image is not None:
        item.image_name = f"{hashlib.sha256(image).hexdigest()[:16]}.jpg"
        path = queue_dir() / "images" / item.image_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image)
    append_row(ITEMS, item)
    return "queued"


def incident_id_for(incident: Incident, reporter_id: str | None) -> str:
    """The id of this reporter's report. The same report from someone else gets a number (-2, -3):
    each one reaches its own manager, and the id does not show who sent it."""
    items, n = _items(), 1
    while True:
        incident_id = incident.incident_id if n == 1 else f"{incident.incident_id}-{n}"
        item = items.get(f"I-{incident_id}")
        if item is None or item.reporter_id == reporter_id:
            return incident_id
        n += 1


def submit_incident(incident: Incident, reporter_id: str | None = None,
                    source_text: str | None = None) -> str:
    """"queued" | "already_pending" | "already_approved" | "already_rejected"; only "queued"
    writes. Its id is incident_id_for(). `source_text` is the report as the worker wrote it."""
    with locked():
        incident = incident.model_copy(update={"incident_id": incident_id_for(incident, reporter_id)})
        return _add(Item(item_id=f"I-{incident.incident_id}", reporter_id=reporter_id,
                         submitted_on=clock.today(), incident=incident, source_text=source_text))


def submit_finding(finding: Finding, reporter_id: str | None, image: bytes | None = None,
                   sent_with: str | None = None) -> str:
    """Like submit_incident. `image` is the already downscaled photo."""
    with locked():
        return _add(Item(item_id=f"F-{finding.finding_id}", reporter_id=reporter_id,
                         submitted_on=clock.today(), finding=finding, sent_with=sent_with), image)


def submit_findings(findings: list[Finding], reporter_id: str | None, image: bytes) -> list[str]:
    """The findings of one analysis of one photo; one outcome each."""
    sent_with = hashlib.sha256("|".join(sorted(f.finding_id for f in findings)).encode()).hexdigest()[:8]
    return [submit_finding(f, reporter_id, image, sent_with) for f in findings]


def similar(item: Item) -> list[Item]:
    """Other items that may be about the same event, decided ones included. A hint for the approver:
    nothing is merged or blocked."""
    return [other for other in _items().values()
            if other.item_id != item.item_id and _may_be_the_same(item, other)]


def _may_be_the_same(a: Item, b: Item) -> bool:
    """Reports: the same event date, and the same category or the same text. Photo findings: the same
    photo, analysed another time."""
    if a.incident and b.incident:
        same_text = a.incident.incident_id.split("-")[:2] == b.incident.incident_id.split("-")[:2]
        return a.incident.occurred_on == b.incident.occurred_on and (
            same_text or a.incident.category == b.incident.category)
    if a.finding and b.finding:
        return bool(a.image_name) and a.image_name == b.image_name and a.sent_with != b.sent_with
    return False


def waiting() -> dict[str, list[Item]]:
    """Items waiting for a decision, by approver id; "" is the safety officer. An urgent item
    is listed under both until its manager decides."""
    decisions = _decisions()
    out: dict[str, list[Item]] = {}
    for item in _items().values():
        for stage in _open_stages(item, decisions.get(item.item_id, [])):
            approver = manager_of(item.reporter_id) if stage == "manager" else ""
            out.setdefault(approver, []).append(item)
    return out


def last_decision(item_id: str) -> Decision | None:
    rows = _decisions().get(item_id)
    return rows[-1] if rows else None


def rejection_reason(item_id: str) -> str | None:
    """The officer's reason, or None if the item was not rejected."""
    return _reason_at(item_id, "officer")


def manager_rejection(item_id: str) -> str | None:
    """Why the manager recommends rejecting, or None."""
    return _reason_at(item_id, "manager")


def _reason_at(item_id: str, stage: Stage) -> str | None:
    return next((d.reason for d in _decisions().get(item_id, [])
                 if d.stage == stage and not d.approve), None)


def level(item: Item) -> str:
    return item.incident.level if item.incident else item.finding.risk_level


def level_options(item: Item, report_type: str | None = None) -> tuple[str, ...]:
    """Severities for an accident, risk levels for everything else."""
    kind = report_type or (item.incident.report_type if item.incident else None)
    return get_args(Severity if kind == "accident" else RiskLevel)


def _corrected(item: Item, decision: Decision) -> Item:
    """A copy with the officer's corrections. The queue file keeps the model's values."""
    new_level = decision.level or level(item)
    if item.finding:
        return item.model_copy(
            update={"finding": item.finding.model_copy(update={"risk_level": new_level})})
    kind = decision.report_type or item.incident.report_type
    is_accident = kind == "accident"
    changes = {"report_type": kind, "severity": new_level if is_accident else None,
               "risk_level": None if is_accident else new_level}
    if decision.description is not None:
        changes["description_he"] = decision.description
    if decision.location is not None:
        missing = [f for f in item.incident.missing_fields if f != "location"]
        changes["location"] = decision.location or None
        changes["missing_fields"] = missing if decision.location else [*missing, "location"]
    return item.model_copy(update={"incident": item.incident.model_copy(update=changes)})


def days_waiting(item: Item, today: date | None = None) -> int:
    return ((today or clock.today()) - item.submitted_on).days


def prefill(item: Item, today: date | None = None,
            new_level: str | None = None) -> tuple[str, str, date | None]:
    """(action, owner, due date) shown to the current approver. A passed date is dropped. With no
    manager proposal the owner is empty, so whoever approves has to choose who does the action, and a
    finding's due date follows `new_level`, the officer's corrected level."""
    today = today or clock.today()
    previous = last_decision(item.item_id)
    if previous is not None and previous.approve:
        action, owner, due = previous.action_text, previous.owner, previous.due_date
    else:
        action = item.finding.suggested_action if item.finding else ""
        owner = ""
        due = (action_queue.default_due_date(new_level or item.finding.risk_level, today)
               if item.finding else None)
    return action, owner, due if due and due >= today else None


def _changed(new: str | None, model_value: str | None) -> str | None:
    """The officer's text, or None if it is the model's."""
    return None if new is None or new.strip() == (model_value or "").strip() else new.strip()


def approve(item_id: str, stage: Stage, action_text: str, owner: str,
            due_date: date | None, level: str | None = None,
            report_type: str | None = None, location: str | None = None,
            description: str | None = None) -> bool:
    """False if the item is not waiting at `stage`. The last four are the officer's corrections,
    logged only if they differ from the model's; an empty place means not known. One write: the
    officer's decision is also the corrective action (approved_actions), so a failure leaves neither."""
    with locked():
        if not _is_open_at(item_id, stage):
            return False
        item = _items()[item_id]
        model_level = item.incident.level if item.incident else item.finding.risk_level
        model_type = item.incident.report_type if item.incident else None
        rewrites = location is not None or description is not None
        if (level or report_type or rewrites) and stage != "officer":
            raise ValueError("Only the safety officer can correct the report.")
        if rewrites and not item.incident:
            raise ValueError("Only a report has a place and a description to correct.")
        if report_type and report_type not in (get_args(ReportType) if item.incident else ()):
            raise ValueError("Choose a report type from the list.")
        if (level or model_level) not in level_options(item, report_type):
            raise ValueError("Choose a severity for an accident, or a risk level for anything else.")
        if description is not None and not description.strip():
            raise ValueError("The description cannot be empty.")
        action_text = action_text.strip()
        if not action_text:
            raise ValueError("A corrective action is required.")
        if owner not in owner_options():
            raise ValueError("Choose an owner from the list.")
        if due_date is None or due_date < clock.today():
            raise ValueError("A due date that is not in the past is required.")
        append_row(DECISIONS, Decision(item_id=item_id, stage=stage, approve=True,
                                    action_text=action_text, owner=owner, due_date=due_date,
                                    report_type=None if report_type == model_type else report_type,
                                    level=None if level == model_level else level,
                                    location=_changed(location, item.incident and item.incident.location),
                                    description=_changed(
                                        description, item.incident and item.incident.description_he),
                                    decided_on=clock.today()))
    return True


def reject(item_id: str, stage: Stage, reason: str) -> bool:
    """False if the item is not waiting at `stage`. A reason is required. The
    officer's rejection is final; a manager's passes the item to the officer."""
    with locked():
        if not _is_open_at(item_id, stage):
            return False
        if not reason.strip():
            raise ValueError("Write why the item is rejected.")
        append_row(DECISIONS, Decision(item_id=item_id, stage=stage, approve=False,
                                    reason=reason.strip(), decided_on=clock.today()))
    return True


def _officer_approvals() -> list[Decision]:
    """One per approved item. The first officer decision counts, as in status()."""
    first = (next((d for d in rows if d.stage == "officer"), None) for rows in _decisions().values())
    return [d for d in first if d and d.approve]


def approved() -> list[tuple[Item, Decision]]:
    """Officer-approved items with the officer's level, each with the officer's decision."""
    items = _items()
    return [(_corrected(items[d.item_id], d), d) for d in _officer_approvals() if d.item_id in items]


def approved_actions() -> list[CorrectiveAction]:
    """The corrective action of each approved item. Read from the decisions alone, so a broken line
    in the items file does not hide the actions."""
    out = []
    for d in _officer_approvals():
        kind, ref = d.item_id.split("-", 1)
        out.append(CorrectiveAction(action_id=d.item_id, text=d.action_text, owner=d.owner,
                                    due_date=d.due_date, source_ref=ref,
                                    source="incident" if kind == "I" else "finding"))
    return out


def approved_incidents() -> list[Incident]:
    return [item.incident for item, _ in approved() if item.incident]


def image_path(item: Item) -> Path | None:
    if not item.image_name:
        return None
    path = queue_dir() / "images" / item.image_name
    return path if path.exists() else None
