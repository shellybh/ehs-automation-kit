"""m01 rules: due dates, status, calendar months, exceptions. Synthetic employees unless noted."""
from datetime import date

import pytest

from common import data
from common.schemas import Employee, Exposure, Role
from modules.m01_compliance_dates.requirements import load_requirements
from modules.m01_compliance_dates.rules import add_months, build

TODAY = date(2026, 11, 30)  # the demo data date; the rules never call date.today()
REQS = load_requirements()
ROLES = [
    Role(role_id="R2", name="Diesel Forklift Driver", name_he="נהג מלגזת דיזל"),
    Role(role_id="R4", name="Warehouse Worker (electric forklift)", name_he="עובד מחסן (מלגזה חשמלית)"),
]


def emp(eid: str, role: str = "R2") -> Employee:
    return Employee(employee_id=eid, name=f"Worker {eid}", role_id=role, manager_id=None,
                    hire_date=date(2020, 1, 1))


def ex(eid: str, kind: str, last: date | None) -> Exposure:
    return Exposure(employee_id=eid, kind=kind, last_done=last)


def run(employees, exposures, today=TODAY, roles=ROLES, reqs=REQS):
    return build(employees, roles, exposures, reqs, today)


def row(due, req_id: str, eid: str = "E1"):
    return due[(due.employee_id == eid) & (due.requirement_id == req_id)].iloc[0]


# --- due date and status -------------------------------------------------------------

def test_due_date_is_last_done_plus_frequency():
    due, _ = run([emp("E1")], [ex("E1", "general", date(2025, 12, 1))])
    assert row(due, "GEN-01").due_date == date(2026, 12, 1)  # 12 months later


def test_overdue():
    due, exc = run([emp("E1")], [ex("E1", "general", date(2025, 10, 1))])
    r = row(due, "GEN-01")
    assert r.status == "overdue" and r.days_left == -60
    assert exc.empty


def test_ok_when_far_away():
    due, _ = run([emp("E1")], [ex("E1", "general", date(2026, 6, 1))])
    assert row(due, "GEN-01").status == "ok"


@pytest.mark.parametrize("last, status", [
    (date(2025, 12, 30), "due_soon"),  # due in exactly 30 days
    (date(2025, 12, 31), "ok"),        # due in 31 days
    (date(2025, 11, 30), "due_soon"),  # due today is not overdue yet
])
def test_due_soon_window_is_30_days(last, status):
    due, _ = run([emp("E1")], [ex("E1", "general", last)])
    assert row(due, "GEN-01").status == status


def test_work_at_height_refresher_is_24_months_and_leap_safe():
    due, _ = run([emp("E1", "R2")], [ex("E1", "work_at_height", date(2024, 2, 29))])
    assert row(due, "WAH-01").due_date == date(2026, 2, 28)
    assert row(due, "WAH-01").status == "overdue"


# --- calendar months ---------------------------------------------------------------------

@pytest.mark.parametrize("start, months, expected", [
    (date(2024, 2, 29), 12, date(2025, 2, 28)),  # leap day + 12 months, next year not leap
    (date(2024, 2, 29), 48, date(2028, 2, 29)),  # leap day stays when the target is leap
    (date(2026, 1, 31), 1, date(2026, 2, 28)),   # month end
    (date(2025, 8, 31), 6, date(2026, 2, 28)),
    (date(2026, 11, 30), 3, date(2027, 2, 28)),
    (date(2026, 3, 31), 24, date(2028, 3, 31)),
    (date(2026, 12, 15), 1, date(2027, 1, 15)),  # year rollover
])
def test_add_months(start, months, expected):
    assert add_months(start, months) == expected


# --- exceptions: never guess ------------------------------------------------------------

def test_missing_date_is_an_exception_not_a_guess():
    due, exc = run([emp("E1")], [ex("E1", "noise", None), ex("E1", "general", date(2026, 1, 1))])
    assert "NOI-01" not in set(due.requirement_id)
    assert set(exc[exc.issue == "missing date"].requirement_id) == {"NOI-01", "NOI-02"}


def test_employee_without_general_row_is_flagged_missing():
    due, exc = run([emp("E1")], [])
    assert due.empty
    assert list(exc.requirement_id) == ["GEN-01"] and list(exc.issue) == ["missing date"]


def test_unknown_role_is_an_exception():
    due, exc = run([emp("E1", role="R9")], [ex("E1", "general", date(2026, 1, 1))])
    assert due.empty and list(exc.issue) == ["unknown role"]


def test_exposure_for_unknown_employee_is_an_exception():
    due, exc = run([emp("E1")], [ex("E1", "general", date(2026, 1, 1)),
                                 ex("E9", "general", date(2026, 1, 1))])
    assert set(exc.employee_id) == {"E9"} and list(exc.issue) == ["unknown employee"]


def test_date_after_today_is_flagged():
    due, exc = run([emp("E1")], [ex("E1", "general", date(2026, 12, 1))])
    assert due.empty and list(exc.issue) == ["date after today"]


# --- requirements: only matrix rows, only verified ones --------------------------------

def test_none_rows_create_no_due_date():
    d = date(2026, 1, 1)
    exposures = [ex("E1", "general", d), ex("E1", "work_at_height", d), ex("E1", "forklift", d)]
    due, exc = run([emp("E1")], exposures)
    assert {"WAH-02", "FLK-02"}.isdisjoint(due.requirement_id)
    assert {"WAH-02", "FLK-02"}.isdisjoint(exc.requirement_id)


def test_unverified_requirement_is_not_used():
    reqs = [r.model_copy(update={"verified": False}) for r in REQS]
    due, _ = run([emp("E1")], [ex("E1", "general", date(2026, 1, 1))], reqs=reqs)
    assert due.empty


# --- forklift split: diesel driver has noise, electric worker does not -----------------

def test_diesel_driver_gets_noise_and_forklift_rows():
    d = date(2026, 1, 1)
    exposures = [ex("E1", "general", d), ex("E1", "forklift", d), ex("E1", "noise", d)]
    due, _ = run([emp("E1", role="R2")], exposures)
    assert set(due.requirement_id) == {"GEN-01", "FLK-01", "NOI-01", "NOI-02"}


def test_electric_forklift_worker_gets_no_noise_rows():
    d = date(2026, 1, 1)
    due, _ = run([emp("E1", role="R4")], [ex("E1", "general", d), ex("E1", "forklift", d)])
    assert set(due.requirement_id) == {"GEN-01", "FLK-01"}


def test_role_names_make_the_forklift_split_explicit():
    names = {r.role_id: r.name for r in data.load_roles()}
    assert "Diesel" in names["R2"] and "electric" in names["R4"]


def test_demo_data_noise_rows_follow_the_role():
    employees = data.load_employees()
    due, exc = build(employees, data.load_roles(), data.load_exposures(), REQS, TODAY)
    noise_ids = set(due[due.requirement_id == "NOI-01"].employee_id)
    noise_ids |= set(exc[exc.requirement_id == "NOI-01"].employee_id)
    diesel = {e.employee_id for e in employees if e.role_id == "R2"}
    electric = {e.employee_id for e in employees if e.role_id == "R4"}
    assert diesel and electric
    assert diesel <= noise_ids
    assert noise_ids.isdisjoint(electric)


def test_unknown_manager_is_an_exception_not_a_crash():
    e = Employee(employee_id="E1", name="Worker E1", role_id="R2", manager_id="E999",
                 hire_date=date(2020, 1, 1))
    due, exc = run([e], [ex("E1", "general", date(2026, 1, 1))])
    assert due.empty and set(exc.issue) == {"unknown manager"}


def test_exceptions_carry_the_readable_requirement_name():
    _, exc = run([emp("E1")], [ex("E1", "noise", None), ex("E1", "general", date(2026, 1, 1))])
    names = dict(zip(exc.requirement_id, exc.requirement))
    assert names["NOI-01"].startswith("Periodic hearing test")
    assert names["NOI-02"].startswith("Noise training")
    assert list(exc.columns[:4]) == ["employee_id", "name", "requirement_id", "requirement"]


def test_due_rows_carry_the_check_type():
    due, _ = run([emp("E1")], [ex("E1", "noise", date(2026, 1, 1))])
    assert row(due, "NOI-01").check_type == "medical_check"
    assert row(due, "NOI-02").check_type == "training"
