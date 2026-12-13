"""Incidents for the toolbox talk: the seeded demo rows plus the approved queue.

Only incidents the safety officer approved are read (approvals.approved_incidents).
The month is the event date (occurred_on), not the report date.
"""
from datetime import date

from common import approvals
from common.data import load_incidents
from common.schemas import Incident


def _all_approved() -> dict[str, Incident]:
    # the seed and the store can hold the same incident: keep one copy per incident_id
    return {i.incident_id: i for i in load_incidents() + approvals.approved_incidents()}


def month_incidents(month: str) -> list[Incident]:
    """Incidents whose event date falls in month ("YYYY-MM"). Raises ValueError for other input."""
    date.fromisoformat(f"{month}-01")
    rows = [i for i in _all_approved().values() if i.occurred_on.strftime("%Y-%m") == month]
    return sorted(rows, key=lambda i: (i.occurred_on, i.incident_id))


def latest_month() -> str | None:
    """Default for the tab: the latest month that has an approved incident."""
    months = {i.occurred_on.strftime("%Y-%m") for i in _all_approved().values()}
    return max(months) if months else None
