"""Who approves an incident, and what approval does.

The reporter's direct manager approves; a reporter with no manager (or no employee id) goes to the
safety officer. Approving writes a corrective action on the approver's name to the m04 queue and
moves the incident to the approved store.
"""
from datetime import date

from common.data import load_employees
from common.schemas import CorrectiveAction, Employee
from modules.m02_photo_hazards.action_queue import append_actions, default_queue_path
from modules.m03_incident_intake import store

OFFICER = "ממונה בטיחות"


def employees() -> dict[str, Employee]:
    return {e.employee_id: e for e in load_employees()}


def manager_of(employee_id: str | None) -> str | None:
    """The direct manager's employee id, or None: the safety officer approves."""
    employee = employees().get(employee_id)
    return employee.manager_id if employee else None


def approver_id(incident_id: str) -> str | None:
    return manager_of(store.reporter_of(incident_id))


def owner_name(employee_id: str | None) -> str:
    return employees()[employee_id].name if employee_id else OFFICER


def approve(incident_id: str, action_text: str, due_date: date) -> bool:
    """False if the incident is not pending. The action is written first: a retry after a failure
    between the two writes skips the action that is already queued."""
    if not action_text.strip():
        raise ValueError("A corrective action is required to approve an incident.")
    if due_date < date.today():
        raise ValueError("The due date cannot be in the past.")
    if incident_id not in {i.incident_id for i in store.list_pending()}:
        return False
    action = CorrectiveAction(
        action_id=f"I-{incident_id}", text=action_text.strip(),
        owner=owner_name(approver_id(incident_id)), due_date=due_date,
        source="incident", source_ref=incident_id)
    append_actions([action], default_queue_path())
    return store.approve(incident_id)
