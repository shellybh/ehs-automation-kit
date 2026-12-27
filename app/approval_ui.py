"""The one approval screen, drawn inside the Corrective actions tab. Each approver (a direct
manager, or the safety officer) sees only the items waiting at their own stage."""
import streamlit as st

from app import rtl, ui_kit
from app.labels import REPORT_TYPES, bi
from common import approvals, clock, hebrew

STATUS = {"manager": bi("waiting for the manager", "ממתין למנהל"),
          "officer": bi("waiting for the safety officer", "ממתין לממונה הבטיחות"),
          "approved": bi("approved", "אושר"), "rejected": bi("rejected", "נדחה")}
FLASH = "ap_flash"  # a message that survives the rerun after a decision


def render() -> None:
    ui_kit.subtitle("Reports from the floor", "דיווחים מהשטח")
    if message := st.session_state.pop(FLASH, None):
        st.success(message)
    waiting = approvals.waiting()
    if not waiting:
        st.caption("No items are waiting for approval.")
        return
    n = len({item.item_id for items in waiting.values() for item in items})
    with ui_kit.section("action", f"Waiting for approval: {n}", f"ממתינים לאישור: {n}",
                        "ap_pending"):
        approver = st.selectbox(
            "Approver (demo, no login)", sorted(waiting), key="approval_approver",
            format_func=lambda i: f"{approvals.person_name(i or None)} ({len(waiting[i])})")
        stage = "manager" if approver else "officer"
        for item in waiting[approver]:
            _card(item, stage)


def _card(item: approvals.Item, stage: str) -> None:
    with st.expander(_heading(item), expanded=True):
        if item.reporter_id:
            st.write(f"{bi('Reported by', 'דיווח של')}: "
                     f"{rtl.md_escape(approvals.person_name(item.reporter_id))}")
        st.write(f"{bi('Days waiting', 'ימים בהמתנה')}: {approvals.days_waiting(item)}")
        if item.incident:
            _incident_details(item)
        else:
            _finding_details(item)
        _similar_items(item)
        _decision_fields(item, stage)


def _similar_items(item: approvals.Item) -> None:
    """A hint only: the approver decides whether it is the same event."""
    if similar := approvals.similar(item):
        lines = [f"- {rtl.md_escape(i.incident.description_he if i.incident else i.finding.hazard)}  \n"
                 f"  {STATUS[approvals.status(i.item_id)]}  \n  {rtl.md_escape(i.item_id)}"
                 for i in similar]
        with rtl.block(f"ap_similar_{item.item_id}"):
            st.warning("\n".join([f"**{bi('This may be a duplicate', 'ייתכן שזה כפול')}**", "", *lines]))


def _heading(item: approvals.Item) -> str:
    """The expander label is Markdown, and ids and categories can hold model or file-name text."""
    if inc := item.incident:
        parts = (REPORT_TYPES[inc.report_type], inc.incident_id, str(inc.occurred_on), inc.level,
                 inc.category)
    else:
        f = item.finding
        parts = (bi("Photo finding", "ממצא מתמונה"), f.finding_id, f.risk_level)
    return " | ".join(rtl.md_escape(p) for p in parts)


def _finding_details(item: approvals.Item) -> None:
    finding = item.finding
    if path := approvals.image_path(item):
        st.image(str(path), width=480)
    st.markdown(f"**{rtl.md_escape(finding.hazard)}** ({finding.risk_level})")


def _incident_details(item: approvals.Item) -> None:
    inc = item.incident
    _original_report(item)
    st.markdown(f"**{bi('Form written by the model', 'הטופס שכתב המודל')}**")
    with rtl.block(f"ap_description_{item.item_id}"):
        st.markdown(rtl.md_escape(inc.description_he))
    st.write(f"Location: {rtl.md_escape(inc.location or 'MISSING')} | "
             f"Routed to: {rtl.md_escape(inc.routed_to)} | Reported on: {inc.reported_on}")
    if inc.missing_fields:
        st.warning("Missing: " + rtl.md_escape(", ".join(inc.missing_fields)))
    if words := hebrew.untranslated(inc):
        st.warning(f"**{bi('Needs translation', 'דורש תרגום')}**: {rtl.md_escape(', '.join(words))}. "
                   "Names not in Hebrew letters were not checked · "
                   "שמות שלא בכתיב עברי לא נבדקו")
    with rtl.block(f"ap_why_{item.item_id}"):
        for i, why in enumerate(inc.five_why, 1):
            st.markdown(f"{i}. {rtl.md_escape(why)}")


def _original_report(item: approvals.Item) -> None:
    """The report as the worker wrote it, so the approvers can compare the form with it."""
    if not item.source_text:
        st.caption("The original text was not saved with this report · הטקסט המקורי לא נשמר עם הדיווח")
        return
    st.markdown(f"**{bi('Original report', 'הדיווח המקורי')}**")
    text = rtl.md_escape(item.source_text).replace("\n", "  \n")
    if item.incident.language == "ru":
        st.markdown(text)
        return
    with rtl.block(f"ap_original_{item.item_id}"):
        st.markdown(text)


def _decision_fields(item: approvals.Item, stage: str) -> None:
    suffix = f"{stage}_{item.item_id}"
    previous = approvals.last_decision(item.item_id)
    if stage == "officer" and previous and not previous.approve:
        st.warning(f"{bi('Manager recommends rejecting', 'המנהל ממליץ לדחות')}: "
                   f"{rtl.md_escape(previous.reason)}")
    elif stage == "officer" and previous:
        with st.container(key=f"ap_proposed_{suffix}"):
            st.markdown(f"**{bi('Manager proposed', 'המנהל הציע')}:** "
                        f"{rtl.md_escape(previous.action_text)} | "
                        f"{rtl.md_escape(previous.owner)} | {previous.due_date}")
    kind = _type_field(item, suffix) if stage == "officer" and item.incident else None
    level = _level_field(item, suffix, kind) if stage == "officer" else None
    place, description = _text_fields(item, suffix) if kind else (None, None)
    action_text, owner_name, due_date = approvals.prefill(item, new_level=level)
    options = approvals.owner_options()
    action = st.text_input(bi("Corrective action", "פעולה מתקנת"), value=action_text,
                           key=f"ap_action_{suffix}")
    owner = st.selectbox(bi("Owner", "אחראי"), options,
                         index=options.index(owner_name) if owner_name in options else None,
                         key=f"ap_owner_{suffix}")
    due = st.date_input(bi("Due date", "תאריך יעד"), value=due_date, min_value=clock.today(),
                        key=_due_key(item, suffix, level))
    reason = st.text_input(bi("Reason (only for rejecting)", "סיבה (רק לדחייה)"),
                           key=f"ap_reason_{suffix}")
    left, right = st.columns(2)
    if left.button("Approve", key=f"ap_ok_{suffix}", type="primary"):
        _decide(lambda: approvals.approve(item.item_id, stage, action, owner or "", due, level, kind,
                                          place, description),
                "Moved to the safety officer · הועבר לממונה הבטיחות" if stage == "manager"
                else "Approved: the corrective action was added · אושר, הפעולה נוספה")
    if right.button("Reject", key=f"ap_no_{suffix}"):
        _decide(lambda: approvals.reject(item.item_id, stage, reason),
                "Passed to the safety officer, who decides · הועבר להחלטת ממונה הבטיחות"
                if stage == "manager" else "Rejected · נדחה")


def _type_field(item: approvals.Item, suffix: str) -> str:
    """The officer may correct the model's report type; the model's value is kept."""
    options = list(REPORT_TYPES)
    return st.selectbox(bi("Report type", "סוג דיווח"), options,
                        index=options.index(item.incident.report_type),
                        format_func=REPORT_TYPES.get, key=f"ap_type_{suffix}")


def _text_fields(item: approvals.Item, suffix: str) -> tuple[str, str]:
    """The officer may correct the place and the description; the model's text is kept."""
    place = st.text_input(bi("Location (empty = not known)", "מיקום (ריק = לא ידוע)"),
                          value=item.incident.location or "", key=f"ap_location_{suffix}")
    return place, st.text_area(bi("Description", "תיאור"), value=item.incident.description_he,
                               key=f"ap_description_{suffix}")


def _level_field(item: approvals.Item, suffix: str, kind: str | None) -> str | None:
    """The officer may correct the model's severity or risk level; the model's value is kept. After
    a change between an accident and the other types there is no model value, so it starts empty."""
    options = approvals.level_options(item, kind)
    label = bi("Severity", "חומרה") if kind == "accident" else bi("Risk level", "רמת סיכון")
    same_scale = options == approvals.level_options(item)
    key = f"ap_level_{suffix}" if same_scale else f"ap_level_{suffix}_{kind}"
    return st.selectbox(label, options, key=key,
                        index=options.index(approvals.level(item)) if same_scale else None)


def _due_key(item: approvals.Item, suffix: str, level: str | None) -> str:
    """A new key makes Streamlit show the new suggested date after the level changes. A date the
    manager chose, or one typed for an incident, does not depend on the level and stays."""
    proposed = approvals.last_decision(item.item_id)
    if item.incident or level in (None, approvals.level(item)) or (proposed and proposed.approve):
        return f"ap_due_{suffix}"
    return f"ap_due_{suffix}_{level}"


def _decide(decision, done_message: str) -> None:
    try:
        done = decision()
    except ValueError as e:
        st.warning(str(e))
        return
    st.session_state[FLASH] = done_message if done else "This item was already handled."
    st.rerun()
