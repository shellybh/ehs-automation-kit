"""Streamlit tab: this month's approved events -> a short toolbox talk and 3 questions."""
from datetime import date

import pandas as pd
import streamlit as st

from app import labels as L
from app import rtl, ui_kit
from app.labels import bi
from common import llm
from common.config import get_settings
from modules.m05_toolbox_talk.source import latest_month, month_events
from modules.m05_toolbox_talk.talk import (
    PersonalDataError,
    make_talk,
    to_markdown,
)

TITLE = L.TOOLBOX
ROLE = "manager"
DEMO_MONTH = "2026-11"  # the only month with a demo talk
SOURCES = {"incident": bi("Incident", "אירוע"), "finding": bi("Photo finding", "ממצא מתמונה")}
COLUMNS = {"date": bi("Date", "תאריך"), "source": bi("Source", "מקור"),
           "level": bi("Level", "רמה"), "category": bi("Category", "קטגוריה")}


def _events_table(month: str) -> None:
    """What the talk is built from, computed in Python. No free text, so no personal details."""
    with ui_kit.section("result", "Events in this talk", "האירועים בשיחה", "m05_events"):
        try:
            date.fromisoformat(f"{month}-01")
        except ValueError:
            st.error("Write the month as YYYY-MM.")
            return
        try:
            events = month_events(month)
        except ValueError as e:  # a broken queue file
            st.error(str(e))
            return
        if not events:
            st.caption("No approved events in this month.")
            return
        st.dataframe(pd.DataFrame([{"date": e.on, "source": SOURCES[e.source], "level": e.level,
                                    "category": e.category} for e in events]),
                     hide_index=True, column_config=COLUMNS)


def render() -> None:
    s = get_settings()
    ui_kit.title(L.NAME_TOOLBOX,
                 "Automatic AI generation of a short (about 2-minute) safety talk from this "
                 "month's incidents, "
                 "with 3 questions to check understanding",
                 "הפקה אוטומטית של שיחת בטיחות קצרה (כ-2 דקות) מאירועי החודש באמצעות AI, "
                 "כולל 3 שאלות לבדיקת הבנה")
    ui_kit.process_strip(ui_kit.TOOLBOX)
    st.info("Support tool: the safety officer reviews the talk before it is used. Names and contact "
            "details are removed before the prompt. Only approved events are used.")
    if s.mode == "demo":
        st.warning("Demo mode: the talk comes from a hand-written fixture, which exists for 2026-11 "
                   "only. Other months need live mode and an API key.")
    with ui_kit.section("input", "Month", "חודש", "m05_month"):
        try:
            default = DEMO_MONTH if s.mode == "demo" else latest_month() or ""
        except ValueError:  # the events table below shows the error
            default = DEMO_MONTH
        month = st.text_input("Month (YYYY-MM)", value=default, key="m05_month")
    _events_table(month)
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
