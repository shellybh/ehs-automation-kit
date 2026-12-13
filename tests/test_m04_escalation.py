from datetime import date, timedelta

import pytest

from common.schemas import CorrectiveAction
from modules.m04_corrective_actions import escalation
from modules.m04_corrective_actions.actions import load_actions

TODAY = date(2026, 11, 30)


def _ca(action_id="X1", days_overdue=1, status="open"):
    return CorrectiveAction(action_id=action_id, text="t", owner="o", source="manual",
                            due_date=TODAY - timedelta(days=days_overdue), status=status)


@pytest.mark.parametrize("days,level", [(1, 1), (7, 1), (8, 2), (30, 2), (31, 3), (400, 3)])
def test_levels_by_days_overdue(days, level):
    [e] = escalation.escalate([_ca(days_overdue=days)], TODAY)
    assert (e.level, e.days_overdue) == (level, days)


def test_due_today_future_and_closed_are_not_escalated():
    actions = [_ca(days_overdue=0), _ca(days_overdue=-5), _ca(days_overdue=90, status="closed")]
    assert escalation.escalate(actions, TODAY) == []


def test_most_overdue_first():
    got = escalation.escalate([_ca("a", 2), _ca("b", 50), _ca("c", 10)], TODAY)
    assert [e.action.action_id for e in got] == ["b", "c", "a"]


def test_report_written_with_levels_and_disclaimer(tmp_path):
    path = escalation.write_report(tmp_path, TODAY, [_ca("a", 2), _ca("b", 50)])
    text = path.read_text(encoding="utf-8")
    assert path == tmp_path / "2026-11-30" / "escalation.md"
    assert "Level 3" in text and "Level 1" in text and "- b (50 days" in text
    assert "not a substitute" in text


def test_report_with_nothing_overdue_says_so(tmp_path):
    text = escalation.write_report(tmp_path, TODAY, []).read_text(encoding="utf-8")
    assert "No overdue actions" in text


def test_missing_queue_is_empty(tmp_path):
    assert len(load_actions(tmp_path / "nope.jsonl")) == 25


def test_queue_rows_are_added_and_blank_lines_skipped(tmp_path):
    q = tmp_path / "q.jsonl"
    q.write_text(_ca("F-img01-x-01").model_dump_json() + "\n\n", encoding="utf-8")
    actions = load_actions(q)
    assert len(actions) == 26 and actions[-1].action_id == "F-img01-x-01"


def test_broken_queue_line_is_a_clear_error(tmp_path):
    q = tmp_path / "q.jsonl"
    q.write_text("{not json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        load_actions(q)
