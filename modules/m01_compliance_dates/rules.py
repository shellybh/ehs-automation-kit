"""Compliance-date rules. No LLM: the legal dates must be deterministic and auditable.

employee x exposure kind -> requirement (a verified matrix row) -> due = last_done + frequency_months.
A missing or impossible date is an exception. It is never guessed.
"""
import calendar
from datetime import date

import pandas as pd

from common.schemas import Employee, Exposure, Requirement, Role

DUE_SOON_DAYS = 30
DUE_COLUMNS = ["employee_id", "name", "role", "manager_id", "requirement_id", "requirement",
               "check_type", "last_done", "due_date", "days_left", "status", "source_url"]
EXCEPTION_COLUMNS = ["employee_id", "name", "requirement_id", "requirement", "issue"]


def add_months(d: date, months: int) -> date:
    """Calendar months, day clipped to the month end: Jan 31 + 1 month = Feb 28 (29 in a leap year)."""
    index = d.month - 1 + months
    year, month = d.year + index // 12, index % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def _frame(items, model) -> pd.DataFrame:
    # explicit columns, so an empty list still gives a table with the right columns
    return pd.DataFrame([i.model_dump() for i in items], columns=list(model.model_fields))


def _issue(r, role_ids: set[str], employee_ids: set[str], today: date) -> str | None:
    if pd.isna(r.role_id):
        return "unknown employee"
    if r.role_id not in role_ids:
        return "unknown role"
    if pd.notna(r.manager_id) and r.manager_id not in employee_ids:
        return "unknown manager"
    if pd.isna(r.last_done):
        return "missing date"
    if r.last_done > today:
        return "date after today"
    return None


def build(employees: list[Employee], roles: list[Role], exposures: list[Exposure],
          requirements: list[Requirement], today: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (due, exceptions). `due` has one row per employee x requirement with a known date."""
    emp = _frame(employees, Employee)
    role_names = {r.role_id: r.name for r in roles}

    ex = _frame(exposures, Exposure)
    # everyone has periodic safety training: add a "general" row where the data has none (-> missing date)
    general = pd.DataFrame({"employee_id": emp["employee_id"], "kind": "general", "last_done": None})
    ex = pd.concat([ex, general], ignore_index=True).drop_duplicates(["employee_id", "kind"])

    req = _frame([r for r in requirements if r.verified], Requirement)  # decision 4b
    req = req.rename(columns={"name": "requirement", "kind": "check_type"})

    rows = ex.merge(req, left_on="kind", right_on="exposure_kind")  # exposure kind -> requirement
    rows = rows.merge(emp, on="employee_id", how="left")
    rows["role"] = rows.role_id.map(role_names)
    rows["issue"] = [_issue(r, set(role_names), set(emp.employee_id), today) for r in rows.itertuples()]

    exceptions = rows[rows.issue.notna()][EXCEPTION_COLUMNS]
    due = rows[rows.issue.isna()].copy()
    due["due_date"] = [add_months(d, m) for d, m in zip(due.last_done, due.frequency_months)]
    due["days_left"] = [(d - today).days for d in due.due_date]
    due["status"] = "ok"
    due.loc[due.days_left <= DUE_SOON_DAYS, "status"] = "due_soon"
    due.loc[due.days_left < 0, "status"] = "overdue"
    return due[DUE_COLUMNS], exceptions
