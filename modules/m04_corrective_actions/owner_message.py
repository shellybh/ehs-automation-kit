"""Draft messages to the people assigned to officer-approved actions (the owners), in plain Python
(no LLM). Nothing is sent: a message is built from the saved decision, shown in the tab, and written
as a file on request.

Usage: python -m modules.m04_corrective_actions.owner_message [--today YYYY-MM-DD] [--out reports/m04]
One file per action: <out>/<today>/owner_messages/<action id>.txt
"""
import argparse
import hashlib
import re
import sys
from datetime import date
from pathlib import Path

from common import approvals, clock
from common.schemas import CorrectiveAction
from modules.m04_corrective_actions.actions import broken_lines, states
from modules.m04_corrective_actions.escalation import DEFAULT_OUT


def pending() -> list[CorrectiveAction]:
    """Officer-approved actions that their owner still has to do: not reported done, not closed."""
    handled = {i for i, e in states().items() if e.kind in ("done", "closed")}
    return [a for a in approvals.approved_actions() if a.action_id not in handled]


def items() -> dict[str, approvals.Item]:
    """The approved items by id. An item whose saved line is unreadable is missing."""
    return {item.item_id: item for item, _ in approvals.approved()}


def message(action: CorrectiveAction, item: approvals.Item | None) -> str:
    """The background is the photo finding's hazard or the incident's location. The reporter and the
    incident description are left out on purpose."""
    background = None
    if item and item.finding:
        background = f"המפגע: {_line(item.finding.hazard)}"
    elif item and item.incident.location:
        background = f"מיקום האירוע: {_line(item.incident.location)}"
    lines = [f"פעולה מתקנת חדשה באחריותך ({_line(action.action_id)})", "",
             f"אל: {_line(action.owner)}",
             f"מה לבצע: {_line(action.text)}",
             f"תאריך יעד: {action.due_date:%Y-%m-%d}",
             *([background] if background else []), "",
             "אחרי הביצוע: בלשונית פעולות מתקנות (Corrective actions), תחת \"סגירת פעולה\", "
             "לבחור את שמך ולדווח שהפעולה בוצעה. ממונה הבטיחות יאמת ויסגור.", "",
             "נתוני דמו (מפעל בדוי). כלי עזר לממונה הבטיחות, לא תחליף להחלטה מקצועית."]
    return "\n".join(lines) + "\n"


def _line(text: str) -> str:
    """One line: a line break in saved text must not look like another field."""
    return " ".join(text.split())


def file_name(action_id: str) -> str:
    """Ids can hold text from a photo's file name. A cleaned id gets a hash, so two never collide."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", action_id)
    if safe != action_id:
        safe += "_" + hashlib.sha256(action_id.encode()).hexdigest()[:8]
    return f"{safe}.txt"


def write_messages(out_dir: Path, today: date) -> list[Path]:
    folder = out_dir / today.isoformat() / "owner_messages"
    folder.mkdir(parents=True, exist_ok=True)
    by_id, paths = items(), []
    for action in pending():
        path = folder / file_name(action.action_id)
        path.write_text(message(action, by_id.get(action.action_id)), encoding="utf-8")
        paths.append(path)
    return paths


def main() -> None:
    ap = argparse.ArgumentParser(description="Write the draft messages to action owners as files.")
    ap.add_argument("--today", type=date.fromisoformat, default=clock.today(), help="YYYY-MM-DD")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder")
    args = ap.parse_args()
    if broken := broken_lines():
        print(f"Messages may be missing. Saved lines that cannot be read: {', '.join(broken)}",
              file=sys.stderr)
    paths = write_messages(args.out, args.today)
    for path in paths:
        print(path)
    if not paths:
        print("No approved actions are waiting for their owner.")


if __name__ == "__main__":
    main()
