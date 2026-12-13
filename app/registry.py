"""Tab registry. A module adds a tab by creating modules/<mNN_name>/ui.py with
TITLE (str), ROLE ("employee" or "manager") and render() (draws the tab).
The app picks up every ui.py listed here that exists; modules not built
yet are skipped."""
import importlib
import importlib.util
from collections.abc import Callable

import streamlit as st

from app import labels as L

ROLES = {"employee": L.EMPLOYEES, "manager": L.MANAGERS}
MODULE_UIS = [
    "modules.m01_compliance_dates.ui",
    "modules.m02_photo_hazards.ui",
    "modules.m03_incident_intake.ui",
    "modules.m04_corrective_actions.ui",
    "modules.m05_toolbox_talk.ui",
]


def _overview() -> None:
    st.write("Five small EHS automations on a fictional plant, on two pages:")
    st.markdown(
        f"**{L.EMPLOYEES}**\n"
        f"- **{L.PHOTO_HAZARDS}:** a safety-walk photo to draft findings (approved on the "
        "manager page, tab Corrective actions).\n"
        f"- **{L.INCIDENT_INTAKE}:** a Hebrew, Arabic or Russian report to a structured Hebrew "
        "form, approved by the reporter's manager.\n\n"
        f"**{L.MANAGERS}**\n"
        f"- **{L.COMPLIANCE}:** due and overdue medical checks and training "
        "(Python rules, no AI).\n"
        f"- **{L.CORRECTIVE}:** incident approval (by the direct manager) and photo "
        "findings into the action queue; "
        "overdue escalation and the hierarchy-of-controls level of each action.\n"
        f"- **{L.TOOLBOX}:** the month's incidents to a 5-minute talk and 3 questions.")
    st.info("Support tool for the safety officer, not a substitute for a professional decision.")


def _modules() -> list:
    mods = []
    for path in MODULE_UIS:
        try:
            found = importlib.util.find_spec(path) is not None
        except ModuleNotFoundError:  # parent package does not exist yet
            found = False
        if found:
            mods.append(importlib.import_module(path))
    return mods


def discover() -> list[tuple[str, Callable[[], None]]]:
    """Overview plus the main tab of every module (flat list)."""
    return [("Overview", _overview)] + [(m.TITLE, m.render) for m in _modules()]


def sections() -> dict[str, list[tuple[str, Callable[[], None]]]]:
    """The module tabs grouped by role, in the order of ROLES. Roles with no tab are left out."""
    out: dict[str, list[tuple[str, Callable[[], None]]]] = {r: [] for r in ROLES}
    for m in _modules():
        out[getattr(m, "ROLE", "employee")].append((m.TITLE, m.render))
    return {r: tabs for r, tabs in out.items() if tabs}
