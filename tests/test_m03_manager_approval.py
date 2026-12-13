"""An incident waits for the reporter's direct manager; approving it opens a corrective action."""
from datetime import date, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from common.config import ROOT, Settings
from common.data import load_employees
from modules.m03_incident_intake import approval, server, store
from modules.m04_corrective_actions.actions import load_queue
from modules.m05_toolbox_talk.privacy import scrub

INPUTS = ROOT / "fixtures" / "m03_incident_intake" / "inputs"
DEMO = Settings(mode="demo")
WORKER, MANAGER, TOP = "E003", "E001", "E001"  # E003 reports to E001; E001 has no manager
NAMES = {e.employee_id: e.name for e in load_employees()}
DUE = date.today() + timedelta(days=7)  # a fixed date would expire


@pytest.fixture(autouse=True)
def tmp_files(tmp_path, monkeypatch):
    queue = tmp_path / "queue" / "actions.jsonl"
    monkeypatch.setattr(store, "default_store_path", lambda: tmp_path / "queue" / "incidents.jsonl")
    monkeypatch.setattr(approval, "default_queue_path", lambda: queue)
    monkeypatch.setenv("EHS_MODE", "demo")
    return queue


def post(**extra):
    text = (INPUTS / "he_01.txt").read_text(encoding="utf-8").strip()
    return server.handle_request({"text": text, **extra}, DEMO)


def test_approver_is_the_direct_manager_or_the_officer():
    iid = post(employee_id=WORKER)[1]["incident_id"]
    assert store.reporter_of(iid) == WORKER
    assert approval.approver_id(iid) == MANAGER


@pytest.mark.parametrize("extra", [{}, {"employee_id": TOP}])
def test_no_manager_goes_to_the_officer(extra):
    iid = post(**extra)[1]["incident_id"]
    assert approval.approver_id(iid) is None
    assert approval.owner_name(None) == approval.OFFICER


def test_unknown_employee_is_400_and_nothing_is_queued():
    status, body = post(employee_id="E999")
    assert status == 400 and "employee_id" in body["error"]
    assert store.list_pending() == []


def test_approval_opens_a_corrective_action_on_the_manager(tmp_files):
    iid = post(employee_id=WORKER)[1]["incident_id"]
    assert approval.approve(iid, "  לתקן את המעקה  ", DUE) is True
    [action] = load_queue(tmp_files)
    assert (action.owner, action.text, action.due_date) == (
        NAMES[MANAGER], "לתקן את המעקה", DUE)
    assert (action.source, action.source_ref, action.action_id) == ("incident", iid, f"I-{iid}")
    assert [i.incident_id for i in store.list_approved()] == [iid]
    assert approval.approve(iid, "שוב", DUE) is False
    assert len(load_queue(tmp_files)) == 1


def test_approval_needs_an_action_text(tmp_files):
    iid = post(employee_id=WORKER)[1]["incident_id"]
    with pytest.raises(ValueError):
        approval.approve(iid, "   ", DUE)
    assert store.list_approved() == [] and load_queue(tmp_files) == []


def test_approval_rejects_a_past_due_date(tmp_files):
    iid = post(employee_id=WORKER)[1]["incident_id"]
    with pytest.raises(ValueError):
        approval.approve(iid, "לתקן את המעקה", date.today() - timedelta(days=1))
    assert store.list_approved() == [] and load_queue(tmp_files) == []


def test_reporter_is_not_part_of_the_incident_record():
    post(employee_id=WORKER)
    [incident] = store.list_pending()
    raw = incident.model_dump_json()
    assert WORKER not in raw and NAMES[WORKER] not in raw
    assert NAMES[WORKER] not in scrub(NAMES[WORKER])


def submit_tab(reporter):
    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.button(key="m03_analyze").click().run()
    if reporter:
        at.selectbox(key="m03_reporter").set_value(reporter).run()
    return at.button(key="m03_submit").click().run()


def test_employee_submit_only_queues_and_shows_no_approval():
    at = submit_tab(WORKER)
    assert not at.exception
    assert len(store.list_pending()) == 1 and store.list_approved() == []
    assert any(NAMES[MANAGER] in s.value for s in at.success)
    assert not [b for b in at.button if b.key.startswith("m03_ok_")]
    assert not list(at.get("download_button"))


def test_employee_submit_needs_the_reporter():
    at = submit_tab(None)
    assert not at.exception and store.list_pending() == []
    assert at.warning


def approval_tab():
    def app():
        from modules.m03_incident_intake import ui
        ui.render_approval()
    return AppTest.from_function(app).run(timeout=30)


def test_manager_approves_in_the_tab(tmp_files):
    iid = post(employee_id=WORKER)[1]["incident_id"]
    at = approval_tab()
    assert at.selectbox(key="m03_approver").value == MANAGER
    at.button(key=f"m03_ok_{iid}").click().run()  # no action text yet
    assert at.warning and store.list_approved() == []
    at.text_input(key=f"m03_action_{iid}").set_value("לתקן את המעקה")
    at.date_input(key=f"m03_due_{iid}").set_value(DUE)
    at.button(key=f"m03_ok_{iid}").click().run()
    assert not at.exception and len(store.list_approved()) == 1
    assert load_queue(tmp_files)[0].owner == NAMES[MANAGER]
    assert [d.proto.label for d in at.get("download_button")] == [
        "Download SIF JSON of approved incidents (1)"]


def test_manager_rejects_in_the_tab(tmp_files):
    iid = post(employee_id=WORKER)[1]["incident_id"]
    at = approval_tab()
    at.button(key=f"m03_no_{iid}").click().run()
    assert not at.exception and store.list_pending() == [] and store.list_approved() == []
    assert store.is_rejected(iid) and load_queue(tmp_files) == []
