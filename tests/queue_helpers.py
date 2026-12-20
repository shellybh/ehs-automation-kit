"""Shortcuts over common/approvals for tests that need pending or approved incidents."""
from datetime import timedelta

from common import approvals, clock
from common.schemas import Incident


def pending() -> list[Incident]:
    return [i.incident for items in approvals.waiting().values() for i in items if i.incident]


def approve_incident(incident_id: str) -> bool:
    """Approve through every remaining stage. False if the incident is not waiting."""
    item_id = f"I-{incident_id}"
    done = False
    while (stage := approvals.status(item_id)) in ("manager", "officer"):
        done = approvals.approve(item_id, stage, "פעולה", approvals.OFFICER,
                                 clock.today() + timedelta(days=7))
    return done


def reject_incident(incident_id: str) -> bool:
    item_id = f"I-{incident_id}"
    stage = approvals.status(item_id)
    return stage in ("manager", "officer") and approvals.reject(item_id, stage, "לא רלוונטי")


def add_approved(incident: Incident) -> None:
    approvals.submit_incident(incident)
    approve_incident(incident.incident_id)
