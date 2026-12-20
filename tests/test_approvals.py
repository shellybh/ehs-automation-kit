"""The shared approval queue: the reporter's manager, then the safety officer."""
import io
import json
from datetime import date, timedelta

import pytest
from PIL import Image

from common import action_queue, approvals, clock
from common.action_queue import default_due_date, load_queue
from common.config import Settings
from common.data import load_employees
from common.schemas import Finding, Incident
from modules.m02_photo_hazards.analyze import analyze_image

WORKER, MANAGER = "E003", "E001"  # E003 reports to E001; E001 has no manager
NAMES = {e.employee_id: e.name for e in load_employees()}
DUE = clock.today() + timedelta(days=7)  # a fixed date would expire
OWNER_A, OWNER_B = NAMES["E001"], NAMES["E002"]


def incident(iid="M03-t0000001", severity="minor") -> Incident:
    return Incident(incident_id=iid, occurred_on=clock.today(), reported_on=clock.today(),
                    language="he", description_he="ניצוץ בלוח חשמל", severity=severity,
                    category="electrical", routed_to="Safety Coordinator")


def finding(fid="img01-aaaa-01", risk="high", image_ref="img01.jpg") -> Finding:
    return Finding(finding_id=fid, image_ref=image_ref, hazard="כבל חשוף", risk_level=risk,
                   suggested_action="להחליף את הכבל")


def submit_an_incident(reporter):
    approvals.submit_incident(incident(), reporter)
    return "I-M03-t0000001"


def submit_a_finding(reporter):
    approvals.submit_finding(finding(), reporter)
    return "F-img01-aaaa-01"


def actions():
    return load_queue(action_queue.default_queue_path())


def item_of(item_id):
    return next(i for items in approvals.waiting().values() for i in items if i.item_id == item_id)


@pytest.mark.parametrize("submit", [submit_an_incident, submit_a_finding])
def test_two_stages_end_with_one_action(submit):
    item_id = submit(WORKER)
    assert approvals.status(item_id) == "manager"
    assert approvals.approve(item_id, "manager", "א", OWNER_A, DUE) is True
    assert actions() == [] and approvals.approved() == []
    assert approvals.approve(item_id, "officer", "ב", OWNER_B, DUE) is True
    [a] = actions()
    assert (a.action_id, a.text, a.owner, a.due_date) == (item_id, "ב", OWNER_B, DUE)
    kind, ref = item_id.split("-", 1)
    assert (a.source, a.source_ref) == ({"I": "incident", "F": "finding"}[kind], ref)
    assert approvals.status(item_id) == "approved"
    [(item, decision)] = approvals.approved()
    assert item.item_id == item_id and decision.stage == "officer" and decision.owner == OWNER_B


def test_stale_stage_does_nothing():
    item_id = submit_an_incident(WORKER)
    approvals.approve(item_id, "manager", "א", OWNER_A, DUE)
    assert approvals.approve(item_id, "manager", "א", OWNER_A, DUE) is False
    assert approvals.reject(item_id, "manager", "כפול") is False
    assert approvals.status(item_id) == "officer" and actions() == []


@pytest.mark.parametrize("stage", ["manager", "officer"])
def test_reject_is_final_and_keeps_its_reason(stage):
    item_id = submit_an_incident(WORKER)
    if stage == "officer":
        approvals.approve(item_id, "manager", "א", OWNER_A, DUE)
    assert approvals.reject(item_id, stage, "  לא מפגע  ") is True
    assert approvals.status(item_id) == "rejected"
    assert actions() == [] and approvals.approved() == [] and approvals.approved_incidents() == []
    assert approvals.rejection_reason(item_id) == "לא מפגע"
    assert approvals.submit_incident(incident(), WORKER) == "already_rejected"
    assert approvals.approve(item_id, "officer", "א", OWNER_A, DUE) is False


def test_reject_needs_a_reason():
    item_id = submit_an_incident(WORKER)
    with pytest.raises(ValueError):
        approvals.reject(item_id, "manager", "  ")
    assert approvals.status(item_id) == "manager"
    assert approvals.rejection_reason(item_id) is None


@pytest.mark.parametrize("reporter", [None, MANAGER])
def test_no_manager_goes_to_the_officer(reporter):
    item_id = submit_an_incident(reporter)
    assert approvals.status(item_id) == "officer"
    assert list(approvals.waiting()) == [""]
    assert approvals.approve(item_id, "officer", "א", OWNER_A, DUE) is True
    assert len(actions()) == 1


@pytest.mark.parametrize("action, owner, due", [
    (" ", OWNER_A, DUE), ("א", " ", DUE), ("א", OWNER_A, None),
    ("א", OWNER_A, clock.today() - timedelta(days=1))])
def test_all_three_fields_are_required(action, owner, due):
    item_id = submit_an_incident(WORKER)
    with pytest.raises(ValueError):
        approvals.approve(item_id, "manager", action, owner, due)
    assert approvals.status(item_id) == "manager" and actions() == []


def test_owner_must_come_from_the_list():
    options = approvals.owner_options()
    assert options[-1] == approvals.OFFICER and OWNER_A in options
    item_id = submit_an_incident(WORKER)
    with pytest.raises(ValueError):
        approvals.approve(item_id, "manager", "א", "מישהו אחר", DUE)
    assert approvals.last_decision(item_id) is None


def test_resubmit_reports_the_state():
    assert approvals.submit_incident(incident(), WORKER) == "queued"
    assert approvals.submit_incident(incident(), WORKER) == "already_pending"
    approvals.approve("I-M03-t0000001", "manager", "א", OWNER_A, DUE)
    assert approvals.submit_incident(incident(), WORKER) == "already_pending"
    approvals.approve("I-M03-t0000001", "officer", "א", OWNER_A, DUE)
    assert approvals.submit_incident(incident(), WORKER) == "already_approved"
    assert [i.incident_id for i in approvals.approved_incidents()] == ["M03-t0000001"]


def test_prefill_follows_the_table():
    today = clock.today()
    assert approvals.prefill(item_of(submit_an_incident(WORKER))) == ("", NAMES[MANAGER], None)
    fid = submit_a_finding(WORKER)
    assert approvals.prefill(item_of(fid)) == (
        "להחליף את הכבל", NAMES[MANAGER], default_due_date("high", today))
    approvals.submit_finding(finding("img02-bbbb-01"), None)
    assert approvals.prefill(item_of("F-img02-bbbb-01"))[1] == approvals.OFFICER
    approvals.approve(fid, "manager", "פעולה", OWNER_B, DUE)
    assert approvals.prefill(item_of(fid)) == ("פעולה", OWNER_B, DUE)
    assert approvals.prefill(item_of(fid), DUE + timedelta(days=1)) == ("פעולה", OWNER_B, None)


def test_days_waiting_counts_from_submission():
    item_id = submit_an_incident(WORKER)
    later = clock.today() + timedelta(days=4)
    assert approvals.days_waiting(item_of(item_id), later) == 4
    approvals.approve(item_id, "manager", "א", OWNER_A, DUE)
    assert approvals.days_waiting(item_of(item_id), later) == 4


def test_level_is_severity_or_risk():
    assert approvals.level(item_of(submit_an_incident(WORKER))) == "minor"
    assert approvals.level(item_of(submit_a_finding(WORKER))) == "high"


def test_image_is_saved_by_content_hash():
    approvals.submit_finding(finding(image_ref="..\\..\\תמונה<1>.jpg"), WORKER, b"jpeg-bytes")
    [item] = approvals.waiting()[MANAGER]
    path = approvals.image_path(item)
    assert path.parent == approvals.queue_dir() / "images" and path.read_bytes() == b"jpeg-bytes"
    path.unlink()
    assert approvals.image_path(item) is None


def test_item_without_image_has_no_path():
    assert approvals.image_path(item_of(submit_a_finding(WORKER))) is None


def test_a_broken_line_is_an_error_not_skipped():
    submit_an_incident(WORKER)
    with (approvals.queue_dir() / "approval_items.jsonl").open("a", encoding="utf-8") as fh:
        fh.write("{broken\n")
    with pytest.raises(ValueError, match="approval_items.jsonl line 2"):
        approvals.waiting()


def test_default_due_date_by_risk():
    day = date(2026, 1, 1)
    assert default_due_date("critical", day) < default_due_date("low", day)


def test_same_file_name_different_images_are_both_queued(tmp_path):
    fixtures = tmp_path / "fx" / "m02_photo_hazards"
    fixtures.mkdir(parents=True)
    (fixtures / "photo.json").write_text(json.dumps({"hazards": [
        {"hazard": "h", "risk_level": "low", "suggested_action": "a"}], "unclear": []}))
    settings = Settings(mode="demo", provider="gemini", gemini_model="g", gemini_key="k",
                        fixtures_dir=tmp_path / "fx", log_path=tmp_path / "log.jsonl")

    def submit(color):
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), color).save(buf, "PNG")
        [found], _ = analyze_image(buf.getvalue(), "photo.jpg", settings=settings)
        return approvals.submit_finding(found, WORKER)

    assert [submit((1, 1, 1)), submit((200, 0, 0))] == ["queued", "queued"]
    assert submit((1, 1, 1)) == "already_pending"  # same image again
