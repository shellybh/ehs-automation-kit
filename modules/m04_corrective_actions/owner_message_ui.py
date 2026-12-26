"""The draft message to the person assigned to an action (its owner), in the Corrective actions tab."""
import streamlit as st

from app import rtl, ui_kit
from app.labels import bi
from modules.m04_corrective_actions import owner_message as rules


def render() -> None:
    actions = {a.action_id: a for a in rules.pending()}
    if not actions:
        return
    n = len(actions)
    with ui_kit.section("action", f"Message to the person assigned ({n})",
                        f"הודעה לאחראי לביצוע ({n})", "m04_message"):
        st.caption("Draft only: it is not sent. Download it and send it yourself. · "
                   "טיוטה בלבד: ההודעה לא נשלחת. יש להוריד ולשלוח.")
        action_id = st.selectbox(bi("Action", "פעולה"), list(reversed(actions)), key="m04_message",
                                 format_func=lambda i: f"{actions[i].owner} | {actions[i].text}")
        text = rules.message(actions[action_id], rules.items().get(action_id))
        with rtl.block("m04_message_preview"):
            for line in text.splitlines():
                if line:
                    st.markdown(rtl.md_escape(line))
        st.download_button(bi("Download", "הורדה"), data=text, file_name=rules.file_name(action_id),
                           mime="text/plain", key="m04_message_download")
