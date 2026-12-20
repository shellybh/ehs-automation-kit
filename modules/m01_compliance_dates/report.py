"""Weekly manager e-mails, written as files (nothing is sent). Demo data only.

Usage: python -m modules.m01_compliance_dates.report [--today YYYY-MM-DD] [--out reports/m01]
One file per manager: <out>/<today>/manager_<id>.md
"""
import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from common import clock, data
from common.schemas import Employee
from modules.m01_compliance_dates.requirements import load_requirements
from modules.m01_compliance_dates.rules import DUE_SOON_DAYS, build

DEFAULT_OUT = Path("reports") / "m01"


def load_results(today: date):
    """Load the demo data and apply the rules. Returns (employees, due, exceptions)."""
    employees = data.load_employees()
    due, exc = build(employees, data.load_roles(), data.load_exposures(), load_requirements(), today)
    return employees, due, exc


# Topic order in the e-mail: medical checks first, then training. The topic is the `kind` field of
# the verified matrix row (requirements.csv: medical_check / training), carried as `check_type`.
TOPIC_ORDER = {"medical_check": 0, "training": 1}
TOPIC_LABEL = {"medical_check": "Medical check / בדיקה רפואית", "training": "Training / הדרכה"}
NONE_LINE = "none / אין"


def _cell(value) -> str:
    """One table cell: a pipe or a line break in the data must not break the Markdown table."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _table(headers: list[str], rows: list[list]) -> list[str]:
    """Markdown table lines, or a short 'none' line when there are no rows."""
    if not rows:
        return [NONE_LINE]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(" --- " for _ in headers) + "|"]
    return lines + ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]


def _by_topic(frame: pd.DataFrame) -> pd.DataFrame:
    """Medical checks before training; within a topic by requirement, then by due date."""
    frame = frame.assign(_topic=frame.check_type.map(TOPIC_ORDER).fillna(len(TOPIC_ORDER)))
    return frame.sort_values(["_topic", "requirement", "due_date", "name"]).drop(columns="_topic")


def _overdue_rows(frame: pd.DataFrame) -> list[list]:
    return [[TOPIC_LABEL.get(r["check_type"], r["check_type"]), r["requirement"], r["name"],
             r["role"], f"{r['due_date']:%Y-%m-%d}", -r["days_left"]]
            for r in _by_topic(frame).to_dict("records")]


def _due_soon_rows(frame: pd.DataFrame) -> list[list]:
    return [[TOPIC_LABEL.get(r["check_type"], r["check_type"]), r["requirement"], r["name"],
             r["role"], f"{r['due_date']:%Y-%m-%d}", r["days_left"]]
            for r in _by_topic(frame).to_dict("records")]


def _exception_rows(frame: pd.DataFrame) -> list[list]:
    return [[r["name"], r["requirement_id"], r["requirement"], r["issue"]]
            for r in frame.to_dict("records")]


def manager_email(manager: Employee, due: pd.DataFrame, exc: pd.DataFrame, today: date) -> str:
    """Markdown e-mail for one manager, about that manager's team only."""
    head = ["Topic / נושא", "Requirement / דרישה", "Employee / עובד", "Role / תפקיד", "Due / תאריך יעד"]
    sections = [
        ("Overdue / באיחור",
         _table(head + ["Days overdue / ימי איחור"], _overdue_rows(due[due.status == "overdue"]))),
        (f"Due within {DUE_SOON_DAYS} days / תוך {DUE_SOON_DAYS} יום",
         _table(head + ["Days left / ימים שנותרו"], _due_soon_rows(due[due.status == "due_soon"]))),
        ("Missing or unclear dates (not guessed) / תאריכים חסרים",
         _table(["Employee / עובד", "Requirement ID", "Requirement / דרישה",
                 "Issue (check the record)"], _exception_rows(exc))),
    ]
    lines = [f"# Checks and training due {today:%Y-%m-%d} / מועדי בדיקות והדרכות {today:%Y-%m-%d}", "",
             f"To / אל: {manager.name} ({manager.employee_id})", ""]
    for title, table in sections:
        lines += [f"## {title}", "", *table, ""]
    lines += ["---", "Demo data (fictional plant). A support tool for the safety officer, "
                     "not legal advice."]
    return "\n".join(lines) + "\n"


def write_reports(out_dir: Path, today: date) -> list[Path]:
    """Write one e-mail file per manager (a manager is anyone that someone else reports to)."""
    employees, due, exc = load_results(today)
    by_id = {e.employee_id: e for e in employees}
    folder = out_dir / today.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    # an unknown manager has no one to write to: that employee is an exception row in the rules
    for manager_id in sorted({e.manager_id for e in employees if e.manager_id} & by_id.keys()):
        team = {e.employee_id for e in employees if e.manager_id == manager_id}
        text = manager_email(by_id[manager_id], due[due.employee_id.isin(team)],
                             exc[exc.employee_id.isin(team)], today)
        path = folder / f"manager_{manager_id}.md"
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


def main() -> None:
    ap = argparse.ArgumentParser(description="Write the m01 weekly manager e-mails as files.")
    ap.add_argument("--today", type=date.fromisoformat, default=clock.today(),
                    help="report date, YYYY-MM-DD (default: today)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder")
    args = ap.parse_args()
    for path in write_reports(args.out, args.today):
        print(path)


if __name__ == "__main__":
    main()
