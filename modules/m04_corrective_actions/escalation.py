"""Overdue escalation in plain Python (no LLM): overdue actions, and reports or findings left
waiting for approval. Writes a file; nothing is sent.

Usage: python -m modules.m04_corrective_actions.escalation [--today YYYY-MM-DD] [--out reports/m04]
"""
import argparse
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from common import approvals, clock
from common.schemas import CorrectiveAction
from modules.m04_corrective_actions.actions import broken_lines, done_ids, load_actions

DEFAULT_OUT = Path("reports") / "m04"
# (minimum days overdue, level, who is told). Demo policy, not a legal requirement.
LADDER = [(31, 3, "plant management"), (8, 2, "safety officer"), (1, 1, "action owner")]
# Days an item may wait for approval, by risk level or severity, counted from submission. Demo policy.
WAIT_LIMIT_DAYS = {"critical": 1, "high": 3, "serious": 3}
DEFAULT_WAIT_DAYS = 7
WAIT_TARGET = {"manager": "safety officer", "officer": "plant management"}


@dataclass
class Escalation:
    action: CorrectiveAction
    days_overdue: int
    level: int
    escalate_to: str
    done: bool = False  # reported done, not verified yet


def escalate(actions: list[CorrectiveAction], today: date,
             done: Collection[str] = ()) -> list[Escalation]:
    """Open actions whose due date has passed (due today is not overdue), most overdue first. An
    action in `done` was reported done and waits for the officer, so it goes to the officer at least."""
    out = []
    for a in actions:
        days = (today - a.due_date).days
        if a.status != "open" or days < 1:
            continue
        level, to = next((level, to) for minimum, level, to in LADDER if days >= minimum)
        is_done = a.action_id in done
        if is_done and level == 1:
            level, to = 2, "safety officer"
        out.append(Escalation(a, days, level, to, is_done))
    return sorted(out, key=lambda e: (-e.days_overdue, e.action.action_id))


@dataclass
class WaitingEscalation:
    item: approvals.Item
    stage: approvals.Stage
    days_waiting: int
    escalate_to: str


def escalate_waiting(today: date) -> list[WaitingEscalation]:
    """Items still waiting longer than their limit, longest wait first. An urgent item waits at
    both the manager and the officer; only the officer's wait is escalated."""
    out = []
    for approver, items in approvals.waiting().items():
        stage = "manager" if approver else "officer"
        for item in items:
            if approvals.status(item.item_id) != stage:
                continue
            days = approvals.days_waiting(item, today)
            if days > WAIT_LIMIT_DAYS.get(approvals.level(item), DEFAULT_WAIT_DAYS):
                out.append(WaitingEscalation(item, stage, days, WAIT_TARGET[stage]))
    return sorted(out, key=lambda w: (-w.days_waiting, w.item.item_id))


def format_report(items: list[Escalation], today: date,
                  waiting: list[WaitingEscalation] | None = None, broken: list[str] | None = None) -> str:
    lines = [f"# Overdue corrective actions {today:%Y-%m-%d}", ""]
    if broken:
        lines += [f"**Incomplete report:** saved lines that cannot be read: {', '.join(broken)}.", ""]
    if not items:
        lines += ["No overdue actions.", ""]
    for _, level, to in LADDER:
        group = [e for e in items if e.level == level]
        if group:
            lines.append(f"## Level {level}: {to}")
            lines += [f"- {e.action.action_id} ({e.days_overdue} days, due {e.action.due_date:%Y-%m-%d}, "
                      f"owner {e.action.owner}{', reported done, not verified' if e.done else ''}): "
                      f"{e.action.text}" for e in group]
            lines.append("")
    if waiting:
        lines.append("## Waiting for approval")
        lines += [f"- {w.item.item_id} ({w.days_waiting} days, {approvals.level(w.item)}, "
                  f"at the {w.stage} stage): escalate to {w.escalate_to}" for w in waiting]
        lines.append("")
    lines += ["---", "Demo data (fictional plant). A support tool for the safety officer, "
                     "not a substitute for a professional decision."]
    return "\n".join(lines) + "\n"


def write_report(out_dir: Path, today: date, actions: list[CorrectiveAction] | None = None) -> Path:
    actions = load_actions() if actions is None else actions
    path = out_dir / today.isoformat() / "escalation.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_report(escalate(actions, today, done_ids()), today, escalate_waiting(today),
                                  broken_lines()),
                    encoding="utf-8")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Write the m04 overdue escalation report.")
    ap.add_argument("--today", type=date.fromisoformat, default=clock.today(), help="YYYY-MM-DD")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder")
    args = ap.parse_args()
    print(write_report(args.out, args.today))


if __name__ == "__main__":
    main()
