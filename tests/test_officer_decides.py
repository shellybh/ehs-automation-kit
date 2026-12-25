"""The safety officer always has the last word: a manager cannot end an item, a serious incident
reaches the officer at once, and the officer can correct the model's severity or risk level."""
from datetime import timedelta

import pytest
from streamlit.testing.v1 import AppTest
from test_approvals import DUE, MANAGER, OWNER_A, WORKER, finding, incident, item_of

from common import action_queue, approvals, clock
from common.action_queue import default_due_date, load_queue
from modules.m04_corrective_actions.escalation import escalate_waiting
from modules.m05_toolbox_talk.source import month_events

IID = "I-M03-t0000001"
FID = "F-img01-aaaa-01"


def submit(severity="minor", reporter=WORKER):
    approvals.submit_incident(incident(severity=severity), reporter)
    return IID


def ids(approver):
    return [i.item_id for i in approvals.waiting().get(approver, [])]


def screen(approver=""):
    def app():
        from app import approval_ui
        approval_ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    if at.selectbox(key="approval_approver").value != approver:
        at.selectbox(key="approval_approver").set_value(approver).run()
    return at


# a manager's rejection is a recommendation

def test_manager_rejection_goes_to_the_officer():
    submit()
    assert approvals.reject(IID, "manager", " כפול ") is True
    assert approvals.status(IID) == "officer" and ids("") == [IID] and ids(MANAGER) == []
    assert approvals.manager_rejection(IID) == "כפול"
    assert approvals.rejection_reason(IID) is None  # not rejected yet
    assert approvals.submit_incident(incident(), WORKER) == "already_pending"


def test_officer_can_approve_what_the_manager_rejected():
    submit()
    approvals.reject(IID, "manager", "כפול")
    assert approvals.approve(IID, "officer", "לתקן", OWNER_A, DUE) is True
    assert approvals.status(IID) == "approved"
    assert len(load_queue(action_queue.default_queue_path())) == 1


def test_officer_rejection_ends_it_with_the_officers_reason():
    submit()
    approvals.reject(IID, "manager", "כפול")
    assert approvals.reject(IID, "officer", "אותו אירוע") is True
    assert approvals.status(IID) == "rejected" and approvals.waiting() == {}
    assert approvals.rejection_reason(IID) == "אותו אירוע"


def test_a_manager_rejection_left_waiting_is_escalated():
    submit()
    approvals.reject(IID, "manager", "כפול")
    [w] = escalate_waiting(clock.today() + timedelta(days=8))
    assert (w.stage, w.escalate_to) == ("officer", "plant management")


def test_prefill_after_a_manager_rejection_uses_the_defaults():
    approvals.submit_finding(finding(), WORKER)
    before = approvals.prefill(item_of(FID))
    approvals.reject(FID, "manager", "כפול")
    assert approvals.prefill(item_of(FID)) == before


def test_officer_sees_the_managers_reason_in_the_screen():
    submit()
    approvals.reject(IID, "manager", "![x](http://e.test/a.png)")
    at = screen()
    shown = " ".join(w.value for w in at.warning)
    assert not at.exception and "Manager recommends rejecting" in shown and "![x](" not in shown


# a serious or critical incident is in front of the officer at once

@pytest.mark.parametrize("severity", ["serious", "critical"])
def test_urgent_incident_waits_at_both(severity):
    submit(severity)
    assert approvals.status(IID) == "officer" and ids("") == [IID] and ids(MANAGER) == [IID]


@pytest.mark.parametrize("severity", ["near_miss", "minor"])
def test_other_incidents_start_at_the_manager(severity):
    submit(severity)
    assert approvals.status(IID) == "manager" and ids("") == [] and ids(MANAGER) == [IID]


def test_officer_may_decide_before_the_manager():
    submit("critical")
    assert approvals.approve(IID, "officer", "לעצור את הקו", OWNER_A, DUE) is True
    assert approvals.status(IID) == "approved" and approvals.waiting() == {}
    assert approvals.approve(IID, "manager", "א", OWNER_A, DUE) is False
    assert approvals.reject(IID, "manager", "כפול") is False


def test_manager_may_still_propose_first():
    submit("serious")
    assert approvals.approve(IID, "manager", "לגדר", OWNER_A, DUE) is True
    assert ids(MANAGER) == [] and ids("") == [IID]
    assert approvals.prefill(item_of(IID)) == ("לגדר", OWNER_A, DUE)


def test_urgent_incident_is_escalated_once_to_plant_management():
    submit("critical")
    [w] = escalate_waiting(clock.today() + timedelta(days=2))
    assert (w.stage, w.escalate_to) == ("officer", "plant management")


def test_screen_counts_an_urgent_incident_once():
    submit("critical")
    at = screen()
    assert "Waiting for approval: 1" in " ".join(h.proto.body for h in at.get("html"))


# the officer can correct the level; the model's value is kept

def test_corrected_severity_is_used_and_the_original_kept():
    submit("minor")
    approvals.approve(IID, "manager", "א", OWNER_A, DUE)
    assert approvals.approve(IID, "officer", "א", OWNER_A, DUE, level="critical") is True
    [(item, decision)] = approvals.approved()
    assert item.incident.severity == "critical" and decision.level == "critical"
    assert approvals.approved_incidents()[0].severity == "critical"  # the SIF export
    assert approvals._items()[IID].incident.severity == "minor"
    [event] = [e for e in month_events(f"{clock.today():%Y-%m}") if e.event_id == "M03-t0000001"]
    assert event.level == "critical"


def test_corrected_risk_level_of_a_finding():
    approvals.submit_finding(finding(risk="low"), None)
    assert approvals.approve(FID, "officer", "א", OWNER_A, DUE, level="high") is True
    assert approvals.approved()[0][0].finding.risk_level == "high"


def test_an_unchanged_level_is_not_logged_as_a_correction():
    submit("minor", reporter=None)
    approvals.approve(IID, "officer", "א", OWNER_A, DUE, level="minor")
    assert approvals.last_decision(IID).level is None


@pytest.mark.parametrize("stage, level", [("manager", "critical"), ("officer", "high")])
def test_level_needs_the_officer_and_a_known_value(stage, level):
    submit("minor", reporter=WORKER if stage == "manager" else None)
    with pytest.raises(ValueError):
        approvals.approve(IID, stage, "א", OWNER_A, DUE, level=level)
    assert approvals.last_decision(IID) is None


def test_officer_corrects_the_level_in_the_screen():
    approvals.submit_finding(finding(risk="low"), None)
    at = screen()
    assert at.selectbox(key=f"ap_level_officer_{FID}").value == "low"
    at.selectbox(key=f"ap_level_officer_{FID}").set_value("critical").run()
    due = next(d for d in at.date_input if d.key.startswith(f"ap_due_officer_{FID}"))
    assert due.value == default_due_date("critical")  # the suggested date follows the level
    at.button(key=f"ap_ok_officer_{FID}").click().run()
    assert not at.exception and approvals.approved()[0][0].finding.risk_level == "critical"


def test_manager_has_no_level_field():
    submit()
    at = screen(MANAGER)
    assert not [s for s in at.selectbox if str(s.key).startswith("ap_level_")]


# a critical photo finding follows the same rule

def test_critical_finding_waits_at_both():
    approvals.submit_finding(finding(risk="critical"), WORKER)
    assert approvals.status(FID) == "officer" and ids("") == [FID] and ids(MANAGER) == [FID]
    assert approvals.approve(FID, "officer", "לעצור", OWNER_A, DUE) is True
    assert approvals.waiting() == {}


@pytest.mark.parametrize("risk", ["low", "medium", "high"])
def test_other_findings_start_at_the_manager(risk):
    approvals.submit_finding(finding(risk=risk), WORKER)
    assert approvals.status(FID) == "manager" and ids("") == [] and ids(MANAGER) == [FID]
