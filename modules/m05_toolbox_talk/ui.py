"""Streamlit tab: this month's approved incidents -> a 5-minute toolbox talk and 3 questions."""
import streamlit as st

from app import labels as L
from app import rtl, ui_kit
from common import llm
from common.config import get_settings
from modules.m05_toolbox_talk.source import latest_month
from modules.m05_toolbox_talk.talk import (
    PersonalDataError,
    make_talk,
    to_markdown,
)

TITLE = L.TOOLBOX
ROLE = "manager"


def render() -> None:
    s = get_settings()
    ui_kit.title(L.NAME_TOOLBOX,
                 "Automatic AI generation of a 5-minute safety talk from this month's incidents, "
                 "with 3 questions to check understanding",
                 "הפקה אוטומטית של שיחת בטיחות בת 5 דקות מאירועי החודש באמצעות AI, "
                 "כולל 3 שאלות לבדיקת הבנה")
    ui_kit.process_strip(ui_kit.TOOLBOX)
    st.info("Support tool: the safety officer reviews the talk before it is used. Names and contact "
            "details are removed before the prompt. Only approved incidents are used.")
    if s.mode == "demo":
        st.warning("Demo mode: the talk comes from a hand-written fixture, which exists for 2026-11 "
                   "only. Other months need live mode and an API key.")
    with ui_kit.section("input", "Month", "חודש", "m05_month"):
        month = st.text_input("Month (YYYY-MM, by event date)", value=latest_month() or "",
                              key="m05_month")
    with ui_kit.section("action", "Write the talk", "כתיבת השיחה", "m05_write"):
        write = st.button("Write talk", key="m05_write", type="primary")
    if write:
        try:
            result = make_talk(month, settings=s)
            with ui_kit.section("result", "The talk and 3 questions", "השיחה ו-3 שאלות",
                                "m05_talk"):
                with rtl.block("m05_talk"):
                    st.markdown(to_markdown(result, month))
        except (llm.LLMError, PersonalDataError, ValueError) as e:
            st.error(f"Could not write the talk: {e}")
