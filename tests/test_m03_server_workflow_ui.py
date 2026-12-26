import http.client
import json
import threading
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pytest
from queue_helpers import approve_incident, pending, reject_incident
from streamlit.testing.v1 import AppTest

from app import registry
from common import approvals, clock, llm
from common.config import ROOT, Settings
from modules.m03_incident_intake import server, ui
from modules.m03_incident_intake.transcribe import TranscriptionError

INPUTS = ROOT / "fixtures" / "m03_incident_intake" / "inputs"
WF = ROOT / "modules" / "m03_incident_intake" / "n8n" / "workflow.json"
DEMO = Settings(mode="demo")


def sample(name):
    return (INPUTS / f"{name}.txt").read_text(encoding="utf-8").strip()


def test_endpoint_asks_for_event_date_then_creates_incident():
    status, body = server.handle_request({"text": sample("he_03")}, DEMO)
    assert status == 200 and body["status"] == "incomplete"
    assert set(body) == {"status", "reason", "message"} and body["reason"] == "event_date_missing"
    assert pending() == []
    status, body = server.handle_request(
        {"text": sample("he_03"), "occurred_on": "2026-11-24", "reported_on": "2026-11-28"}, DEMO)
    assert status == 200 and body["status"] == "pending_approval"
    [queued] = pending()
    assert body["incident_id"] == queued.incident_id and approvals.approved_incidents() == []
    assert (queued.occurred_on, queued.reported_on) == (date(2026, 11, 24), date(2026, 11, 28))


def post(name="he_01"):
    status, body = server.handle_request({"text": sample(name)}, DEMO)
    assert status == 200
    return body


def test_endpoint_incident_waits_for_officer_and_is_queued_once():
    first, again = post(), post()
    assert first == again
    assert first["status"] == again["status"] == "pending_approval"
    assert approvals.approved_incidents() == []  # nothing reaches m05 or the SIF export yet
    assert [i.incident_id for i in pending()] == [first["incident_id"]]
    assert list(approvals.waiting()) == [""]  # no employee id: the officer only


def test_approved_incident_is_reported_once():
    iid = post()["incident_id"]
    assert approve_incident(iid) is True
    assert approve_incident(iid) is False
    assert pending() == []
    assert [i.incident_id for i in approvals.approved_incidents()] == [iid]
    assert post()["status"] == "already_approved"
    assert len(approvals.approved_incidents()) == 1 and pending() == []


def test_reject_is_never_approved_and_stays_rejected():
    iid = post()["incident_id"]
    assert reject_incident(iid) is True
    assert reject_incident(iid) is False and approve_incident(iid) is False
    assert post()["status"] == "already_rejected"
    assert pending() == [] and approvals.approved_incidents() == []


def test_unknown_employee_is_400_and_nothing_is_queued():
    status, body = server.handle_request({"text": sample("he_01"), "employee_id": "E999"}, DEMO)
    assert status == 400 and "employee_id" in body["error"]
    assert pending() == []


def test_reporter_is_not_part_of_the_incident_record():
    server.handle_request({"text": sample("he_01"), "employee_id": "E003"}, DEMO)
    [incident] = pending()
    raw = incident.model_dump_json()
    assert "E003" not in raw and approvals.person_name("E003") not in raw


def submit_tab(reporter):
    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.button(key="m03_analyze").click().run()
    if reporter:
        at.selectbox(key="m03_reporter").set_value(reporter).run()
    return at.button(key="m03_submit").click().run()


def test_employee_submit_names_the_manager_and_shows_no_approval(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = submit_tab("E003")
    assert not at.exception and len(pending()) == 1 and approvals.approved_incidents() == []
    assert any(approvals.person_name("E001") in s.value for s in at.success)
    assert not [b for b in at.button if b.key.startswith("ap_")]
    assert not list(at.get("download_button"))


def test_employee_submit_needs_the_reporter(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = submit_tab(None)
    assert not at.exception and pending() == [] and at.warning


def test_endpoint_rejects_event_date_after_report_date():
    status, body = server.handle_request(
        {"text": sample("he_03"), "occurred_on": "2026-11-29", "reported_on": "2026-11-28"}, DEMO)
    assert status == 400 and "later than the report date" in body["error"]
    assert pending() == []


def test_queue_is_in_the_ignored_folder(monkeypatch):
    monkeypatch.undo()  # also lifts the conftest patch; nothing is written here
    assert approvals.queue_dir() == ROOT / "data" / "queue"
    assert "data/queue/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


@pytest.mark.parametrize("header", ["abc", "-5"])
def test_bad_content_length_is_400_not_crash(header):
    httpd = server.make_server(0, DEMO)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
        conn.putrequest("POST", "/incident")
        conn.putheader("Content-Length", header)
        conn.endheaders()
        assert conn.getresponse().status == 400
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_workflow_passes_the_response_through_without_reading_report_fields():
    nodes = {n["type"]: n["parameters"] for n in load_wf()["nodes"]}
    # error statuses must not stop the workflow (n8n would answer a generic 500)
    response = nodes["n8n-nodes-base.httpRequest"]["options"]["response"]["response"]
    assert response == {"fullResponse": True, "neverError": True}
    respond = nodes["n8n-nodes-base.respondToWebhook"]
    assert respond["respondWith"] == "json"
    # the endpoint's body and status, nothing added
    assert respond["responseBody"] == "={{ JSON.stringify($json.body) }}"
    assert respond["options"]["responseCode"] == "={{ $json.statusCode }}"


def test_workflow_forwards_event_date():
    assert "occurred_on" in WF.read_text(encoding="utf-8")


def test_translations_cover_every_clip_script():
    audio = ROOT / "fixtures" / "m03_incident_intake" / "audio"
    doc = (audio / "TRANSLATIONS_HE.md").read_text(encoding="utf-8")
    scripts = sorted(p.name.split(".")[0] for p in audio.glob("*.script.txt"))
    assert len(scripts) == 6 and all(f"## {s}" in doc for s in scripts)


def test_ui_asks_for_date_then_submits(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox[0].select("he_03").run()
    at.button(key="m03_analyze").click().run()
    assert any("date" in e.value for e in at.error)
    assert "m03_submit" not in [b.key for b in at.button]
    at.date_input(key="m03_event_date").set_value(date(2026, 11, 24)).run()
    at.button(key="m03_add_date").click().run()
    at.selectbox(key="m03_reporter").set_value("E003").run()
    at.button(key="m03_submit").click().run()
    assert not at.exception and len(pending()) == 1 and approvals.approved_incidents() == []


@pytest.mark.parametrize("name", ["he_01", "he_02", "ar_01", "ru_01"])
def test_response_carries_no_report_content_before_or_after_decision(name):
    first = post(name)
    iid = first["incident_id"]
    incident = pending()[0]
    approve_incident(iid)
    for body in (first, post(name)):
        assert set(body) == {"status", "incident_id", "message"}
        raw = json.dumps(body, ensure_ascii=False)
        for secret in (incident.description_he, incident.routed_to, incident.category,
                       *incident.five_why):
            assert secret not in raw


def test_extraction_error_does_not_echo_model_output(monkeypatch):
    def fail(*a, **kw):
        raise llm.LLMError("input_value='private report text'")

    monkeypatch.setattr(server, "extract_incident", fail)
    status, body = server.handle_request({"text": "x"}, DEMO)
    assert status == 502 and "private" not in body["error"]


def test_sif_of_approved_incidents_is_downloadable_only_after_both_approvals(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    status, body = server.handle_request({"text": sample("he_01"), "employee_id": "E003"}, DEMO)
    iid = body["incident_id"]

    def app():
        from app import approval_ui
        from modules.m03_incident_intake import ui
        approval_ui.render()
        ui.render_sif_export()

    def labels(at):
        return [d.proto.label for d in at.get("download_button")]

    def fill_and_approve(at, stage):
        at.text_input(key=f"ap_action_{stage}_I-{iid}").set_value("פעולה")
        at.date_input(key=f"ap_due_{stage}_I-{iid}").set_value(clock.today() + timedelta(days=7))
        at.selectbox(key=f"ap_owner_{stage}_I-{iid}").set_value(approvals.OFFICER)
        at.button(key=f"ap_ok_{stage}_I-{iid}").click().run()

    at = AppTest.from_function(app).run(timeout=30)
    assert not labels(at) and json.loads(ui.approved_sif_json())["incidents"] == []
    fill_and_approve(at, "manager")
    assert not labels(at)
    fill_and_approve(at, "officer")
    assert "Download SIF JSON of approved incidents (1)" in labels(at)
    doc = json.loads(ui.approved_sif_json())
    assert doc["schema"] == "ehs-kit.incident.v2" and doc["count"] == 1
    assert doc["incidents"][0]["incident_id"] == iid
    assert approvals.person_name("E003") not in ui.approved_sif_json()


def test_handle_request_bad_input_is_400_not_500():
    assert server.handle_request({}, DEMO)[0] == 400
    assert server.handle_request({"text": "   "}, DEMO)[0] == 400
    assert server.handle_request({"text": "x", "reported_on": "not-a-date"}, DEMO)[0] == 400
    status, body = server.handle_request({"text": "hello"}, DEMO)  # no Hebrew/Arabic/Russian
    assert status == 400 and "error" in body


def test_handle_request_llm_failure_is_502_without_details():
    status, body = server.handle_request({"text": "טקסט שאין לו פיקסצ'ר"}, DEMO)
    assert status == 502 and "error" in body


def test_http_endpoint_end_to_end_on_localhost():
    httpd = server.make_server(0, DEMO)  # port 0 = any free port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        port = httpd.server_address[1]
        assert httpd.server_address[0] == "127.0.0.1"
        text = (INPUTS / "he_01.txt").read_text(encoding="utf-8").strip()
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/incident", method="POST",
            data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert json.load(r)["status"] == "pending_approval"
    finally:
        httpd.shutdown()
        httpd.server_close()


def load_wf():
    return json.loads(WF.read_text(encoding="utf-8"))


def test_workflow_json_is_structurally_valid():
    wf = load_wf()
    assert {"name", "nodes", "connections"} <= set(wf)
    nodes = {n["name"]: n for n in wf["nodes"]}
    assert len(nodes) == len(wf["nodes"])  # unique names
    for n in wf["nodes"]:
        assert {"id", "name", "type", "typeVersion", "position", "parameters"} <= set(n)
    ids = [n["id"] for n in wf["nodes"]]
    assert len(set(ids)) == len(ids)
    for src, outs in wf["connections"].items():
        assert src in nodes
        for branch in outs["main"]:
            for link in branch:
                assert link["node"] in nodes


def test_workflow_is_webhook_to_http_request_to_local_endpoint():
    wf = load_wf()
    types = [n["type"] for n in wf["nodes"]]
    assert types[0] == "n8n-nodes-base.webhook"
    assert "n8n-nodes-base.httpRequest" in types
    hook = wf["nodes"][0]["parameters"]
    assert hook["httpMethod"] == "POST"
    http = next(n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.httpRequest")
    assert http["parameters"]["url"].startswith("http://127.0.0.1:")
    assert http["parameters"]["url"].endswith("/incident")
    # chain: webhook -> http request
    assert wf["connections"][wf["nodes"][0]["name"]]["main"][0][0]["node"] == http["name"]


def test_workflow_has_no_credentials_or_secrets():
    raw = WF.read_text(encoding="utf-8").lower()
    for bad in ("credentials", "apikey", "api_key", "authorization", "bearer"):
        assert bad not in raw


def test_m03_tab_registered_and_renders_in_demo(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    assert "Incident intake · דיווח על אירוע" in [t for t, _ in registry.discover()]

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception


def test_m03_tab_demo_flow_shows_missing_fields(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox[0].select("he_02").run()
    at.button[0].click().run()
    assert not at.exception
    assert any("location" in w.value for w in at.warning)


def test_rejected_incident_cannot_be_submitted_from_the_tab(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    _, body = server.handle_request({"text": sample("he_01"), "employee_id": "E003"}, DEMO)
    approvals.reject(f"I-{body['incident_id']}", "manager", "x")
    reject_incident(body["incident_id"])

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox[0].select("he_01").run()
    at.button(key="m03_analyze").click().run()
    at.selectbox(key="m03_reporter").set_value("E003").run()  # the same reporter
    at.button(key="m03_submit").click().run()
    assert not at.exception and pending() == [] and approvals.approved_incidents() == []
    assert any("rejected" in e.value for e in at.error)


def test_non_utf8_body_is_400():
    httpd = server.make_server(0, DEMO)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=10)
        conn.request("POST", "/incident", body='{"text": "שלום"}'.encode("cp1255"))
        assert conn.getresponse().status == 400
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_temp_audio_is_deleted_when_transcription_fails(monkeypatch):
    seen = []

    def boom(path):
        seen.append(Path(path))
        assert seen[0].read_bytes() == b"RIFF"
        raise TranscriptionError("failed")

    monkeypatch.setattr(ui, "transcribe_audio", boom)
    with pytest.raises(TranscriptionError):
        ui.transcribe_upload("a.wav", b"RIFF")
    assert seen and not seen[0].exists()
