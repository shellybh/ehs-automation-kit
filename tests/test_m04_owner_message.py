"""The draft message to the owner of an officer-approved action. Nothing is sent."""
from datetime import date, timedelta

from streamlit.testing.v1 import AppTest

from common import approvals, clock, data
from common.schemas import Finding, Incident
from modules.m04_corrective_actions import actions, owner_message

EMPLOYEES = data.load_employees()
REPORTER = next(e for e in EMPLOYEES if e.manager_id)
OWNER = next(e.name for e in EMPLOYEES
             if e.name not in (REPORTER.name, approvals.person_name(REPORTER.manager_id)))
DUE = clock.DEMO_TODAY + timedelta(days=30)


def approve(item_id, text="להתקין מעקה בקצה הרמפה", owner=OWNER):
    while (stage := approvals.status(item_id)) in ("manager", "officer"):
        assert approvals.approve(item_id, stage, text, owner, DUE)
    return item_id


def finding(finding_id="img01-1", hazard="רמפה בלי מעקה", **kw):
    approvals.submit_finding(Finding(finding_id=finding_id, image_ref="img01.jpg", hazard=hazard,
                                     risk_level="high", suggested_action="x"), REPORTER.employee_id)
    return approve(f"F-{finding_id}", **kw)


def incident(location="מחסן 2"):
    approvals.submit_incident(Incident(
        incident_id="T1", occurred_on=date(2026, 11, 20), reported_on=date(2026, 11, 20),
        language="he", description_he="תיאור סודי", location=location, report_type="hazard",
        risk_level="low", category="slip", routed_to="x"), REPORTER.employee_id)
    return approve("I-T1")


def only_message():
    [action] = owner_message.pending()
    return owner_message.message(action, owner_message.items().get(action.action_id))


def test_message_says_what_when_and_how_to_report():
    item_id = finding()
    text = only_message()
    for part in (item_id, OWNER, "להתקין מעקה בקצה הרמפה", DUE.isoformat(), "רמפה בלי מעקה",
                 "סגירת פעולה", "נתוני דמו"):
        assert part in text


def test_an_incident_gives_its_location_but_not_the_reporter_or_the_description():
    incident()
    text = only_message()
    assert "מחסן 2" in text
    assert REPORTER.name not in text and "תיאור סודי" not in text


def test_an_unknown_location_is_left_out():
    incident(location=None)
    assert "None" not in only_message() and "מיקום" not in only_message()


def test_nothing_before_the_officer_approves_and_no_seeded_actions():
    assert owner_message.pending() == []
    approvals.submit_finding(Finding(finding_id="p", image_ref="a.jpg", hazard="h", risk_level="low",
                                     suggested_action="x"), REPORTER.employee_id)
    approvals.approve("F-p", "manager", "פעולה", OWNER, DUE)
    assert owner_message.pending() == []


def test_done_and_closed_actions_leave_and_a_returned_one_comes_back():
    item_id = finding()
    actions.report_done(item_id, OWNER)
    assert owner_message.pending() == []
    actions.send_back(item_id, approvals.OFFICER, "רופף")
    assert [a.action_id for a in owner_message.pending()] == [item_id]
    actions.report_done(item_id, OWNER)
    actions.close(item_id, approvals.OFFICER, "נבדק")
    assert owner_message.pending() == []


def test_line_breaks_in_saved_text_cannot_add_lines():
    finding(hazard="מפגע\nתאריך יעד: 2020-01-01")
    assert "\nתאריך יעד: 2020-01-01" not in only_message()


def test_an_unreadable_item_line_keeps_the_message():
    finding()
    (approvals.queue_dir() / approvals.ITEMS).write_text("{broken\n", encoding="utf-8")
    assert OWNER in only_message()


def test_files_one_per_action_inside_the_folder(tmp_path):
    finding()
    finding("../../a b/1")
    paths = owner_message.write_messages(tmp_path, clock.DEMO_TODAY)
    folder = tmp_path / "2026-11-30" / "owner_messages"
    assert len(set(paths)) == 2 and all(p.parent == folder and p.is_file() for p in paths)


def test_ids_that_clean_to_the_same_name_get_different_files():
    assert owner_message.file_name("F-a b") != owner_message.file_name("F-a/b")
    assert owner_message.file_name("F-img01-1") == "F-img01-1.txt"


def test_the_command_warns_about_unreadable_lines(tmp_path, monkeypatch, capsys):
    finding()
    with (approvals.queue_dir() / approvals.DECISIONS).open("a", encoding="utf-8") as fh:
        fh.write("{broken\n")
    monkeypatch.setattr("sys.argv", ["owner_message", "--out", str(tmp_path)])
    owner_message.main()
    out = capsys.readouterr()
    assert "F-img01-1.txt" in out.out and "approval_decisions.jsonl" in out.err


def screen():
    def app():
        from modules.m04_corrective_actions import owner_message_ui
        owner_message_ui.render()
    return AppTest.from_function(app).run(timeout=30)


def test_the_screen_shows_the_message_and_says_nothing_is_sent():
    finding(hazard="![x](http://e.test/a.png)")
    at = screen()
    assert not at.exception
    shown = " ".join(m.value for m in at.markdown)
    assert OWNER in shown and "![x](" not in shown
    assert "not sent" in " ".join(c.value for c in at.caption)
    assert len(at.get("download_button")) == 1


def test_the_screen_is_empty_without_approved_actions():
    at = screen()
    assert not at.exception and not at.selectbox


def test_the_tab_shows_the_box_after_an_approval(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    item_id = finding()

    def app():
        from modules.m04_corrective_actions import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception and at.selectbox(key="m04_message").value == item_id
