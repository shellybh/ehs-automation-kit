from datetime import date, timedelta

import pytest

from common import approvals, clock
from common.schemas import CorrectiveAction, Finding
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


def test_missing_queue_is_empty():
    assert len(load_actions()) == 25


def add_to_decisions(line):
    path = approvals.queue_dir() / approvals.DECISIONS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line)


def test_approved_items_are_added_and_blank_lines_skipped():
    item_id = submit(reporter=None)
    assert approvals.approve(item_id, "officer", "replace it", approvals.OFFICER, clock.today())
    add_to_decisions("\n\n")
    actions = load_actions()
    assert len(actions) == 26 and actions[-1].action_id == item_id


def test_the_report_says_that_a_decision_line_is_broken(tmp_path):
    add_to_decisions("{not json\n")
    text = escalation.write_report(tmp_path, TODAY).read_text(encoding="utf-8")
    assert "Incomplete report" in text and "approval_decisions.jsonl line 1" in text
    assert len(load_actions()) == 25


def submit(level="high", reporter="E003", fid="img01-aaaa-01"):
    approvals.submit_finding(Finding(finding_id=fid, image_ref="img01.jpg", hazard="exposed cable",
                                     risk_level=level, suggested_action="replace it"), reporter)
    return f"F-{fid}"


def later(days):
    return clock.today() + timedelta(days=days)


@pytest.mark.parametrize("level,days,escalated", [
    ("critical", 1, False), ("critical", 2, True),
    ("high", 3, False), ("high", 4, True),
    ("low", 7, False), ("low", 8, True)])
def test_waiting_finding_is_escalated_after_its_limit(level, days, escalated):
    submit(level)
    got = escalation.escalate_waiting(later(days))
    assert [w.days_waiting for w in got] == ([days] if escalated else [])


def test_target_depends_on_the_stage():
    item_id = submit()
    [w] = escalation.escalate_waiting(later(10))
    assert (w.stage, w.escalate_to) == ("manager", "safety officer")
    approvals.approve(item_id, "manager", "a", approvals.OFFICER, later(20))
    [w] = escalation.escalate_waiting(later(10))
    assert (w.stage, w.escalate_to) == ("officer", "plant management")


def test_decided_items_are_never_escalated():
    approved, rejected = submit(reporter=None), submit(fid="img02-bbbb-01")
    approvals.approve(approved, "officer", "a", approvals.OFFICER, later(20))
    approvals.reject(rejected, "manager", "duplicate")
    approvals.reject(rejected, "officer", "duplicate")
    assert escalation.escalate_waiting(later(30)) == []


def test_oldest_wait_first_and_report_lists_them(tmp_path):
    item_id = submit("critical")
    text = escalation.write_report(tmp_path, later(5), []).read_text(encoding="utf-8")
    assert "No overdue actions" in text and "## Waiting for approval" in text
    assert item_id in text and "safety officer" in text
    assert "E003" not in text  # the reporter is not part of the report
