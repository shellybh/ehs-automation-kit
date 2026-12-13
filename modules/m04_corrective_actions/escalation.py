"""Overdue escalation in plain Python (no LLM). Writes a file; nothing is sent.

Usage: python -m modules.m04_corrective_actions.escalation [--today YYYY-MM-DD] [--out reports/m04]
"""
import argparse
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from common.schemas import CorrectiveAction
from modules.m04_corrective_actions.actions import load_actions

DEFAULT_OUT = Path("reports") / "m04"
# (minimum days overdue, level, who is told). Demo policy, not a legal requirement.
LADDER = [(31, 3, "plant management"), (8, 2, "safety officer"), (1, 1, "action owner")]


@dataclass
class Escalation:
    action: CorrectiveAction
    days_overdue: int
    level: int
    escalate_to: str


def escalate(actions: list[CorrectiveAction], today: date) -> list[Escalation]:
    """Open actions whose due date has passed (due today is not overdue), most overdue first."""
    out = []
    for a in actions:
        days = (today - a.due_date).days
        if a.status != "open" or days < 1:
            continue
        level, to = next((level, to) for minimum, level, to in LADDER if days >= minimum)
        out.append(Escalation(a, days, level, to))
    return sorted(out, key=lambda e: (-e.days_overdue, e.action.action_id))


def format_report(items: list[Escalation], today: date) -> str:
    lines = [f"# Overdue corrective actions {today:%Y-%m-%d}", ""]
    if not items:
        lines += ["No overdue actions.", ""]
    for _, level, to in LADDER:
        group = [e for e in items if e.level == level]
        if group:
            lines.append(f"## Level {level}: {to}")
            lines += [f"- {e.action.action_id} ({e.days_overdue} days, due {e.action.due_date:%Y-%m-%d}, "
                      f"owner {e.action.owner}): {e.action.text}" for e in group]
            lines.append("")
    lines += ["---", "Demo data (fictional plant). A support tool for the safety officer, "
                     "not a substitute for a professional decision."]
    return "\n".join(lines) + "\n"


def write_report(out_dir: Path, today: date, actions: list[CorrectiveAction] | None = None) -> Path:
    actions = load_actions() if actions is None else actions
    path = out_dir / today.isoformat() / "escalation.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_report(escalate(actions, today), today), encoding="utf-8")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Write the m04 overdue escalation report.")
    ap.add_argument("--today", type=date.fromisoformat, default=date.today(), help="YYYY-MM-DD")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder")
    args = ap.parse_args()
    print(write_report(args.out, args.today))


if __name__ == "__main__":
    main()
