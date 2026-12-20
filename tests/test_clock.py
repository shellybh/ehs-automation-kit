"""One "today" for the whole app: the frozen demo date in demo mode, the real date in live mode."""
from datetime import date, timedelta

import pytest

from common import approvals
from common.schemas import Finding
from modules.m04_corrective_actions.escalation import escalate_waiting
from modules.m05_toolbox_talk.source import month_events

DEMO = date(2026, 11, 30)
FINDING = Finding(finding_id="clock-1", hazard="כבל חשוף", risk_level="critical",
                  suggested_action="לבודד את הכבל",
                  image_ref="clock.jpg")


@pytest.fixture
def demo_mode(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")


def test_new_item_waits_from_the_demo_date(demo_mode):
    approvals.submit_finding(FINDING, None)
    assert [w.days_waiting for w in escalate_waiting(DEMO + timedelta(days=5))] == [5]


def test_approved_finding_is_in_the_demo_month_talk(demo_mode):
    approvals.submit_finding(FINDING, None)
    approvals.approve("F-clock-1", "officer", "לבודד", approvals.OFFICER, DEMO)
    assert "clock-1" in [e.event_id for e in month_events("2026-11")]
    assert approvals.last_decision("F-clock-1").decided_on == DEMO


def test_live_mode_uses_the_real_date(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "live")
    approvals.submit_finding(FINDING, None)
    assert approvals.waiting()[""][0].submitted_on == date.today()
