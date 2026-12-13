"""m01 tab: due and overdue table, exceptions, and one manager e-mail preview. No API key."""
from datetime import date

import streamlit as st

from app import labels as L
from app import ui_kit
from app.labels import bi
from app.table_filter import filter_frame
from app.table_labels import relabel
from modules.m01_compliance_dates import report
from modules.m01_compliance_dates.rules import DUE_SOON_DAYS

TITLE = L.COMPLIANCE
FILTER_LABELS = {"name": bi("Name", "שם"), "role": bi("Role", "תפקיד"),
                 "requirement": bi("Requirement", "דרישה"), "check_type": bi("Type", "סוג"),
                 "status": bi("Status", "סטטוס")}
ROLE = "manager"
DEMO_TODAY = date(2026, 11, 30)  # the demo data is built for this date

# Display only: the rules keep the raw codes; the tables show readable bilingual names.
VALUE_LABELS = {
    "status": {"overdue": bi("Overdue", "באיחור"), "due_soon": bi("Due soon", "בקרוב"),
               "ok": bi("OK", "בתוקף")},
    "check_type": {"medical_check": bi("Medical check", "בדיקה רפואית"),
                   "training": bi("Training", "הדרכה")},
    "issue": {"missing date": bi("Missing date", "תאריך חסר"),
              "date after today": bi("Date after today", "תאריך עתידי"),
              "unknown employee": bi("Unknown employee", "עובד לא מוכר"),
              "unknown role": bi("Unknown role", "תפקיד לא מוכר"),
              "unknown manager": bi("Unknown manager", "מנהל לא מוכר")},
}
COLUMN_CONFIG = {
    "employee_id": bi("Employee ID", "מס' עובד"), "name": bi("Name", "שם"),
    "role": bi("Role", "תפקיד"), "requirement_id": bi("Requirement ID", "מזהה דרישה"),
    "requirement": bi("Requirement", "דרישה"), "check_type": bi("Type", "סוג"),
    "last_done": bi("Last done", "בוצע לאחרונה"), "due_date": bi("Due", "תאריך יעד"),
    "days_left": bi("Days left (minus = late)", "ימים שנותרו (מינוס = איחור)"),
    "status": bi("Status", "סטטוס"), "issue": bi("Issue", "בעיה"),
    "source_url": st.column_config.LinkColumn(bi("Source", "מקור"), display_text="link · קישור"),
}
# manager_id is left out: it is an internal code (the e-mail below is per manager)
DUE_COLUMNS = ["employee_id", "name", "role", "requirement_id", "requirement", "check_type",
               "last_done", "due_date", "days_left", "status", "source_url"]


def readable(frame):
    """A copy with readable values; unknown codes are shown as they are."""
    return relabel(frame, VALUE_LABELS)


def render() -> None:
    ui_kit.title(L.NAME_COMPLIANCE,
                 "Automatic tracking of medical-check and training dates: overdue and upcoming "
                 "items, with a weekly report for each manager",
                 "מעקב אוטומטי אחר מועדי בדיקות רפואיות והדרכות: איתור איחורים ומועדים קרובים "
                 "והפקת דוח שבועי לכל מנהל")
    ui_kit.process_strip(ui_kit.COMPLIANCE)
    st.caption("Python rules, no AI. Only rows of the verified matrix (docs/m01_matrix_draft.md).")
    with ui_kit.section("input", "Report date", "תאריך הדוח", "m01_date"):
        today = st.date_input("Report date (demo data is built for 2026-11-30)", value=DEMO_TODAY)
    employees, due, exc = report.load_results(today)

    c1, c2, c3 = st.columns(3)
    with c1:
        ui_kit.status_card("over", "Overdue", "באיחור", int((due.status == "overdue").sum()), "m01")
    with c2:
        ui_kit.status_card("soon", f"Due within {DUE_SOON_DAYS} days", f"תוך {DUE_SOON_DAYS} יום",
                           int((due.status == "due_soon").sum()), "m01")
    with c3:
        ui_kit.status_card("exc", "Exceptions", "חריגים", len(exc), "m01")

    with ui_kit.section("result", "Late or due soon", "באיחור או בקרוב", "m01_due"):
        open_items = readable(due[due.status != "ok"].sort_values("due_date"))
        shown = filter_frame(open_items, ["name", "role", "requirement", "check_type", "status"],
                             key="m01_due_filter", labels=FILTER_LABELS)
        st.dataframe(shown, hide_index=True, column_order=DUE_COLUMNS, column_config=COLUMN_CONFIG)
    with ui_kit.section("result", "Records to check", "רשומות לבדיקה", "m01_exc"):
        st.caption("Missing or unclear data is never guessed: check the record.")
        st.dataframe(readable(exc), hide_index=True, column_config=COLUMN_CONFIG)

    with ui_kit.section("action", "Weekly e-mail", "מייל שבועי", "m01_mail"):
        st.caption("Preview only: the e-mail is written as a file, not sent.")
        by_id = {e.employee_id: e for e in employees}
        managers = sorted({e.manager_id for e in employees if e.manager_id})
        manager_id = st.selectbox("Manager", managers, format_func=lambda m: by_id[m].name)
        team = {e.employee_id for e in employees if e.manager_id == manager_id}
        text = report.manager_email(by_id[manager_id], due[due.employee_id.isin(team)],
                                    exc[exc.employee_id.isin(team)], today)
        with st.container(key="m01_mail_preview"):  # app/style.py makes its headings smaller
            st.markdown(text)
