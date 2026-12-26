import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from common import data
from common.schemas import CorrectiveAction, Employee, Exposure, Incident, Role
from modules.m01_compliance_dates import rules
from modules.m01_compliance_dates.requirements import load_requirements

ROOT = Path(__file__).resolve().parents[1]


def test_counts():
    assert len(data.load_roles()) == 7
    assert 38 <= len(data.load_employees()) <= 42
    assert len(data.load_incidents()) == 30
    assert len(data.load_corrective_actions()) == 25
    assert data.load_exposures()


def test_types_and_references():
    roles = {r.role_id for r in data.load_roles()}
    emps = data.load_employees()
    ids = {e.employee_id for e in emps}
    assert all(isinstance(e, Employee) and e.role_id in roles for e in emps)
    assert all(isinstance(r, Role) for r in data.load_roles())
    assert all(isinstance(x, Exposure) and x.employee_id in ids for x in data.load_exposures())
    assert all(isinstance(i, Incident) for i in data.load_incidents())
    acts = data.load_corrective_actions()
    assert all(isinstance(a, CorrectiveAction) for a in acts)
    assert {a.source for a in acts} <= {"incident", "finding", "manual"}


def test_incidents_have_report_date_not_before_event():
    assert all(i.reported_on >= i.occurred_on for i in data.load_incidents())


def test_incident_routing_uses_real_role_names():
    roles = {r.name for r in data.load_roles()}
    assert {i.routed_to for i in data.load_incidents()} <= roles


def test_incident_missing_time_uses_the_m03_field_name():
    flags = {f for i in data.load_incidents() for f in i.missing_fields}
    assert "occurred_time" in flags and flags <= {"location", "occurred_time"}


def test_struck_by_object_goes_to_safety_coordinator():
    routed = {i.routed_to for i in data.load_incidents() if i.category == "struck_by_object"}
    assert routed == {"Safety Coordinator"}


def test_warehouse_manager_role_exists_with_no_employees():
    role = next(r for r in data.load_roles() if r.role_id == "R7")
    assert (role.name, role.name_he) == ("Warehouse Manager", "מנהל מחסן")
    assert not [e for e in data.load_employees() if e.role_id == "R7"]


def test_generator_is_reproducible(tmp_path):
    snapshots = []
    for _ in range(2):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_data.py"),
                        "--out", str(tmp_path)], check=True)
        snapshots.append({p.name: p.read_bytes() for p in tmp_path.iterdir()})
    assert snapshots[0] == snapshots[1]
    committed = {p.name: p.read_bytes() for p in (ROOT / "data").iterdir()
                 if p.suffix in {".csv", ".json"}}
    assert committed == snapshots[0]


def test_the_plant_looks_like_a_plant_that_is_mostly_on_time():
    """A few late checks and a few due soon. Before 2026-12-25, 70 of the 117 rows were overdue."""
    due, _ = rules.build(data.load_employees(), data.load_roles(), data.load_exposures(),
                         load_requirements(), date(2026, 11, 30))
    counts = due.status.value_counts()
    assert 10 <= counts["overdue"] <= 15 and 3 <= counts["due_soon"] <= 12
    assert set(due[due.status == "overdue"].manager_id.dropna()) == {"E001", "E002"}


def test_no_check_is_older_than_the_employment():
    hired = {e.employee_id: e.hire_date for e in data.load_employees()}
    assert all(x.last_done is None or x.last_done >= hired[x.employee_id]
               for x in data.load_exposures())


def test_near_misses_and_hazards_are_reported_more_than_accidents():
    """The mix of a plant with a reporting culture."""
    incidents = data.load_incidents()
    assert Counter(i.report_type for i in incidents) == {"near_miss": 9, "hazard": 12, "accident": 9}
    assert Counter(i.severity for i in incidents if i.severity) == {"minor": 7, "serious": 2}


def test_levels_set_by_the_human_reviewer():
    """Reviewed on 2026-12-26: type and level per kind of event."""
    got = {(i.category, i.report_type, i.level) for i in data.load_incidents()}
    assert {("machine_guarding", "hazard", "critical"), ("electrical", "hazard", "critical"),
            ("slip", "hazard", "low"), ("struck_by_object", "accident", "serious")} <= got
    assert not {("machine_guarding", "hazard", "high"), ("electrical", "near_miss", "medium")} & got


def test_the_demo_talk_counts_match_the_incidents():
    month = Counter(i.report_type for i in data.load_incidents() if f"{i.occurred_on:%Y-%m}" == "2026-11")
    assert month == {"near_miss": 4, "hazard": 3, "accident": 1}
    talk = (ROOT / "fixtures/m05_toolbox_talk/2026-11.json").read_text(encoding="utf-8")
    assert "ארבעה מקרים של כמעט תאונה, שלושה מפגעים ותאונה קלה אחת" in talk


def test_one_event_type_does_not_fill_the_log():
    counts = Counter(i.description_he for i in data.load_incidents())
    assert max(counts.values()) <= 4 and len(counts) >= 14


# what an incident's corrective action can be about
ACTION_WORDS = {
    "slip": ("רטובה", "החלקה"), "fall_from_height": ("סולם", "בגובה"), "ergonomic": ("רוטציה",),
    "forklift": ("מלגזה", "מראה", "המלגזות"), "noise_exposure": ("האקוסטי",),
    "cut": ("כפפות", "להב"), "machine_guarding": ("הנעילה", "המגנים"),
    "struck_by_object": ("עומס",), "electrical": ("כבל",)}


def test_an_action_fits_its_incident_and_is_due_after_it():
    incidents = {i.incident_id: i for i in data.load_incidents()}
    linked = [a for a in data.load_corrective_actions() if a.source == "incident"]
    assert linked
    for a in linked:
        i = incidents[a.source_ref]
        assert any(w in a.text for w in ACTION_WORDS[i.category]), (a.text, i.description_he)
        assert i.occurred_on < a.due_date
