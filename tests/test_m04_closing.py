"""Closing a corrective action: the owner or the officer reports it done; only the officer closes
it, after writing how it was verified."""
from datetime import timedelta

import pytest
from streamlit.testing.v1 import AppTest

from common import approvals, clock, data
from modules.m04_corrective_actions import actions as a
from modules.m04_corrective_actions import escalation

OPEN = next(x for x in data.load_corrective_actions() if x.status == "open")
CLOSED = next(x for x in data.load_corrective_actions() if x.status == "closed")
OFFICER = approvals.OFFICER
OTHER = next(n for n in approvals.owner_options() if n not in (OPEN.owner, OFFICER))


def loaded(action_id=OPEN.action_id):
    return next(x for x in a.load_actions() if x.action_id == action_id)


def test_owner_reports_done_and_it_stays_open_until_the_officer_closes():
    assert a.report_done(OPEN.action_id, OPEN.owner, " הותקן ") is True
    assert a.states()[OPEN.action_id].kind == "done" and loaded().status == "open"
    assert a.close(OPEN.action_id, OFFICER, " נבדק בשטח ") is True
    assert loaded().status == "closed"
    last = a.states()[OPEN.action_id]
    assert (last.kind, last.by, last.note, last.on) == ("closed", OFFICER, "נבדק בשטח", clock.today())


def test_officer_can_report_done_too():
    assert a.report_done(OPEN.action_id, OFFICER) is True


def test_only_the_owner_or_the_officer_reports_done():
    with pytest.raises(ValueError):
        a.report_done(OPEN.action_id, OTHER)
    assert a.states() == {}


@pytest.mark.parametrize("by", [OPEN.owner, OTHER])
def test_only_the_officer_closes(by):
    a.report_done(OPEN.action_id, OPEN.owner)
    with pytest.raises(ValueError):
        a.close(OPEN.action_id, by, "בדקתי")
    assert loaded().status == "open"


def test_closing_needs_how_it_was_verified():
    a.report_done(OPEN.action_id, OPEN.owner)
    with pytest.raises(ValueError):
        a.close(OPEN.action_id, OFFICER, "  ")
    assert loaded().status == "open"


def test_not_reported_done_cannot_be_closed():
    assert a.close(OPEN.action_id, OFFICER, "נבדק") is False


def test_officer_sends_it_back_with_a_reason():
    a.report_done(OPEN.action_id, OPEN.owner)
    with pytest.raises(ValueError):
        a.send_back(OPEN.action_id, OFFICER, " ")
    with pytest.raises(ValueError):
        a.send_back(OPEN.action_id, OPEN.owner, "לא")
    assert a.send_back(OPEN.action_id, OFFICER, "המגן רופף") is True
    assert a.states()[OPEN.action_id].note == "המגן רופף"
    assert a.close(OPEN.action_id, OFFICER, "נבדק") is False  # must be reported done again
    assert a.report_done(OPEN.action_id, OPEN.owner) is True


def test_nothing_changes_a_closed_or_unknown_action():
    for action_id in (CLOSED.action_id, "nope"):
        assert a.report_done(action_id, OFFICER) is False
        assert a.close(action_id, OFFICER, "נבדק") is False
    a.report_done(OPEN.action_id, OPEN.owner)
    assert a.report_done(OPEN.action_id, OPEN.owner) is False
    a.close(OPEN.action_id, OFFICER, "נבדק")
    assert a.report_done(OPEN.action_id, OFFICER) is False


def test_a_broken_event_line_is_reported_and_never_closes_an_action():
    a.report_done(OPEN.action_id, OPEN.owner)
    with (approvals.queue_dir() / a.EVENTS).open("a", encoding="utf-8") as fh:
        fh.write("{broken\n")
    assert a.broken_lines() == ["action_events.jsonl line 2"]
    assert a.done_ids() == {OPEN.action_id} and a._open_action(OPEN.action_id)


def test_closed_leaves_the_escalation_and_done_waits_for_the_officer():
    late = OPEN.due_date + timedelta(days=2)

    def row():
        return [e for e in escalation.escalate(a.load_actions(), late, a.done_ids())
                if e.action.action_id == OPEN.action_id]
    assert (row()[0].level, row()[0].escalate_to) == (1, "action owner")
    a.report_done(OPEN.action_id, OPEN.owner)
    assert (row()[0].level, row()[0].escalate_to) == (2, "safety officer")
    a.close(OPEN.action_id, OFFICER, "נבדק")
    assert row() == []


def test_report_file_says_what_waits_for_verification(tmp_path):
    a.report_done(OPEN.action_id, OPEN.owner)
    text = escalation.write_report(tmp_path, OPEN.due_date + timedelta(days=2)).read_text("utf-8")
    [line] = [x for x in text.splitlines() if x.startswith(f"- {OPEN.action_id} ")]
    assert "reported done, not verified" in line


def screen():
    def app():
        from modules.m04_corrective_actions import closing_ui
        from modules.m04_corrective_actions.actions import load_actions
        closing_ui.render(load_actions())
    return AppTest.from_function(app).run(timeout=30)


def test_owner_then_officer_in_the_screen():
    at = screen()
    at.selectbox(key="m04_actor").set_value(OPEN.owner).run()
    at.selectbox(key="m04_action").set_value(OPEN.action_id).run()
    keys = {b.key for b in at.button}
    assert f"m04_done_{OPEN.action_id}" in keys and f"m04_close_{OPEN.action_id}" not in keys
    at.button(key=f"m04_done_{OPEN.action_id}").click().run()
    assert not at.exception and at.success
    at.selectbox(key="m04_actor").set_value(OFFICER).run()
    assert at.selectbox(key="m04_action").value == OPEN.action_id  # reported done comes first
    at.button(key=f"m04_close_{OPEN.action_id}").click().run()
    assert at.warning and loaded().status == "open"  # no verification text yet
    at.text_input(key=f"m04_note_{OPEN.action_id}").set_value("נבדק בשטח")
    at.button(key=f"m04_close_{OPEN.action_id}").click().run()
    assert not at.exception and loaded().status == "closed"
    assert not any(OPEN.text in o and OPEN.action_id in o
                   for o in at.selectbox(key="m04_action").options)


def test_note_text_is_escaped_in_the_screen():
    a.report_done(OPEN.action_id, OPEN.owner, "![x](http://e.test/a.png)")
    at = screen()
    at.selectbox(key="m04_actor").set_value(OFFICER).run()
    assert not at.exception
    assert "![x](" not in " ".join(m.value for m in at.markdown)


def test_the_tab_shows_the_closed_status_after_a_check(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        from modules.m04_corrective_actions import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.button(key="m04_run").click().run(timeout=30)
    a.report_done(OPEN.action_id, OPEN.owner)
    a.close(OPEN.action_id, OFFICER, "נבדק")
    at.run(timeout=30)
    table = at.dataframe[1].value
    assert table.set_index("id").loc[OPEN.action_id, "status"].startswith("Closed")
