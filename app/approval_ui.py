"""The one approval screen, drawn inside the Corrective actions tab. Each approver (a direct
manager, or the safety officer) sees only the items waiting at their own stage."""
import streamlit as st

from app import rtl, ui_kit
from app.labels import bi
from common import approvals

FLASH = "ap_flash"  # a message that survives the rerun after a decision


def render() -> None:
    ui_kit.subtitle("Reports from the floor", "דיווחים מהשטח")
    if message := st.session_state.pop(FLASH, None):
        st.success(message)
    waiting = approvals.waiting()
    if not waiting:
        st.caption("No items are waiting for approval.")
        return
    n = sum(len(items) for items in waiting.values())
    with ui_kit.section("action", f"Waiting for approval: {n}", f"ממתינים לאישור: {n}",
                        "ap_pending"):
        approver = st.selectbox(
            "Approver (demo, no login)", sorted(waiting), key="approval_approver",
            format_func=lambda i: f"{approvals.person_name(i or None)} ({len(waiting[i])})")
        stage = "manager" if approver else "officer"
        for item in waiting[approver]:
            _card(item, stage)


def _card(item: approvals.Item, stage: str) -> None:
    inc = item.incident
    with st.expander(f"{inc.incident_id} | {inc.occurred_on} | {inc.severity} | {inc.category}",
                     expanded=True):
        if item.reporter_id:
            st.write(f"{bi('Reported by', 'דיווח של')}: "
                     f"{rtl.md_escape(approvals.person_name(item.reporter_id))}")
        st.write(f"{bi('Days waiting', 'ימים בהמתנה')}: {approvals.days_waiting(item)}")
        _incident_details(item)
        _decision_fields(item, stage)


def _incident_details(item: approvals.Item) -> None:
    inc = item.incident
    with rtl.block(f"ap_description_{item.item_id}"):
        st.markdown(rtl.md_escape(inc.description_he))
    st.write(f"Location: {rtl.md_escape(inc.location or 'MISSING')} | "
             f"Routed to: {rtl.md_escape(inc.routed_to)} | Reported on: {inc.reported_on}")
    if inc.missing_fields:
        st.warning("Missing: " + rtl.md_escape(", ".join(inc.missing_fields)))
    with rtl.block(f"ap_why_{item.item_id}"):
        for i, why in enumerate(inc.five_why, 1):
            st.markdown(f"{i}. {rtl.md_escape(why)}")


def _decision_fields(item: approvals.Item, stage: str) -> None:
    suffix = f"{stage}_{item.item_id}"
    previous = approvals.last_decision(item.item_id)
    if stage == "officer" and previous:
        with st.container(key=f"ap_proposed_{suffix}"):
            st.markdown(f"**{bi('Manager proposed', 'המנהל הציע')}:** "
                        f"{rtl.md_escape(previous.action_text)} | "
                        f"{rtl.md_escape(previous.owner)} | {previous.due_date}")
    action_text, owner_name, due_date = approvals.prefill(item)
    options = approvals.owner_options()
    action = st.text_input(bi("Corrective action", "פעולה מתקנת"), value=action_text,
                           key=f"ap_action_{suffix}")
    owner = st.selectbox(bi("Owner", "אחראי"), options,
                         index=options.index(owner_name) if owner_name in options else None,
                         key=f"ap_owner_{suffix}")
    due = st.date_input(bi("Due date", "תאריך יעד"), value=due_date, min_value="today",
                        key=f"ap_due_{suffix}")
    reason = st.text_input(bi("Reason (only for rejecting)", "סיבה (רק לדחייה)"),
                           key=f"ap_reason_{suffix}")
    left, right = st.columns(2)
    if left.button("Approve", key=f"ap_ok_{suffix}", type="primary"):
        _decide(lambda: approvals.approve(item.item_id, stage, action, owner or "", due),
                "Moved to the safety officer · הועבר לממונה הבטיחות" if stage == "manager"
                else "Approved: the corrective action was added · אושר, הפעולה נוספה")
    if right.button("Reject", key=f"ap_no_{suffix}"):
        _decide(lambda: approvals.reject(item.item_id, stage, reason), "Rejected · נדחה")


def _decide(decision, done_message: str) -> None:
    try:
        done = decision()
    except ValueError as e:
        st.warning(str(e))
        return
    st.session_state[FLASH] = done_message if done else "This item was already handled."
    st.rerun()
