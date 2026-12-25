"""Closing a corrective action, drawn inside the Corrective actions tab: the owner reports it done,
the safety officer verifies and closes it, or sends it back."""
import streamlit as st

from app import rtl, ui_kit
from app.labels import bi
from common import approvals
from common.schemas import CorrectiveAction
from modules.m04_corrective_actions import actions as rules

FLASH = "m04_close_flash"  # a message that survives the rerun after a decision


def render(actions: list[CorrectiveAction]) -> None:
    open_actions = [a for a in actions if a.status == "open"]
    if message := st.session_state.pop(FLASH, None):
        st.success(message)
    if not open_actions:
        return
    states = rules.states()
    done = {i for i, e in states.items() if e.kind == "done"}
    n = sum(a.action_id in done for a in open_actions)
    with ui_kit.section("action", f"Close an action (to verify: {n})",
                        f"סגירת פעולה (ממתינות לאימות: {n})", "m04_closing"):
        st.caption("The owner reports it done. Only the safety officer closes it, after writing how "
                   "it was verified.")
        owners = sorted({a.owner for a in open_actions} - {approvals.OFFICER})
        actor = st.selectbox("Acting as (demo, no login)", [approvals.OFFICER, *owners],
                             key="m04_actor")
        is_officer = actor == approvals.OFFICER
        mine = [a for a in open_actions if is_officer or a.owner == actor]
        # what waits for the officer comes first, then by due date
        by_id = {a.action_id: a for a in sorted(
            mine, key=lambda a: (a.action_id not in done, a.due_date, a.action_id))}
        action_id = st.selectbox(
            bi("Action", "פעולה"), list(by_id), key="m04_action",
            format_func=lambda i: f"{'✔ ' if i in done else ''}{i} | {by_id[i].text}")
        _details(by_id[action_id], states.get(action_id))
        _buttons(action_id, actor, is_officer, action_id in done)


def _details(action: CorrectiveAction, last: rules.ActionEvent | None) -> None:
    st.markdown(f"{bi('Owner', 'אחראי')}: {rtl.md_escape(action.owner)}")
    st.markdown(f"{bi('Due date', 'תאריך יעד')}: {action.due_date}")
    if last is None:
        return
    head = {"done": bi("Reported done", "דווח שבוצע"),
            "returned": bi("Sent back by the officer", "הוחזר על ידי הממונה")}[last.kind]
    note = f": {rtl.md_escape(last.note)}" if last.note else ""
    st.markdown(f"**{head}** ({rtl.md_escape(last.by)}, {last.on}){note}")


def _buttons(action_id: str, actor: str, is_officer: bool, is_done: bool) -> None:
    if is_done and not is_officer:
        st.info("Waiting for the safety officer to verify · ממתין לאימות הממונה")
        return
    label = (bi("How it was verified, or why it is sent back", "איך אומת, או למה הוחזר") if is_done
             else bi("What was done (optional)", "מה בוצע (לא חובה)"))
    note = st.text_input(label, key=f"m04_note_{action_id}")
    if not is_done:
        if st.button("Report done", key=f"m04_done_{action_id}", type="primary"):
            _decide(lambda: rules.report_done(action_id, actor, note),
                    "Sent to the safety officer to verify · הועבר לאימות הממונה")
        return
    left, right = st.columns(2)
    if left.button("Verify and close", key=f"m04_close_{action_id}", type="primary"):
        _decide(lambda: rules.close(action_id, actor, note), "Closed · נסגרה")
    if right.button("Send back", key=f"m04_back_{action_id}"):
        _decide(lambda: rules.send_back(action_id, actor, note), "Sent back to the owner · הוחזר לאחראי")


def _decide(decision, done_message: str) -> None:
    try:
        changed = decision()
    except ValueError as e:
        st.warning(str(e))
        return
    st.session_state[FLASH] = done_message if changed else "This action was already handled."
    st.rerun()
