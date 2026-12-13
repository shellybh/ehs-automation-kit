"""EHS Automation Kit: two pages (employee, manager), one tab per module on each.
Run: streamlit run app/streamlit_app.py"""
import streamlit as st

from app import style, ui_kit
from app.labels import bi
from app.registry import ROLES, discover, sections
from common.config import get_settings

st.set_page_config(page_title="EHS Automation Kit", layout="wide")
style.apply()
with st.container(key="app_header"):
    ui_kit.header_art()
    st.title("EHS Automation Kit")
    st.caption("ערכת אוטומציה לבטיחות בעבודה")
    st.caption(f"Mode: {get_settings().mode} (demo = saved fixtures, no API key needed)")

with st.expander(bi("About this kit", "על הערכה")):
    discover()[0][1]()

grouped = sections()
for page, role in zip(st.tabs([ROLES[r] for r in grouped]), grouped, strict=True):
    with page:
        tabs = grouped[role]
        ui_kit.tabs_caption()
        for container, (_title, render) in zip(st.tabs([t for t, _ in tabs]), tabs, strict=True):
            with container:
                render()
