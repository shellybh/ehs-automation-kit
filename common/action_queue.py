"""Default due dates of corrective actions, by risk level."""
from datetime import date, timedelta

from common import clock

DAYS_BY_RISK = {"critical": 3, "high": 7, "medium": 30, "low": 60}  # default only; officer may change


def default_due_date(risk_level: str, today: date | None = None) -> date:
    return (today or clock.today()) + timedelta(days=DAYS_BY_RISK[risk_level])
