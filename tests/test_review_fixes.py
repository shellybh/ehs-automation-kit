"""Failures found by the whole-branch review of the approval queue."""
import io
import json
from datetime import timedelta

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from common import approvals, clock, file_lock
from common.config import ROOT, Settings
from common.schemas import Incident
from modules.m02_photo_hazards.analyze import analyze_image
from modules.m03_incident_intake import server

DUE = clock.today() + timedelta(days=7)
ODD = "שורה שנייה שלישית\x0cרביעית\x85"  # pasted from Word / PDF
INPUTS = ROOT / "fixtures" / "m03_incident_intake" / "inputs"


def incident(description="x") -> Incident:
    return Incident(incident_id="M03-r0000001", occurred_on=clock.today(),
                    reported_on=clock.today(), language="he", description_he=description,
                    report_type="accident", severity="minor", category="slip", routed_to="Safety Coordinator")


def break_queue():
    path = approvals.queue_dir() / "approval_items.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"item_id": "tru\n', encoding="utf-8")


def test_unicode_line_breaks_in_text_do_not_break_the_queue():
    approvals.submit_incident(incident(ODD), "E003")
    item_id = "I-M03-r0000001"
    assert approvals.approve(item_id, "manager", ODD, approvals.OFFICER, DUE)
    assert approvals.approve(item_id, "officer", ODD, approvals.OFFICER, DUE)
    assert approvals.approved_incidents()[0].description_he == ODD
    [action] = approvals.approved_actions()
    assert action.text == ODD.strip()


def test_unicode_line_breaks_in_a_reason_do_not_break_the_queue():
    approvals.submit_incident(incident(), "E003")
    approvals.reject("I-M03-r0000001", "manager", ODD)
    assert approvals.manager_rejection("I-M03-r0000001") == ODD.strip()


def test_another_hazard_from_the_same_photo_is_a_new_item(tmp_path):
    fixtures = tmp_path / "fx" / "m02_photo_hazards"
    fixtures.mkdir(parents=True)
    settings = Settings(mode="demo", provider="gemini", gemini_model="g", gemini_key="k",
                        fixtures_dir=tmp_path / "fx", log_path=tmp_path / "log.jsonl")
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (1, 2, 3)).save(buf, "PNG")

    def found(hazard):
        (fixtures / "p.json").write_text(json.dumps({"hazards": [
            {"hazard": hazard, "risk_level": "critical", "suggested_action": "a"}],
            "unclear": []}))
        [finding], _ = analyze_image(buf.getvalue(), "p.jpg", settings=settings)
        return finding

    approvals.submit_finding(found("blocked exit"), None)
    approvals.reject(f"F-{found('blocked exit').finding_id}", "officer", "no")
    assert approvals.submit_finding(found("exposed live wire"), None) == "queued"
    assert approvals.submit_finding(found("blocked exit"), None) == "already_rejected"


def tab(module):
    def app(module):
        import importlib
        importlib.import_module(module).render()
    return AppTest.from_function(app, args=(module,)).run(timeout=60)


def messages(at):
    return " ".join(x.value for x in [*at.info, *at.success, *at.error, *at.warning])


@pytest.mark.parametrize("module", ["modules.m04_corrective_actions.ui",
                                    "modules.m05_toolbox_talk.ui"])
def test_a_broken_line_is_a_readable_error_in_the_tabs(module, monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    break_queue()
    at = tab(module)
    assert not at.exception and "approval_items.jsonl line 1" in messages(at)
    assert "YYYY-MM" not in messages(at)
    if "m04" in module:
        assert len(at.dataframe) >= 1  # the actions table is still shown


def test_a_broken_line_does_not_stop_the_endpoint():
    break_queue()
    text = (INPUTS / "he_01.txt").read_text(encoding="utf-8").strip()
    status, body = server.handle_request({"text": text}, Settings(mode="demo"))
    assert status == 200 and body["status"] == "pending_approval"


def test_a_busy_queue_is_a_short_503_from_the_endpoint(monkeypatch):
    monkeypatch.setattr(file_lock, "WAIT_SECONDS", 0.1)
    text = (INPUTS / "he_01.txt").read_text(encoding="utf-8").strip()
    with approvals.locked():
        status, body = server.handle_request({"text": text}, Settings(mode="demo"))
    assert status == 503 and body == {"error": "the approval queue is busy, send again"}
    assert approvals.waiting() == {}


def send_incident(monkeypatch):
    at = tab("modules.m03_incident_intake.ui")
    at.button(key="m03_analyze").click().run()
    at.selectbox(key="m03_reporter").set_value("E003").run()
    return at


def test_a_busy_queue_is_a_readable_error_on_submit(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = send_incident(monkeypatch)
    monkeypatch.setattr(file_lock, "WAIT_SECONDS", 0.1)
    with approvals.locked():
        at.button(key="m03_submit").click().run()
    assert not at.exception and "busy" in messages(at)


def test_resending_a_report_says_whether_it_is_waiting_or_approved(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = send_incident(monkeypatch)
    at.button(key="m03_submit").click().run()
    at.button(key="m03_submit").click().run()
    assert "waiting for approval" in messages(at)
    [item] = approvals.waiting()["E001"]
    approvals.approve(item.item_id, "manager", "a", approvals.OFFICER, DUE)
    approvals.approve(item.item_id, "officer", "a", approvals.OFFICER, DUE)
    at.button(key="m03_submit").click().run()
    assert "already approved" in messages(at)


def test_resending_a_photo_says_whether_it_is_waiting_or_approved(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = tab("modules.m02_photo_hazards.ui")
    at.button[0].click().run(timeout=60)
    at.selectbox(key="m02_reporter").set_value("E003").run()
    at.button(key="m02_submit").click().run()
    at.button(key="m02_submit").click().run()
    assert "waiting for approval" in messages(at)
    for item in approvals.waiting()["E001"]:
        approvals.approve(item.item_id, "manager", "a", approvals.OFFICER, DUE)
        approvals.approve(item.item_id, "officer", "a", approvals.OFFICER, DUE)
    at.button(key="m02_submit").click().run()
    assert "already approved" in messages(at)
