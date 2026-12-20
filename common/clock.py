"""The app's one "today": every stamp and every default report date comes from here."""
from datetime import date

from common.config import get_settings

DEMO_TODAY = date(2026, 11, 30)  # the demo data is built for this date


def today() -> date:
    return DEMO_TODAY if get_settings().mode == "demo" else date.today()
