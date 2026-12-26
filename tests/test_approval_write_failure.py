"""A failed write during the officer's approval must not leave a half-done approval behind."""
from datetime import timedelta

import pytest

from common import approvals, clock
from common.schemas import Incident
from modules.m04_corrective_actions.actions import load_actions

IID = "I-M03-t0000001"
DUE = clock.today() + timedelta(days=7)


def submit() -> None:
    approvals.submit_incident(Incident(
        incident_id="M03-t0000001", occurred_on=clock.today(), reported_on=clock.today(),
        language="he", description_he="מגן פתוח", category="machine_guarding",
        routed_to="Line Supervisor", report_type="hazard", risk_level="high"))


def approve(text: str) -> bool:
    return approvals.approve(IID, "officer", text, approvals.OFFICER, DUE)


def texts() -> list[str]:
    return [a.text for a in load_actions() if a.action_id == IID]


@pytest.fixture
def failed_approval(monkeypatch):
    """The officer approved, and the decision could not be written (for example, a full disk)."""
    submit()

    def full_disk(name, row):
        raise OSError("disk full")
    with monkeypatch.context() as m:
        m.setattr(approvals, "append_row", full_disk)
        with pytest.raises(OSError):
            approve("טקסט ראשון")


def test_no_action_without_a_decision(failed_approval):
    assert approvals.status(IID) == "officer"
    assert texts() == []


def test_a_rejection_after_the_failure_leaves_no_action(failed_approval):
    assert approvals.reject(IID, "officer", "לא רלוונטי")
    assert texts() == []


def test_a_retry_keeps_the_text_the_officer_approved_last(failed_approval):
    assert approve("טקסט מתוקן")
    assert texts() == ["טקסט מתוקן"]


def test_an_approval_always_has_its_action():
    submit()
    assert approve("לסגור את המגן")
    [action] = [a for a in load_actions() if a.action_id == IID]
    assert (action.text, action.owner, action.due_date) == ("לסגור את המגן", approvals.OFFICER, DUE)
    assert (action.source, action.source_ref, action.status) == ("incident", "M03-t0000001", "open")


def test_two_officer_decisions_make_one_action():
    """The app and the endpoint are separate processes, so two decisions can be written."""
    submit()
    assert approve("ראשון")
    second = approvals.last_decision(IID).model_copy(update={"action_text": "שני"})
    approvals.append_row(approvals.DECISIONS, second)
    assert texts() == ["ראשון"] and len(approvals.approved()) == 1
