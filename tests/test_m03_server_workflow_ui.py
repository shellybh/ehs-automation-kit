import http.client
import json
import threading
import urllib.request
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import registry
from common import llm
from common.config import ROOT, Settings
from common.schemas import Incident
from modules.m03_incident_intake import approval, server, store, ui
from modules.m03_incident_intake.transcribe import TranscriptionError

INPUTS = ROOT / "fixtures" / "m03_incident_intake" / "inputs"
WF = ROOT / "modules" / "m03_incident_intake" / "n8n" / "workflow.json"
DEMO = Settings(mode="demo")


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    path = tmp_path / "queue" / "incidents.jsonl"
    monkeypatch.setattr(store, "default_store_path", lambda: path)  # never write to the real data/
    queue = path.with_name("actions.jsonl")
    monkeypatch.setattr(approval, "default_queue_path", lambda: queue)
    return path


def sample(name):
    return (INPUTS / f"{name}.txt").read_text(encoding="utf-8").strip()


def lines(path):
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def test_endpoint_asks_for_event_date_then_creates_incident(tmp_store):
    status, body = server.handle_request({"text": sample("he_03")}, DEMO)
    assert status == 200 and body["status"] == "incomplete"
    assert set(body) == {"status", "reason", "message"} and body["reason"] == "event_date_missing"
    assert lines(tmp_store) == []
    status, body = server.handle_request(
        {"text": sample("he_03"), "occurred_on": "2026-12-01", "reported_on": "2026-12-05"}, DEMO)
    assert status == 200 and body["status"] == "pending_approval"
    [queued] = store.list_pending()
    assert body["incident_id"] == queued.incident_id and lines(tmp_store) == []
    assert (queued.occurred_on, queued.reported_on) == (date(2026, 12, 1), date(2026, 12, 5))


def post(name="he_01"):
    status, body = server.handle_request({"text": sample(name)}, DEMO)
    assert status == 200
    return body


def test_endpoint_incident_waits_for_officer_and_is_queued_once(tmp_store):
    first, again = post(), post()
    assert first == again
    assert first["status"] == again["status"] == "pending_approval"
    assert lines(tmp_store) == []  # nothing reaches the m05 store yet
    assert [i.incident_id for i in store.list_pending()] == [first["incident_id"]]
    assert store.pending_path().parent == tmp_store.parent


def test_approve_moves_to_store_once(tmp_store):
    iid = post()["incident_id"]
    assert store.approve(iid) is True
    assert store.approve(iid) is False
    assert store.list_pending() == []
    assert Incident.model_validate_json(lines(tmp_store)[0]).incident_id == iid
    body = post()
    assert body["status"] == "already_approved"
    assert len(lines(tmp_store)) == 1 and store.list_pending() == []


def test_reject_never_reaches_store_and_stays_rejected(tmp_store):
    iid = post()["incident_id"]
    assert store.reject(iid) is True
    assert store.reject(iid) is False and store.approve(iid) is False
    assert post()["status"] == "already_rejected"
    assert store.list_pending() == [] and lines(tmp_store) == []


def test_endpoint_rejects_event_date_after_report_date(tmp_store):
    status, body = server.handle_request(
        {"text": sample("he_03"), "occurred_on": "2026-12-06", "reported_on": "2026-12-05"}, DEMO)
    assert status == 400 and "later than the report date" in body["error"]
    assert store.list_pending() == [] and lines(tmp_store) == []


def test_default_store_is_in_ignored_queue_folder(monkeypatch):
    monkeypatch.undo()
    p = store.default_store_path()
    assert p.parent == ROOT / "data" / "queue" and p.name == "m03_incidents.jsonl"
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


def test_ui_asks_for_date_then_submits(monkeypatch, tmp_store):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox[0].select("he_03").run()
    at.button(key="m03_analyze").click().run()
    assert any("date" in e.value for e in at.error)
    assert "m03_submit" not in [b.key for b in at.button]
    at.date_input(key="m03_event_date").set_value(date(2026, 12, 1)).run()
    at.button(key="m03_add_date").click().run()
    at.selectbox(key="m03_reporter").set_value("E003").run()
    at.button(key="m03_submit").click().run()
    assert not at.exception and len(store.list_pending()) == 1 and lines(tmp_store) == []


@pytest.mark.parametrize("name", ["he_01", "he_02", "ar_01", "ru_01"])
def test_response_carries_no_report_content_before_or_after_decision(name):
    first = post(name)
    iid = first["incident_id"]
    incident = store.list_pending()[0]
    store.approve(iid)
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


def test_sif_of_approved_incidents_is_downloadable_only_after_approval(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    iid = post()["incident_id"]

    def app():
        from modules.m03_incident_intake import ui
        ui.render_approval()

    def labels(at):
        return [d.proto.label for d in at.get("download_button")]

    at = AppTest.from_function(app).run(timeout=30)
    assert not [x for x in labels(at) if "approved" in x]
    assert json.loads(ui.approved_sif_json())["incidents"] == []
    at.text_input(key=f"m03_action_{iid}").set_value("פעולה")
    at.date_input(key=f"m03_due_{iid}").set_value(date(2026, 12, 20))
    at.button(key=f"m03_ok_{iid}").click().run()
    assert "Download SIF JSON of approved incidents (1)" in labels(at)
    doc = json.loads(ui.approved_sif_json())
    assert doc["schema"] == "ehs-kit.incident.v1" and doc["count"] == 1
    assert doc["incidents"][0]["incident_id"] == iid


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


def test_rejected_incident_cannot_be_submitted_from_the_tab(monkeypatch, tmp_store):
    monkeypatch.setenv("EHS_MODE", "demo")
    iid = post()["incident_id"]
    store.reject(iid)

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.selectbox[0].select("he_01").run()
    at.button(key="m03_analyze").click().run()
    at.selectbox(key="m03_reporter").set_value("E003").run()
    at.button(key="m03_submit").click().run()
    assert not at.exception and lines(tmp_store) == [] and store.list_pending() == []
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
