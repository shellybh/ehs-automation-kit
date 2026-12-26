"""The same event sent twice: nothing is lost, nothing is merged, and the approver is told."""
import io
import json

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from common import approvals
from common.config import ROOT, Settings
from modules.m02_photo_hazards.analyze import analyze_image
from modules.m03_incident_intake import server
from modules.m03_incident_intake.extract import extract_incident, report_id

DEMO = Settings(mode="demo")
TEXT = (ROOT / "fixtures/m03_incident_intake/inputs/he_02.txt").read_text(encoding="utf-8").strip()
A, B = "E003", "E004"  # they report to different managers


def post(reporter):
    status, body = server.handle_request({"text": TEXT, "employee_id": reporter}, DEMO)
    assert status == 200
    return body


def items():
    return approvals._items()


# reports

def test_the_same_report_from_another_employee_reaches_that_employees_manager():
    staff = approvals.employees()
    assert staff[A].manager_id != staff[B].manager_id
    first, second = post(A), post(B)
    assert first["incident_id"] != second["incident_id"]
    assert {k: [i.reporter_id for i in v] for k, v in approvals.waiting().items()} == {
        staff[A].manager_id: [A], staff[B].manager_id: [B]}


def test_the_id_of_the_second_report_does_not_show_who_sent_it():
    post(A)
    assert B not in post(B)["incident_id"]


def test_each_employee_gets_the_status_of_their_own_report():
    ids = {who: f"I-{post(who)['incident_id']}" for who in (A, B)}
    approvals.reject(ids[B], "manager", "x")
    approvals.reject(ids[B], "officer", "אותו אירוע")
    a, b = post(A), post(B)
    assert (a["status"], f"I-{a['incident_id']}") == ("pending_approval", ids[A])
    assert (b["status"], f"I-{b['incident_id']}") == ("already_rejected", ids[B])
    assert len(items()) == 2


@pytest.mark.parametrize("same", [TEXT.rstrip("."), TEXT.replace(" ", "  ", 1), f" {TEXT}\n"])
def test_spaces_and_a_final_full_stop_do_not_make_a_new_report(same):
    day = extract_incident(TEXT, settings=DEMO).occurred_on
    assert report_id(same, day) == report_id(TEXT, day)
    assert report_id(TEXT + " עוד פרט", day) != report_id(TEXT, day)


def test_reports_of_the_same_day_and_category_are_similar():
    inc = extract_incident(TEXT, settings=DEMO)
    for iid, change in (("M03-a", {}), ("M03-b", {}), ("M03-c", {"category": "fire"})):
        approvals.submit_incident(inc.model_copy(update={"incident_id": iid, **change}), A)
    assert [i.item_id for i in approvals.similar(items()["I-M03-a"])] == ["I-M03-b"]
    assert approvals.similar(items()["I-M03-c"]) == []


# photos

@pytest.fixture
def send(tmp_path):
    folder = tmp_path / "fx" / "m02_photo_hazards"
    folder.mkdir(parents=True)
    settings = Settings(mode="demo", fixtures_dir=tmp_path / "fx")

    def _send(*hazards, colour=(1, 2, 3)):
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), colour).save(buf, "PNG")
        (folder / "p.json").write_text(json.dumps({"unclear": [], "hazards": [
            {"hazard": h, "risk_level": "high", "suggested_action": "fix"} for h in hazards]}))
        findings, _ = analyze_image(buf.getvalue(), "p.png", settings=settings)
        return approvals.submit_findings(findings, A, buf.getvalue())
    return _send


def test_the_order_of_the_findings_does_not_matter(send):
    assert send("exposed cable", "blocked exit") == ["queued", "queued"]
    assert send("blocked exit", "exposed cable") == ["already_pending", "already_pending"]


def test_the_same_hazard_twice_in_one_answer_is_one_finding(send):
    assert send("exposed cable", "Exposed cable") == ["queued"]


def test_findings_of_one_analysis_are_not_duplicates_of_each_other(send):
    send("exposed cable", "blocked exit")
    assert [approvals.similar(i) for i in items().values()] == [[], []]


def test_a_reworded_finding_of_the_same_photo_is_similar(send):
    send("exposed cable")
    assert send("a cable is exposed") == ["queued"]
    send("exposed cable", colour=(200, 0, 0))  # another photo
    old, new, other = items().values()
    assert approvals.similar(new) == [old] and approvals.similar(old) == [new]
    assert approvals.similar(other) == []


# the approval card

def screen():
    def app():
        from app import approval_ui
        approval_ui.render()
    return AppTest.from_function(app).run(timeout=30)


def test_the_card_names_the_similar_item_and_its_status(send):
    send("exposed *cable*")
    [old] = items()
    approvals.reject(old, "manager", "x")
    approvals.reject(old, "officer", "not a hazard")
    send("a cable is exposed")
    [text] = [w.value for w in screen().warning]
    assert "ייתכן שזה כפול" in text and old in text.replace("\\", "") and "נדחה" in text
    assert "exposed \\*cable\\*" in text  # model text is escaped


def test_a_card_without_a_similar_item_has_no_warning(send):
    send("exposed cable", "blocked exit")
    assert not screen().warning
