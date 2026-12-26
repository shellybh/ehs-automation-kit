"""Report type: an accident has a severity (what happened); a near miss and a hazard have a risk
level (what could happen)."""
from datetime import timedelta

import pytest
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

from common import approvals, clock
from common.config import ROOT, Settings
from common.schemas import Incident
from modules.m03_incident_intake import eval as m03_eval
from modules.m03_incident_intake import extract
from modules.m03_incident_intake.sif_export import SCHEMA_ID, to_sif
from modules.m04_corrective_actions.escalation import escalate_waiting
from modules.m05_toolbox_talk.source import Event
from modules.m05_toolbox_talk.talk import build_prompt

DEMO = Settings(mode="demo")
WORKER, MANAGER, OWNER = "E003", "E001", approvals.OFFICER
DUE = clock.today() + timedelta(days=7)
IID = "I-M03-t0000009"


def report(report_type="hazard", **level) -> Incident:
    return Incident(incident_id="M03-t0000009", occurred_on=clock.today(), reported_on=clock.today(),
                    language="he", description_he="מגן פתוח", category="machine_guarding",
                    routed_to="Line Supervisor", report_type=report_type,
                    **(level or {"risk_level": "high"}))


@pytest.mark.parametrize("report_type, level", [
    ("accident", {"severity": "minor"}), ("near_miss", {"risk_level": "low"}),
    ("hazard", {"risk_level": "critical"})])
def test_each_type_has_its_own_level(report_type, level):
    assert report(report_type, **level).level == next(iter(level.values()))


@pytest.mark.parametrize("report_type, level", [
    ("accident", {"risk_level": "high"}), ("near_miss", {"severity": "minor"}),
    ("hazard", {"severity": "serious", "risk_level": "high"}), ("accident", {"severity": "near_miss"})])
def test_the_wrong_level_is_refused(report_type, level):
    with pytest.raises(ValidationError):
        report(report_type, **level)


@pytest.mark.parametrize("report_type", ["near_miss", "hazard"])
def test_critical_risk_reaches_the_officer_at_once(report_type):
    approvals.submit_incident(report(report_type, risk_level="critical"), WORKER)
    assert set(approvals.waiting()) == {"", MANAGER}
    [w] = escalate_waiting(clock.today() + timedelta(days=2))
    assert w.escalate_to == "plant management"


def test_high_risk_starts_at_the_manager():
    approvals.submit_incident(report(risk_level="high"), WORKER)
    assert set(approvals.waiting()) == {MANAGER}


def officer_item(inc):
    approvals.submit_incident(inc, None)
    return approvals.waiting()[""][0]


def test_officer_corrects_the_type_and_the_original_is_kept():
    item = officer_item(report("near_miss", risk_level="low"))
    assert approvals.approve(IID, "officer", "לסגור", OWNER, DUE, level="high", report_type="hazard")
    [got] = approvals.approved_incidents()
    assert (got.report_type, got.risk_level, got.severity) == ("hazard", "high", None)
    kept = approvals._items()[IID].incident
    assert (kept.report_type, kept.risk_level) == ("near_miss", "low") and item.item_id == IID


def test_changing_to_an_accident_needs_a_severity():
    officer_item(report("near_miss", risk_level="low"))
    for level in (None, "low"):
        with pytest.raises(ValueError):
            approvals.approve(IID, "officer", "א", OWNER, DUE, level=level, report_type="accident")
    assert approvals.approve(IID, "officer", "א", OWNER, DUE, level="serious", report_type="accident")
    [got] = approvals.approved_incidents()
    assert (got.severity, got.risk_level) == ("serious", None)


def test_the_manager_cannot_change_the_type():
    approvals.submit_incident(report(), WORKER)
    with pytest.raises(ValueError):
        approvals.approve(IID, "manager", "א", OWNER, DUE, report_type="near_miss")


def test_officer_changes_the_type_in_the_screen():
    officer_item(report("near_miss", risk_level="low"))

    def app():
        from app import approval_ui
        approval_ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox(key=f"ap_type_officer_{IID}").set_value("accident").run()
    assert at.selectbox(key=f"ap_level_officer_{IID}_accident").value is None  # to be chosen
    at.selectbox(key=f"ap_level_officer_{IID}_accident").set_value("minor")
    at.text_input(key=f"ap_action_officer_{IID}").set_value("לסגור את המגן")
    at.date_input(key=f"ap_due_officer_{IID}").set_value(DUE)
    at.selectbox(key=f"ap_owner_officer_{IID}").set_value(OWNER)
    at.button(key=f"ap_ok_officer_{IID}").click().run()
    assert not at.exception and approvals.approved_incidents()[0].severity == "minor"


def draft(**changes):
    base = {"description_he": "x", "category": "electrical", "routed_to": "Line Supervisor"}
    return extract.IncidentDraft(**{**base, **changes})


def test_the_draft_keeps_only_the_level_that_fits():
    d = draft(report_type="hazard", severity="minor", risk_level="high")
    assert (d.severity, d.risk_level) == (None, "high")


def test_a_draft_without_the_level_that_fits_is_refused():
    with pytest.raises(ValidationError, match="risk_level"):
        draft(report_type="hazard", severity="minor")


def test_the_prompt_defines_the_three_types():
    prompt = extract.build_prompt("טקסט", "he")
    assert all(f"{t}:" in prompt for t in ("accident", "near_miss", "hazard"))


def test_an_exposed_wire_is_a_hazard_in_the_demo():
    text = (ROOT / "fixtures/m03_incident_intake/inputs/ru_02.txt").read_text(encoding="utf-8")
    inc = extract.extract_incident(text, settings=DEMO)
    assert (inc.report_type, inc.risk_level) == ("hazard", "high")


def test_the_eval_scores_the_type():
    r = m03_eval.run_eval(DEMO)
    assert r.type_ok == 7
    assert "Report type correct: 7/7" in m03_eval.format_report(r, "demo", True)


def test_sif_export_carries_the_type():
    rec = to_sif(report())
    assert SCHEMA_ID == "ehs-kit.incident.v2"
    assert (rec["report_type"], rec["severity"], rec["risk_level"]) == ("hazard", None, "high")


def test_the_talk_prompt_says_what_kind_of_event_it_was():
    prompt = build_prompt("2026-11", [Event.from_incident(report())])
    assert "- type: hazard; risk: high;" in prompt
    prompt = build_prompt("2026-11", [Event.from_incident(report("accident", severity="minor"))])
    assert "- type: accident; severity: minor;" in prompt
