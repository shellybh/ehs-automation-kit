"""Streamlit tab: report text or voice note -> structured Hebrew form with missing fields flagged."""
import json
import tempfile
from datetime import date
from pathlib import Path

import streamlit as st

from app import labels as L
from app import rtl, ui_kit
from app.labels import bi
from common import llm
from common.config import get_settings
from modules.m03_incident_intake import approval, store
from modules.m03_incident_intake.extract import HYPOTHESIS, IncompleteReport, extract_incident
from modules.m03_incident_intake.sif_export import SCHEMA_ID, to_sif
from modules.m03_incident_intake.transcribe import TranscriptionError, transcribe_audio

TITLE = L.INCIDENT_INTAKE
ROLE = "employee"
# st.metric cuts long values with an ellipsis; let a long role name wrap instead
WRAP_METRICS = """<style>
.st-key-m03_metrics [data-testid="stMetricValue"], .st-key-m03_metrics [data-testid="stMetricValue"] * {
  white-space: normal; overflow: visible; text-overflow: clip; }
</style>"""
INPUTS = Path(__file__).resolve().parents[2] / "fixtures" / "m03_incident_intake" / "inputs"
KEY = "m03_incident"


def render() -> None:
    s = get_settings()
    ui_kit.title(L.NAME_INCIDENT_INTAKE,
                 "From a free-text report in Hebrew, Russian or Arabic to a full incident form "
                 "in Hebrew, quickly and easily",
                 "מדיווח חופשי בעברית, ברוסית או בערבית לטופס דיווח מלא בעברית, במהירות ובקלות")
    st.info("Support tool: the reporter's manager approves every report. Fields the report does not "
            "state are flagged as missing, never guessed.")
    if s.mode == "demo":
        st.warning("Demo mode: the form comes from hand-written fixtures for the sample reports, "
                   "not from a model. New text or audio needs live mode and an API key.")
    ui_kit.process_strip(ui_kit.INCIDENT)

    names = sorted(p.stem for p in INPUTS.glob("*.txt"))
    with ui_kit.section("input", "The report", "הדיווח", "m03_report"):
        pick = st.selectbox("Sample report", names)
        sample = (INPUTS / f"{pick}.txt").read_text(encoding="utf-8").strip()
        audio = st.file_uploader("...or upload a voice note (untested; needs faster-whisper, live use)",
                                 type=["wav", "mp3", "m4a", "ogg"])
        text = st.text_area("Report text", value=sample, key=f"text_{pick}", height=120)
        analyze = st.button("Analyze report", key="m03_analyze", type="primary")

    if analyze:
        try:
            if audio is not None:
                text = transcribe_upload(audio.name, audio.getvalue())
                st.caption(f"Transcript: {text}")
            st.session_state[KEY] = extract_incident(text, settings=s)
        except (llm.LLMError, TranscriptionError, ValueError) as e:  # incl. NameInOutputError
            st.session_state.pop(KEY, None)
            st.error(f"Could not analyze: {e}")

    inc = st.session_state.get(KEY)
    if inc is None:
        return
    if isinstance(inc, IncompleteReport):
        st.error(inc.message)
        with ui_kit.section("input", "Event date", "תאריך האירוע", "m03_date"):
            event_date = st.date_input("Event date", value=None, max_value="today",
                                       key="m03_event_date")
            if st.button("Add event date", key="m03_add_date", type="primary"):
                if event_date is None:
                    st.warning("Pick the date first.")
                else:
                    try:
                        st.session_state[KEY] = inc.complete(event_date)
                    except ValueError as e:
                        st.error(str(e))
                    else:
                        st.rerun()
        return
    if inc.missing_fields:
        st.warning("Missing in the report (ask the reporter): " + ", ".join(inc.missing_fields))
    with ui_kit.section("result", "Draft form", "טיוטת הטופס", "m03_form"):
        st.markdown(f"**{bi('Description (Hebrew)', 'תיאור האירוע')}**")
        with rtl.block("m03_description"):
            st.markdown(rtl.md_escape(inc.description_he))
        st.html(WRAP_METRICS)
        with st.container(key="m03_metrics"):
            c1, c2, c3, c4 = st.columns(4)
            for col, name, en, he, value in (
                    (c1, "severity", "Severity", "חומרה", inc.severity),
                    (c2, "category", "Category", "קטגוריה", inc.category),
                    (c3, "routed", "Routed to", "הועבר אל", inc.routed_to),
                    (c4, "location", "Location", "מיקום", inc.location or "MISSING")):
                with col:
                    ui_kit.status_card("found", en, he, value, f"m03_{name}")
        st.write(f"Event date: {inc.occurred_on} | Reported on: {inc.reported_on}")
        st.write(f"5 Why (draft; '{HYPOTHESIS}' marks a model proposal, not a finding):")
        _five_why("m03_why", inc.five_why)
    _submit_section(inc)


def _submit_section(inc) -> None:
    staff = approval.employees()
    with ui_kit.section("action", "Send for approval", "שליחה לאישור", "m03_submit"):
        reporter = st.selectbox("Who is reporting (demo, no login)", list(staff), index=None,
                                format_func=lambda i: f"{staff[i].name} ({i})", key="m03_reporter")
        if not st.button("Submit incident", key="m03_submit", type="primary"):
            return
        if reporter is None:
            st.warning("Choose who is reporting first.")
            return
        outcome = store.add_pending(inc, reporter_id=reporter)
        if outcome == "queued":
            manager = approval.owner_name(approval.manager_of(reporter))
            st.success(f"Sent for approval to: {manager}")
        elif outcome == "already_rejected":
            st.error("This incident was rejected; it cannot be submitted.")
        else:
            st.info("This incident was already submitted.")


def transcribe_upload(name: str, data: bytes) -> str:
    """Write the upload to a temp file, transcribe it, and always delete the file."""
    with tempfile.NamedTemporaryFile(suffix=Path(name).suffix, delete=False) as f:
        f.write(data)
    try:
        return transcribe_audio(f.name).text
    finally:
        Path(f.name).unlink(missing_ok=True)


def approved_sif_json() -> str:
    return _sif_json(*store.list_approved())


def render_approval() -> None:
    """Shown inside the Corrective actions tab: approvals, then the SIF export of approved ones."""
    ui_kit.subtitle("Incidents from workers", "אירועים מהעובדים")
    _pending_section()
    _approved_section()


def _approved_section() -> None:
    n = len(store.list_approved())
    if n:
        with ui_kit.section("action", "Approved incidents", "אירועים שאושרו", "m03_approved"):
            st.download_button(f"Download SIF JSON of approved incidents ({n})",
                               data=approved_sif_json(), file_name="m03_approved_sif.json",
                               mime="application/json", key="m03_download")
            st.caption(f"Export format: {SCHEMA_ID}")


def _pending_section() -> None:
    """Each approver (the reporter's manager, or the officer) sees only their own incidents."""
    pending = store.list_pending()
    if not pending:
        st.caption("No incidents are waiting for approval.")
        return
    mine: dict[str, list] = {}  # "" = the safety officer
    for p in pending:
        mine.setdefault(approval.approver_id(p.incident_id) or "", []).append(p)
    n = len(pending)
    with ui_kit.section("action", f"Waiting for approval: {n}",
                        f"ממתינים לאישור: {n}", "m03_pending"):
        approver = st.selectbox(
            "Approver (demo, no login)", sorted(mine), key="m03_approver",
            format_func=lambda i: f"{approval.owner_name(i or None)} ({len(mine[i])})")
        for p in mine[approver]:
            _pending_incident(p)


def _pending_incident(p) -> None:
    reporter = store.reporter_of(p.incident_id)
    with st.expander(f"{p.incident_id} | {p.occurred_on} | {p.severity} | {p.category}",
                     expanded=True):
        with rtl.block(f"m03_description_{p.incident_id}"):
            st.markdown(rtl.md_escape(p.description_he))
        st.write(f"Location: {p.location or 'MISSING'} | Routed to: {p.routed_to} "
                 f"| Reported on: {p.reported_on}")
        if reporter:
            st.write(f"{bi('Reported by', 'דיווח של')}: {approval.owner_name(reporter)}")
        if p.missing_fields:
            st.warning("Missing: " + ", ".join(p.missing_fields))
        _five_why(f"m03_why_{p.incident_id}", p.five_why)
        action = st.text_input(bi("Corrective action", "פעולה מתקנת"),
                               key=f"m03_action_{p.incident_id}")
        due = st.date_input(bi("Due date", "תאריך יעד"), value=None,
                            min_value=date.today(), key=f"m03_due_{p.incident_id}")
        c1, c2 = st.columns(2)
        if c1.button("Approve", key=f"m03_ok_{p.incident_id}", type="primary"):
            if not action.strip() or due is None:
                st.warning("Write the corrective action and pick a due date first.")
            else:
                approval.approve(p.incident_id, action, due)
                st.rerun()
        if c2.button("Reject", key=f"m03_no_{p.incident_id}"):
            store.reject(p.incident_id)
            st.rerun()


def _five_why(key: str, steps: list[str]) -> None:
    with rtl.block(key):
        for i, why in enumerate(steps, 1):
            st.markdown(f"{i}. {rtl.md_escape(why)}")


def _sif_json(*incidents) -> str:
    return json.dumps({"schema": SCHEMA_ID, "count": len(incidents),
                       "incidents": [to_sif(i) for i in incidents]}, ensure_ascii=False, indent=2)
