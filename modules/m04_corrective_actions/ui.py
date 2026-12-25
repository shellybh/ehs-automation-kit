"""Streamlit tab: overdue escalation (plain Python) and hierarchy-of-controls check (LLM)."""
from datetime import date

import pandas as pd
import streamlit as st

from app import approval_ui, ui_kit
from app import labels as L
from app.labels import bi
from app.table_filter import filter_frame
from app.table_labels import relabel
from common import approvals, clock, llm
from common.config import get_settings
from modules.m03_incident_intake.ui import render_sif_export
from modules.m04_corrective_actions import closing_ui
from modules.m04_corrective_actions.actions import done_ids, load_actions
from modules.m04_corrective_actions.classify import classify
from modules.m04_corrective_actions.escalation import LADDER, escalate, escalate_waiting

TITLE = L.CORRECTIVE
OVERDUE_LABELS = {"kind": bi("Kind", "סוג"),
                  "level": bi("Level", "רמה"), "escalate to": bi("Escalate to", "מועבר אל"),
                  "owner": bi("Owner", "אחראי")}
CLASS_LABELS = {"status": bi("Status", "סטטוס"), "class": bi("Control class", "סוג בקרה")}
# Display only: the rules keep the raw codes; the tables show readable bilingual names.
VALUE_LABELS = {
    "kind": {"overdue action": bi("Overdue action", "פעולה באיחור"),
             "waiting verification": bi("Done, to verify", "בוצעה, ממתינה לאימות"),
             "waiting approval": bi("Waiting approval", "ממתין לאישור")},
    "escalate to": {"plant management": bi("Plant management", "הנהלת המפעל"),
                    "safety officer": bi("Safety officer", "ממונה בטיחות"),
                    "action owner": bi("Action owner", "אחראי הפעולה")},
    "status": {"open": bi("Open", "פתוחה"), "closed": bi("Closed", "סגורה")},
    "class": {"elimination": bi("Elimination", "ביטול הסכנה"),
              "substitution": bi("Substitution", "החלפה"),
              "engineering": bi("Engineering control", "בקרה הנדסית"),
              "administrative": bi("Administrative control", "בקרה ארגונית"),
              "ppe": bi("PPE", "ציוד מגן אישי"),
              "not classified": bi("Not classified", "לא סווג")},
}
COLUMN_CONFIG = {
    "id": bi("ID", "מזהה"), "level": bi("Level", "רמה"),
    "escalate to": bi("Escalate to", "מועבר אל"), "days": bi("Days", "ימים"),
    "kind": bi("Kind", "סוג"),
    "owner": bi("Owner", "אחראי"), "action": bi("Action", "פעולה"),
    "status": bi("Status", "סטטוס"), "class": bi("Control class", "סוג בקרה"),
    "stronger suggestion": bi("Stronger suggestion", "הצעה חזקה יותר"),
    "why": bi("Why", "הנימוק"),
}
ROLE = "manager"
KEY = "m04_classified"


def _overdue_rows(actions, today: date) -> list[dict]:
    """Overdue actions, then items left waiting for approval. A waiting item, or an action that was
    reported done, is owned by whoever
    has to decide now, and takes the ladder level of the role it is escalated to."""
    rows = [{"id": e.action.action_id,
             "kind": "waiting verification" if e.done else "overdue action", "level": e.level,
             "escalate to": e.escalate_to, "days": e.days_overdue,
             "owner": approvals.OFFICER if e.done else e.action.owner,
             "action": e.action.text} for e in escalate(actions, today, done_ids())]
    levels = {to: level for _, level, to in LADDER}
    try:
        waiting = escalate_waiting(today)
    except ValueError as e:  # a broken queue file: the overdue actions are still shown
        st.error(str(e))
        waiting = []
    for w in waiting:
        item = w.item
        holder = approvals.manager_of(item.reporter_id) if w.stage == "manager" else None
        rows.append({"id": item.item_id, "kind": "waiting approval", "level": levels[w.escalate_to],
                     "escalate to": w.escalate_to, "days": w.days_waiting,
                     "owner": approvals.person_name(holder),
                     "action": item.incident.description_he if item.incident else item.finding.hazard})
    return rows


def render() -> None:
    s = get_settings()
    ui_kit.title(L.NAME_CORRECTIVE,
                 "Manager and safety officer approval of reports and findings, detection of delays, and fast "
                 "AI classification of each control by the hierarchy of controls",
                 "אישור מנהל וממונה לדיווחים ולממצאים, זיהוי אוטומטי של איחורים, וסיווג מהיר בעזרת AI "
                 "של כל בקרה לפי מדרג הבקרות")
    ui_kit.process_strip(ui_kit.CORRECTIVE)
    st.info("Support tool: the classification and suggestion are drafts; the safety officer decides.")
    # Approvals first: what is approved here joins the action list below.
    approval_ui.render()
    render_sif_export()
    ui_kit.subtitle("All corrective actions", "כל הפעולות המתקנות")
    try:
        actions = load_actions()
    except ValueError as e:
        st.error(str(e))
        return

    with ui_kit.section("input", "Report date", "תאריך הדוח", "m04_date"):
        today = st.date_input("Report date", value=clock.today(), key="m04_today")
    rows = _overdue_rows(actions, today)
    with ui_kit.section("result", "Overdue actions", "פעולות באיחור", "m04_overdue"):
        st.caption("Plain Python, no AI. Days are counted up to the report date, also for items "
                   "waiting for approval.")
        if rows:
            shown = filter_frame(relabel(pd.DataFrame(rows), VALUE_LABELS),
                                 ["kind", "level", "escalate to", "owner"],
                                 key="m04_overdue_filter", labels=OVERDUE_LABELS)
            st.dataframe(shown, hide_index=True, column_config=COLUMN_CONFIG)
        else:
            st.success("No overdue actions.")
    closing_ui.render(actions)

    with ui_kit.section("action", "Hierarchy of controls", "מדרג הבקרות", "m04_classify"):
        st.caption("One LLM call for all actions.")
        if s.mode == "demo":
            st.warning("Demo mode: classifications are a hand-written fixture for the seeded "
                       "actions, not model output. Actions added from incidents or "
                       "photos stay unclassified.")
        if st.button(f"Check {len(actions)} actions", key="m04_run", type="primary"):
            try:
                st.session_state[KEY] = classify(actions, settings=s)
            except llm.LLMError as e:
                st.session_state.pop(KEY, None)
                st.error(f"Could not classify: {e}")
    result = st.session_state.get(KEY)
    if result and [a.action_id for a in result] != [a.action_id for a in actions]:
        st.info("The action list changed since the last check: run the check again.")
        result = None
    if result:
        with ui_kit.section("result", "What the AI found", "מה ה-AI מצא", "m04_result"):
            status = {a.action_id: a.status for a in actions}  # it may have closed since the check
            table = pd.DataFrame([{"id": a.action_id, "action": a.text,
                                   "status": status[a.action_id],
                                   "class": a.control_class or "not classified",
                                   "stronger suggestion": a.stronger_suggestion,
                                   "why": a.classification_rationale} for a in result])
            shown = filter_frame(relabel(table, VALUE_LABELS), ["status", "class"],
                                 key="m04_class_filter", labels=CLASS_LABELS)
            st.dataframe(shown, hide_index=True, column_config=COLUMN_CONFIG)
