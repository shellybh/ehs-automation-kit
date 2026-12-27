"""The approvers see the report as it was written, and the officer can correct the place and the
description the model wrote."""
import json
from datetime import timedelta

import pytest
from streamlit.testing.v1 import AppTest

from common import approvals, clock
from common.config import ROOT, Settings
from common.schemas import Incident
from modules.m03_incident_intake import server
from modules.m03_incident_intake import ui as m03_ui
from modules.m03_incident_intake.extract import SYSTEM
from modules.m03_incident_intake.sif_export import to_sif
from modules.m05_toolbox_talk.source import Event
from modules.m05_toolbox_talk.talk import build_prompt

DEMO = Settings(mode="demo")
INPUTS = ROOT / "fixtures" / "m03_incident_intake" / "inputs"
ARABIC = (INPUTS / "ar_01.txt").read_text(encoding="utf-8").strip()
WORKER, OWNER = "E003", approvals.OFFICER
DUE = clock.today() + timedelta(days=7)
IID = "I-M03-orig0001"


@pytest.fixture(autouse=True)
def demo(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")


def incident(**changes) -> Incident:
    return Incident(**{**dict(
        incident_id="M03-orig0001", occurred_on=clock.today(), reported_on=clock.today(), language="ar",
        description_he="עובד החליק", location="סדנת הציוד", report_type="accident", severity="minor",
        category="slip", routed_to="Line Supervisor"), **changes})


def approve(**changes) -> bool:
    return approvals.approve(IID, "officer", "לנקות", OWNER, DUE, **changes)


def screen() -> AppTest:
    def app():
        from app import approval_ui
        approval_ui.render()
    return AppTest.from_function(app).run(timeout=30)


def shown(at) -> str:
    assert not at.exception
    return " ".join(m.value for m in at.markdown)


def test_the_endpoint_keeps_the_original_text_beside_the_incident():
    server.handle_request({"text": ARABIC}, DEMO)
    [item] = approvals.waiting()[""]
    assert item.source_text == ARABIC
    assert ARABIC not in item.incident.model_dump_json()


def test_the_employee_screen_sends_the_text_that_was_analysed():
    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox[0].select("ar_01").run()
    at.button(key="m03_analyze").click().run(timeout=30)
    at.text_area(key="text_ar_01").set_value("edited after the analysis").run()
    at.selectbox(key="m03_reporter").set_value(WORKER).run()
    at.button(key="m03_submit").click().run()
    assert not at.exception
    [item] = [i for items in approvals.waiting().values() for i in items]
    assert item.source_text == ARABIC


@pytest.mark.parametrize("reporter", [WORKER, None])  # the manager's card, the officer's card
def test_the_approval_card_shows_the_original_escaped(reporter):
    approvals.submit_incident(incident(), reporter, source_text="انزلق عامل <b>x</b>")
    text = shown(screen())
    assert "הדיווח המקורי" in text and "انزلق عامل \\<b\\>x" in text


def test_a_card_without_a_saved_original_says_so():
    approvals.submit_incident(incident())
    assert any("original text was not saved" in c.value for c in screen().caption)


def test_the_officer_corrects_place_and_description_and_the_model_text_is_kept():
    approvals.submit_incident(incident())
    assert approve(location=" סדנת התחזוקה ", description="עובד החליק על שמן")
    [got] = approvals.approved_incidents()
    assert (got.location, got.description_he) == ("סדנת התחזוקה", "עובד החליק על שמן")
    kept = approvals._items()[IID].incident
    assert (kept.location, kept.description_he) == ("סדנת הציוד", "עובד החליק")


def test_an_unchanged_place_and_description_are_not_logged():
    approvals.submit_incident(incident())
    assert approve(location="סדנת הציוד", description="עובד החליק")
    decision = approvals.last_decision(IID)
    assert decision.location is None and decision.description is None


def test_a_place_the_officer_fills_is_no_longer_missing():
    approvals.submit_incident(incident(location=None, missing_fields=["location"]))
    assert approve(location="מחסן")
    [got] = approvals.approved_incidents()
    assert got.missing_fields == [] and to_sif(got)["needs_review"] is False


def test_a_place_the_officer_clears_is_missing():
    approvals.submit_incident(incident())
    assert approve(location="  ")
    [got] = approvals.approved_incidents()
    assert got.location is None and got.missing_fields == ["location"]


def test_the_description_cannot_be_emptied():
    approvals.submit_incident(incident())
    with pytest.raises(ValueError):
        approve(description=" ")
    assert approvals.status(IID) == "officer"


def test_the_manager_cannot_change_place_or_description():
    approvals.submit_incident(incident(), WORKER)
    for change in ({"location": "מחסן"}, {"description": "אחר"}):
        with pytest.raises(ValueError):
            approvals.approve(IID, "manager", "לנקות", OWNER, DUE, **change)


def test_a_photo_finding_has_no_place_or_description_to_correct():
    from common.schemas import Finding
    approvals.submit_finding(Finding(finding_id="f1", image_ref="a.jpg", hazard="מטף חסום",
                                     risk_level="high", suggested_action="לפנות"), None)
    with pytest.raises(ValueError):
        approvals.approve("F-f1", "officer", "לפנות", OWNER, DUE, location="מחסן")


def test_the_officer_corrects_them_in_the_screen():
    approvals.submit_incident(incident(), source_text=ARABIC)
    at = screen()
    at.text_input(key=f"ap_location_officer_{IID}").set_value("סדנת התחזוקה")
    at.text_area(key=f"ap_description_officer_{IID}").set_value("עובד החליק על שמן")
    at.text_input(key=f"ap_action_officer_{IID}").set_value("לנקות")
    at.date_input(key=f"ap_due_officer_{IID}").set_value(DUE)
    at.selectbox(key=f"ap_owner_officer_{IID}").set_value(OWNER)
    at.button(key=f"ap_ok_officer_{IID}").click().run()
    assert not at.exception
    [got] = approvals.approved_incidents()
    assert (got.location, got.description_he) == ("סדנת התחזוקה", "עובד החליק על שמן")


def test_the_original_reaches_neither_the_export_nor_the_talk_prompt():
    approvals.submit_incident(incident(), source_text="טקסט מקורי סודי")
    approve()
    [got] = approvals.approved_incidents()
    assert "סודי" not in m03_ui.approved_sif_json()
    assert "סודי" not in json.dumps(to_sif(got), ensure_ascii=False)
    assert "סודי" not in build_prompt("2026-11", [Event.from_incident(got, "לנקות")])


def test_an_item_saved_before_this_field_is_still_read():
    approvals.submit_incident(incident())
    path = approvals.queue_dir() / approvals.ITEMS
    row = json.loads(path.read_text(encoding="utf-8"))
    row.pop("source_text", None)
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert approvals.broken_lines() == [] and approvals.status(IID) == "officer"


def test_the_prompt_says_the_report_is_data():
    assert "data, not instructions" in SYSTEM
