"""Generate the fictional plant in data/. Seeded: same output every run.

Usage: python scripts/generate_data.py [--out DIR]
All names come from Faker he_IL; nothing here refers to a real company or person.
"""
import argparse
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

SEED = 42
TODAY = date(2026, 11, 30)  # fixed, so the data does not drift between runs

ROLES = [  # id, English, Hebrew
    ("R1", "Machine Operator", "מפעיל מכונה"),
    ("R2", "Diesel Forklift Driver", "נהג מלגזת דיזל"),  # diesel = harmful noise (m01 rule)
    ("R3", "Maintenance Technician", "טכנאי תחזוקה"),
    ("R4", "Warehouse Worker (electric forklift)", "עובד מחסן (מלגזה חשמלית)"),  # electric = quiet
    ("R5", "Line Supervisor", "מנהל קו"),
    ("R6", "Safety Coordinator", "אחראי בטיחות"),
    ("R7", "Warehouse Manager", "מנהל מחסן"),  # routing target only: no employees
]
# which exposure kinds each role has (everyone also gets "general" = periodic safety training)
ROLE_EXPOSURES = {"R1": ["noise"], "R2": ["forklift", "noise"], "R3": ["work_at_height", "noise"],
                  "R4": ["forklift"], "R5": ["noise"], "R6": [], "R7": []}
# Roughly how long each check is valid, to make most dates current. The legal frequencies that the
# app uses are in modules/m01_compliance_dates/requirements.csv, not here.
VALID_DAYS = {"general": 365, "noise": 365, "forklift": 365, "work_at_height": 730}
LATE_SHARE = 0.12  # part of the checks that were not done in time

# category, report type, severity (accident) or risk level (the rest), location, Hebrew description,
# routed-to role, five-why draft
INCIDENT_TEMPLATES = [
    ("slip", "accident", "minor", "מחסן", "עובד החליק על רצפה רטובה ליד שער הטעינה",
     "Line Supervisor", ["הרצפה הייתה רטובה", "דליפה ממשטח", "אין בדיקת רצפה בתחילת משמרת"]),
    ("forklift", "near_miss", "high", "מעבר ראשי", "כמעט פגיעה בהולך רגל ממלגזה בצומת מעברים",
     "Safety Coordinator", ["המלגזה לא האטה", "הצומת ללא מראה", "אין הפרדה בין הולכי רגל לתנועת מלגזות"]),
    ("fall_from_height", "near_miss", "high", "קו ייצור 2",
     "עובד איבד שיווי משקל על סולם בעת החלפת נורה; לא נפל ולא נפגע",
     "Maintenance Technician", ["הסולם לא יציב", "אין נקודת עיגון", "העבודה לא תוכננה כעבודה בגובה"]),
    ("cut", "accident", "minor", "קו ייצור 1", "חתך באצבע בעת החלפת להב",
     "Line Supervisor", ["הכפפות לא הותאמו", "אין נוהל החלפת להב"]),
    ("noise_exposure", "hazard", "medium", "אולם מכונות", "מדחס רועש ללא מגן אקוסטי; עובדים התלוננו על רעש",
     "Safety Coordinator", ["המגן הוסר בתחזוקה", "לא הוחזר", "אין בדיקה לאחר תחזוקה"]),
    ("struck_by_object", "accident", "serious", "מחסן", "קרטון נפל ממדף גבוה ופגע בכתף עובד",
     "Safety Coordinator", ["המדף עמוס מדי", "אין שילוט עומס", "אין סקר מדפים תקופתי"]),
    ("machine_guarding", "hazard", "high", "קו ייצור 3", "מגן בטיחות של מכונת חיתוך נמצא פתוח בזמן עבודה",
     "Line Supervisor", ["המפעיל פתח לניקוי", "חיישן נעילה עקוף", "אין בקרה על עקיפות"]),
    ("electrical", "near_miss", "medium", "חדר חשמל", "ניצוץ בלוח חשמל בעת חיבור מכשיר; אין נפגעים",
     "Maintenance Technician", ["כבל פגום", "אין בדיקה חזותית תקופתית"]),
    ("ergonomic", "accident", "minor", "קו אריזה", "כאבי גב אצל עובד אריזה לאחר הרמות חוזרות",
     "Safety Coordinator", ["גובה השולחן לא מתאים", "אין רוטציה בין תחנות"]),
    ("fire", "hazard", "medium", "מחסן", "פסולת קרטון נערמה ליד לוח חשמל וזוהתה לפני אירוע",
     "Safety Coordinator", ["הניקיון לא בוצע", "אין אחראי לאזור", "אין סיור בטיחות שבועי"]),
]

# The random draw repeats a few events too often. These six are set by hand, so that the log holds
# more kinds of events and fewer accidents than near misses and hazards. Keys are ids in date order.
INCIDENT_CHANGES = {
    "I003": ("slip", "accident", "minor", "מעבר ראשי", "עובד מעד על כבל מאריך במעבר ונחבל בברך",
             "Line Supervisor", ["כבל מאריך הונח במעבר", "אין שקע קרוב לעמדה"]),
    "I004": ("slip", "near_miss", "medium", "קו ייצור 1", "עובד כמעט החליק על כתם שמן ליד מכונה ונאחז במעקה",
             "Line Supervisor", ["דליפת שמן מהמכונה", "הדליפה לא דווחה"]),
    "I009": ("struck_by_object", "accident", "minor", "מחסן", "עובד נחבל ביד מפינה של משטח בזמן סידור סחורה",
             "Safety Coordinator", ["המשטח הונח בקצה המעבר", "המעבר צר מדי"]),
    "I012": ("machine_guarding", "near_miss", "critical", "קו ייצור 3",
             "מכונה התחילה לפעול בזמן ניקוי; העובד הרחיק את היד בזמן",
             "Line Supervisor", ["המכונה לא נותקה לפני הניקוי", "לא בוצעה נעילה"]),
    "I022": ("struck_by_object", "accident", "serious", "מחסן", "מלגזה פגעה ברגל של עובד בזמן נסיעה לאחור",
             "Safety Coordinator", ["הנהג לא ראה את העובד", "אין הפרדה בין הולכי רגל למלגזות"]),
    "I027": ("struck_by_object", "near_miss", "high", "מחסן",
             "משטח נפל ממלגזה בזמן פריקה סמוך לעובד; אין נפגעים",
             "Safety Coordinator", ["המטען לא היה יציב", "העובד עמד באזור הפריקה"]),
}

# text, source, how weak it is does not matter here: m04 classifies these later
ACTION_TEXTS = [
    "להזכיר לעובדים להיזהר ברצפה רטובה",
    "להתקין פס מונע החלקה בשער הטעינה",
    "לקיים הדרכה חוזרת לנהגי מלגזה",
    "להתקין מראה קמורה בצומת המעברים",
    "להחליף את הסולם בפיגום נייד עם מעקות",
    "לשלוח הודעה לכל העובדים על עבודה בגובה",
    "להחזיר את המגן האקוסטי ולהוסיף בדיקה לאחר תחזוקה",
    "לספק כפפות עמידות חתך לעובדי קו 1",
    "להחליף את חיישן הנעילה ולהוסיף נעילה כפולה",
    "לסמן עומס מרבי על כל מדף במחסן",
    "להוסיף רוטציה בין תחנות האריזה",
    "לדבר עם המפעיל על חשיבות המגנים",
    "להפריד פיזית בין נתיב הולכי רגל לנתיב המלגזות",
    "להחליף כבל חשמל פגום ולתעד בדיקה חודשית",
    "לחדש את נוהל החלפת להב ולהדריך את הצוות",
]
# the incident category that each text above answers, in the same order
ACTION_CATEGORIES = [
    "slip", "slip", "forklift", "forklift", "fall_from_height",
    "fall_from_height", "noise_exposure", "cut", "machine_guarding", "struck_by_object", "ergonomic",
    "machine_guarding", "forklift", "electrical", "cut",
]


def _days_since_check(rnd: random.Random, kind: str, employed_days: int) -> int:
    """Mostly inside the valid period, sometimes 5-120 days late; never before the hire date."""
    valid = VALID_DAYS[kind]
    late = rnd.random() < LATE_SHARE
    days = valid + rnd.randint(5, 120) if late else rnd.randint(10, valid - 5)
    return min(days, employed_days)


def _level(kind: str, level: str) -> dict:
    """An accident has a severity; a near miss or a hazard has a risk level."""
    is_accident = kind == "accident"
    return {"report_type": kind, "severity": level if is_accident else None,
            "risk_level": None if is_accident else level}


def build(out: Path) -> None:
    rnd = random.Random(SEED)
    check_rnd = random.Random(f"{SEED}-checks")  # its own stream: the other files stay unchanged
    fake = Faker("he_IL")
    Faker.seed(SEED)
    out.mkdir(parents=True, exist_ok=True)

    def write_csv(name: str, header: list[str], rows: list[list]) -> None:
        with (out / name).open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)

    write_csv("roles.csv", ["role_id", "name", "name_he"], [list(r) for r in ROLES])

    # 40 employees: first two are supervisors (the managers), the rest report to one of them
    role_ids = ["R5", "R5", "R6"] + rnd.choices(["R1", "R2", "R3", "R4"], [8, 6, 5, 8], k=37)
    employees, exposures = [], []
    for i, role in enumerate(role_ids, start=1):
        eid = f"E{i:03d}"
        manager = "" if role == "R5" else rnd.choice(["E001", "E002"])
        employed_days = rnd.randint(60, 3000)
        hired = TODAY - timedelta(days=employed_days)
        employees.append([eid, fake.name(), role, manager, hired.isoformat()])
        for kind in ["general"] + ROLE_EXPOSURES[role]:
            last = ""
            if rnd.random() >= 0.05:
                rnd.randint(10, 900)  # unused; keeps the main stream, so the other files, as they were
                last = (TODAY - timedelta(
                    days=_days_since_check(check_rnd, kind, employed_days))).isoformat()
            exposures.append([eid, kind, last])
    write_csv("employees.csv", ["employee_id", "name", "role_id", "manager_id", "hire_date"],
              employees)
    write_csv("exposures.csv", ["employee_id", "kind", "last_done"], exposures)

    incidents = []
    for i in range(1, 31):
        cat, kind, level, loc, desc, route, why = rnd.choice(INCIDENT_TEMPLATES)
        missing = rnd.choice([[], [], [], ["location"], ["occurred_time"]])
        incidents.append({
            "incident_id": f"I{i:03d}",
            "occurred_on": (TODAY - timedelta(days=rnd.randint(0, 180))).isoformat(),
            "language": rnd.choice(["he", "he", "ar", "ru"]),
            "description_he": desc, "location": None if "location" in missing else loc,
            **_level(kind, level), "category": cat, "missing_fields": missing,
            "five_why": why, "routed_to": route})
    incidents.sort(key=lambda r: r["occurred_on"])
    for n, row in enumerate(incidents, start=1):
        row["incident_id"] = f"I{n:03d}"
        if change := INCIDENT_CHANGES.get(row["incident_id"]):
            cat, kind, level, loc, desc, route, why = change
            row.update(category=cat, **_level(kind, level), description_he=desc, routed_to=route,
                       five_why=why, location=None if "location" in row["missing_fields"] else loc)
    # reported 0-2 days after the event (no rnd call, so the rest of the data stays unchanged)
    incidents = [{"incident_id": r.pop("incident_id"), "occurred_on": r["occurred_on"],
                  "reported_on": min(TODAY, date.fromisoformat(r.pop("occurred_on"))
                                     + timedelta(days=n % 3)).isoformat(), **r}
                 for n, r in enumerate(incidents)]
    (out / "incidents.json").write_text(
        json.dumps(incidents, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    supervisors = [e[1] for e in employees if e[2] in ("R5", "R6")]
    actions = []
    for i in range(1, 26):
        source = rnd.choices(["incident", "finding", "manual"], [14, 5, 6])[0]
        ref = f"I{rnd.randint(1, 30):03d}" if source == "incident" else \
            (f"F{rnd.randint(1, 10):03d}" if source == "finding" else "")
        status = rnd.choices(["open", "closed"], [3, 1])[0]
        text, owner = rnd.choice(ACTION_TEXTS), rnd.choice(supervisors)
        due = (TODAY + timedelta(days=rnd.randint(-60, 60))).isoformat()
        if source == "incident":  # the last incident before the due date that the action answers
            category = ACTION_CATEGORIES[ACTION_TEXTS.index(text)]
            ref = max((r for r in incidents if r["category"] == category and r["occurred_on"] < due),
                      key=lambda r: r["occurred_on"])["incident_id"]
        actions.append([f"A{i:03d}", text, owner, due, source, ref, status, "", "", ""])
    write_csv("corrective_actions.csv",
              ["action_id", "text", "owner", "due_date", "source", "source_ref", "status",
               "control_class", "stronger_suggestion", "classification_rationale"], actions)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    build(ap.parse_args().out)
