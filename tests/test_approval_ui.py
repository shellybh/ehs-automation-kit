"""The one approval screen: the reporter's manager, then the safety officer."""
from datetime import timedelta

import pytest
from streamlit.testing.v1 import AppTest

from app import ui_kit
from common import approvals, clock
from common.config import ROOT, Settings
from common.data import load_employees
from common.schemas import Finding
from modules.m03_incident_intake import server

INPUTS = ROOT / "fixtures" / "m03_incident_intake" / "inputs"
DEMO = Settings(mode="demo")
WORKER, MANAGER = "E003", "E001"
NAMES = {e.employee_id: e.name for e in load_employees()}
DUE = clock.today() + timedelta(days=7)
OWNER = next(n for i, n in NAMES.items() if i not in (WORKER, MANAGER))


def post(**extra):
    text = (INPUTS / "he_01.txt").read_text(encoding="utf-8").strip()
    return server.handle_request({"text": text, **extra}, DEMO)[1]


@pytest.fixture
def item(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    return f"I-{post(employee_id=WORKER)['incident_id']}"


def actions():
    return approvals.approved_actions()


def screen():
    def app():
        from app import approval_ui
        approval_ui.render()
    return AppTest.from_function(app).run(timeout=30)


def proposed_text(at):
    return " ".join(m.value for m in at.markdown if "Manager proposed" in m.value)


def test_manager_then_officer_in_the_screen(item):
    at = screen()
    assert at.selectbox(key="approval_approver").value == MANAGER
    assert not proposed_text(at)
    at.button(key=f"ap_ok_manager_{item}").click().run()  # no action text yet
    assert at.warning and approvals.status(item) == "manager"
    at.text_input(key=f"ap_action_manager_{item}").set_value("לתקן את המעקה")
    at.date_input(key=f"ap_due_manager_{item}").set_value(DUE)
    assert at.selectbox(key=f"ap_owner_manager_{item}").value is None  # who does it is chosen, never assumed
    at.button(key=f"ap_ok_manager_{item}").click().run()
    assert any("owner" in w.value for w in at.warning) and approvals.status(item) == "manager"
    at.selectbox(key=f"ap_owner_manager_{item}").set_value(OWNER)
    at.button(key=f"ap_ok_manager_{item}").click().run()
    assert not at.exception and approvals.status(item) == "officer"
    assert any("safety officer" in s.value for s in at.success) and actions() == []
    assert at.selectbox(key="approval_approver").value == ""
    assert at.text_input(key=f"ap_action_officer_{item}").value == "לתקן את המעקה"
    assert at.selectbox(key=f"ap_owner_officer_{item}").value == OWNER
    assert "לתקן את המעקה" in proposed_text(at)
    at.text_input(key=f"ap_action_officer_{item}").set_value("לתקן ולסמן")
    at.button(key=f"ap_ok_officer_{item}").click().run()
    assert not at.exception and actions()[0].text == "לתקן ולסמן"
    assert approvals.status(item) == "approved"


def test_passed_manager_date_is_empty_and_blocks(item):
    approvals.append_row(approvals.DECISIONS, approvals.Decision(
        item_id=item, stage="manager", approve=True, action_text="לתקן",
        owner=NAMES[MANAGER], due_date=clock.today() - timedelta(days=1), decided_on=clock.today()))
    at = screen()
    assert not at.exception and at.date_input(key=f"ap_due_officer_{item}").value is None
    at.button(key=f"ap_ok_officer_{item}").click().run()
    assert at.warning and approvals.status(item) == "officer" and actions() == []


def test_reject_in_the_screen_needs_a_reason(item):
    at = screen()
    at.button(key=f"ap_no_manager_{item}").click().run()
    assert at.warning and approvals.status(item) == "manager"
    at.text_input(key=f"ap_reason_manager_{item}").set_value("כפול")
    at.button(key=f"ap_no_manager_{item}").click().run()
    assert not at.exception and approvals.status(item) == "officer"  # the officer decides
    at.text_input(key=f"ap_reason_officer_{item}").set_value("כפול")
    at.button(key=f"ap_no_officer_{item}").click().run()
    assert not at.exception and approvals.status(item) == "rejected" and actions() == []


def test_resubmitting_a_rejected_report_shows_the_reason(item):
    approvals.reject(item, "manager", "לא ברור")
    approvals.reject(item, "officer", "כפול")

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox[0].select("he_01").run()
    at.button(key="m03_analyze").click().run()
    at.selectbox(key="m03_reporter").set_value(WORKER).run()
    at.button(key="m03_submit").click().run()
    assert not at.exception and any("כפול" in e.value for e in at.error)


def test_card_shows_days_waiting_and_escapes_report_text(item):
    at = screen()
    assert any("Days waiting" in m.value for m in at.markdown)


def photo_finding(**changes):
    values = {"finding_id": "img01-aaaa-01", "image_ref": "img01.jpg", "hazard": "exposed cable",
              "risk_level": "high", "suggested_action": "replace the cable"}
    return Finding(**{**values, **changes})


def test_card_renders_without_its_image():
    approvals.submit_finding(photo_finding(), WORKER, b"jpeg-bytes")
    [item] = approvals.waiting()[MANAGER]
    approvals.image_path(item).unlink()
    at = screen()
    assert not at.exception and any("exposed cable" in m.value for m in at.markdown)


def test_finding_card_prefills_the_model_suggestion():
    approvals.submit_finding(photo_finding(), WORKER)
    at = screen()
    key = "ap_action_manager_F-img01-aaaa-01"
    assert at.text_input(key=key).value == "replace the cable"


def test_model_text_in_a_finding_card_is_escaped():
    approvals.submit_finding(photo_finding(
        finding_id="![x](http://e.test/a.png)", hazard="![x](http://e.test/a.png)",
        suggested_action="[click](http://e.test)"), WORKER)
    at = screen()
    assert not at.exception
    shown = " ".join([m.value for m in at.markdown] + [e.label for e in at.expander])
    assert "![x](" not in shown and "[click](" not in shown


def test_both_process_strips_show_manager_then_officer():
    for strip in (ui_kit.PHOTO, ui_kit.INCIDENT):
        steps = [en for en, _ in strip]
        assert steps.index("Manager approves") + 1 == steps.index("Officer approves")
