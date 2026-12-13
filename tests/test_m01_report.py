"""m01 weekly manager e-mails, written as files (nothing is sent)."""
from datetime import date

from modules.m01_compliance_dates import report

TODAY = date(2026, 11, 30)


def test_writes_one_file_per_manager(tmp_path):
    paths = report.write_reports(tmp_path, TODAY)
    assert sorted(p.name for p in paths) == ["manager_E001.md", "manager_E002.md"]
    assert all(p.parent == tmp_path / "2026-11-30" for p in paths)


def test_email_lists_the_manager_team_overdue_items(tmp_path):
    report.write_reports(tmp_path, TODAY)
    text = (tmp_path / "2026-11-30" / "manager_E001.md").read_text(encoding="utf-8")
    employees, due, _ = report.load_results(TODAY)
    team = {e.employee_id for e in employees if e.manager_id == "E001"}
    overdue = due[(due.status == "overdue") & due.employee_id.isin(team)]
    assert not overdue.empty
    assert overdue.iloc[0]["name"] in text
    assert "Demo data" in text  # disclaimer: fictional data, not legal advice


def test_email_names_only_the_team_not_other_managers(tmp_path):
    report.write_reports(tmp_path, TODAY)
    text = (tmp_path / "2026-11-30" / "manager_E001.md").read_text(encoding="utf-8")
    employees, _, _ = report.load_results(TODAY)
    other_team = [e.name for e in employees if e.manager_id == "E002"]
    assert not any(name in text for name in other_team)


def test_unknown_manager_does_not_crash_the_report(tmp_path, monkeypatch):
    from common import data
    from common.schemas import Employee
    emps = data.load_employees()
    emps.append(Employee(employee_id="E998", name="Orphan", role_id=emps[0].role_id,
                         manager_id="E999", hire_date=emps[0].hire_date))
    monkeypatch.setattr(report.data, "load_employees", lambda: emps)
    paths = report.write_reports(tmp_path, date(2026, 11, 30))
    assert paths and not any("E999" in p.name for p in paths)


def _email_for(manager_id: str = "E001") -> str:
    employees, due, exc = report.load_results(TODAY)
    by_id = {e.employee_id: e for e in employees}
    team = {e.employee_id for e in employees if e.manager_id == manager_id}
    return report.manager_email(by_id[manager_id], due[due.employee_id.isin(team)],
                                exc[exc.employee_id.isin(team)], TODAY)


def _section(text: str, heading_start: str) -> list[str]:
    block = text.split(f"## {heading_start}")[1].split("\n## ")[0].split("\n---")[0]
    return [ln for ln in block.splitlines()[1:] if ln.strip()]  # [0] is the rest of the heading


EXC_COLS = ["employee_id", "name", "requirement_id", "requirement", "issue"]


def _manager():
    from common.schemas import Employee
    return Employee(employee_id="E0", name="Boss", role_id="R", manager_id=None,
                    hire_date=date(2020, 1, 1))


def _row(check_type, requirement, due, name="W", status="overdue"):
    return {"employee_id": "E1", "name": name, "role": "R", "manager_id": "E0",
            "requirement_id": "X", "requirement": requirement, "check_type": check_type,
            "last_done": due, "due_date": due, "days_left": -5, "status": status}


def _empty_exc():
    import pandas as pd
    return pd.DataFrame(columns=EXC_COLS)


def test_email_sections_are_markdown_tables_not_bullets():
    text = _email_for()
    assert "\n- " not in text
    assert "מועדי בדיקות והדרכות" in text and "תאימות" not in text and "ציות" not in text
    overdue = _section(text, "Overdue")
    assert overdue[0].startswith("| Topic") and set(overdue[1]) <= set("| -")


def test_demo_overdue_table_lists_medical_checks_before_training():
    topics = []
    for manager in ("E001", "E002"):
        rows = _section(_email_for(manager), "Overdue")[2:]
        group = [r.split("|")[1].strip() for r in rows]
        assert group == sorted(group, key=lambda t: 0 if t.startswith("Medical") else 1)
        topics += group
    assert any(t.startswith("Medical") for t in topics)
    assert any(t.startswith("Training") for t in topics)


def test_topic_then_requirement_then_due_date_order():
    import pandas as pd
    due = pd.DataFrame([_row("training", "B train", date(2026, 1, 1)),
                        _row("training", "A train", date(2026, 3, 1)),
                        _row("training", "A train", date(2026, 2, 1)),
                        _row("medical_check", "Z medical", date(2026, 5, 1))])
    rows = _section(report.manager_email(_manager(), due, _empty_exc(), TODAY), "Overdue")[2:]
    keys = [(r.split("|")[2].strip(), r.split("|")[5].strip()) for r in rows]
    assert keys == [("Z medical", "2026-05-01"), ("A train", "2026-02-01"),
                    ("A train", "2026-03-01"), ("B train", "2026-01-01")]


def test_empty_sections_show_a_short_none_line():
    import pandas as pd
    due = pd.DataFrame(columns=list(_row("training", "x", date(2026, 1, 1))))
    text = report.manager_email(_manager(), due, _empty_exc(), TODAY)
    for heading in ("Overdue", "Due within", "Missing or unclear"):
        assert _section(text, heading) == ["none / אין"]
    assert "| ---" not in text


def test_pipe_in_a_cell_is_escaped_and_exception_shows_the_name():
    import pandas as pd
    due = pd.DataFrame([_row("training", "A|B", date(2026, 1, 1), name="Li|a\nx")])
    exc = pd.DataFrame([{"employee_id": "E1", "name": "Dan", "requirement_id": "NOI-01",
                         "requirement": "Hearing test", "issue": "missing date"}])
    text = report.manager_email(_manager(), due, exc, TODAY)
    assert "A\\|B" in text and "Li\\|a x" in text
    assert _section(text, "Overdue")[2].replace("\\|", "").count("|") == 7  # 6 cells
    assert "| Dan | NOI-01 | Hearing test | missing date |" in text
