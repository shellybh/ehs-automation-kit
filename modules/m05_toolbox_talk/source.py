"""What the toolbox talk is built from: the seeded demo incidents, plus the incidents and photo
findings the safety officer approved (common/approvals.py).

An incident belongs to the month of its event date (occurred_on), not the report date. A finding
belongs to the month it was submitted.
"""
from dataclasses import dataclass
from datetime import date

from common import approvals
from common.data import load_incidents
from common.schemas import Incident

FINDING_CATEGORY = "safety walk"


@dataclass(frozen=True)
class Event:
    """One thing the talk can be about. Holds no name and no reporter."""
    event_id: str  # incident_id or finding_id
    on: date
    source: str  # "accident" | "near_miss" | "hazard" (reports) or "finding" (photos)
    level: str  # severity or risk level
    category: str
    what: str
    causes: tuple[str, ...] = ()
    action: str = ""  # the officer-approved corrective action

    @classmethod
    def from_incident(cls, incident: Incident, action: str = "") -> "Event":
        return cls(incident.incident_id, incident.occurred_on, incident.report_type, incident.level,
                   incident.category, incident.description_he, tuple(incident.five_why), action)


def _all_events() -> list[Event]:
    # keyed by id: the seed and the queue can hold the same incident, and the approved one wins
    events = {i.incident_id: Event.from_incident(i) for i in load_incidents()}
    for item, decision in approvals.approved():
        if item.incident:
            event = Event.from_incident(item.incident, decision.action_text)
        else:
            f = item.finding
            event = Event(f.finding_id, item.submitted_on, "finding", f.risk_level,
                          FINDING_CATEGORY, f.hazard, action=decision.action_text)
        events[event.event_id] = event
    return list(events.values())


def month_events(month: str) -> list[Event]:
    """Events of month ("YYYY-MM"). Raises ValueError for other input."""
    date.fromisoformat(f"{month}-01")
    rows = [e for e in _all_events() if e.on.strftime("%Y-%m") == month]
    return sorted(rows, key=lambda e: (e.on, e.event_id))


def latest_month() -> str | None:
    """Default for the tab in live mode: the latest month that has an approved event."""
    months = {e.on.strftime("%Y-%m") for e in _all_events()}
    return max(months) if months else None
