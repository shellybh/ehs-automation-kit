"""Streamlit tab: report text or voice note -> structured Hebrew form with missing fields flagged."""
import json
import tempfile
from pathlib import Path

import streamlit as st

from app import labels as L
from app import rtl, ui_kit
from app.labels import REPORT_TYPES, bi
from common import approvals, clock, hebrew, llm
from common.config import get_settings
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
SOURCE = "m03_source_text"  # the text that was analysed; the box may be edited after that


def render() -> None:
    s = get_settings()
    ui_kit.title(L.NAME_INCIDENT_INTAKE,
                 "From a free-text report in Hebrew, Russian or Arabic to a full incident form "
                 "in Hebrew, quickly and easily",
                 "מדיווח חופשי בעברית, ברוסית או בערבית לטופס דיווח מלא בעברית, במהירות ובקלות")
    st.info("Support tool: the reporter's manager, then the safety officer, approve every report. "
            "Fields the model reports as missing are flagged and left empty. "
            "Compare the form with the report.")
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
            with ui_kit.model_call():
                st.session_state[KEY] = extract_incident(text, settings=s)
            st.session_state[SOURCE] = text.strip()
        except (llm.LLMError, TranscriptionError, ValueError) as e:  # incl. NameInOutputError
            st.session_state.pop(KEY, None)
            st.error(f"Could not analyze: {e}")

    inc = st.session_state.get(KEY)
    if inc is None:
        return
    if isinstance(inc, IncompleteReport):
        st.error(inc.message)
        with ui_kit.section("input", "Event date", "תאריך האירוע", "m03_date"):
            event_date = st.date_input("Event date", value=None, max_value=clock.today(),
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
    if words := hebrew.untranslated(inc):
        st.warning(f"**{bi('Needs translation', 'דורש תרגום')}**: {rtl.md_escape(', '.join(words))}. "
                   "Names not in Hebrew letters were not checked · "
                   "שמות שלא בכתיב עברי לא נבדקו")
    with ui_kit.section("result", "Draft form", "טיוטת הטופס", "m03_form"):
        st.markdown(f"**{bi('Description (Hebrew)', 'תיאור האירוע')}**")
        with rtl.block("m03_description"):
            st.markdown(rtl.md_escape(inc.description_he))
        st.html(WRAP_METRICS)
        with st.container(key="m03_metrics"):
            is_accident = inc.report_type == "accident"
            c0, c1, c2, c3, c4 = st.columns(5)
            for col, name, en, he, value in (
                    (c0, "type", "Report type", "סוג דיווח", REPORT_TYPES[inc.report_type]),
                    (c1, "level", "Severity" if is_accident else "Risk level",
                     "חומרה" if is_accident else "רמת סיכון", inc.level),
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
    staff = approvals.employees()
    with ui_kit.section("action", "Send for approval", "שליחה לאישור", "m03_submit"):
        reporter = st.selectbox("Who is reporting (demo, no login)", list(staff), index=None,
                                format_func=lambda i: f"{staff[i].name} ({i})", key="m03_reporter")
        if not st.button("Submit incident", key="m03_submit", type="primary"):
            return
        if reporter is None:
            st.warning("Choose who is reporting first.")
            return
        try:
            outcome = approvals.submit_incident(inc, reporter_id=reporter,
                                                source_text=st.session_state.get(SOURCE))
        except ValueError as e:  # the queue is busy
            st.error(str(e))
            return
        if outcome == "queued":
            manager = approvals.manager_of(reporter)
            first = approvals.person_name(manager)
            if manager and approvals.is_urgent(inc):
                first += f", {approvals.OFFICER} ({inc.level}: both at once)"
            st.success(f"Sent for approval to: {first}")
        elif outcome == "already_rejected":
            reason = approvals.rejection_reason(f"I-{approvals.incident_id_for(inc, reporter)}") or ""
            st.error("This incident was rejected; it cannot be submitted. "
                     f"Reason: {rtl.md_escape(reason)}")
        elif outcome == "already_approved":
            st.info("This incident was already approved.")
        else:
            st.info("This incident is already waiting for approval.")


def transcribe_upload(name: str, data: bytes) -> str:
    """Write the upload to a temp file, transcribe it, and always delete the file."""
    with tempfile.NamedTemporaryFile(suffix=Path(name).suffix, delete=False) as f:
        f.write(data)
    try:
        return transcribe_audio(f.name).text
    finally:
        Path(f.name).unlink(missing_ok=True)


def approved_sif_json() -> str:
    return _sif_json(*approvals.approved_incidents())


def render_sif_export() -> None:
    """Shown inside the Corrective actions tab: the SIF export of approved incidents."""
    n = len(approvals.approved_incidents())
    if n:
        with ui_kit.section("action", "Approved incidents", "אירועים שאושרו", "m03_approved"):
            st.download_button(f"Download SIF JSON of approved incidents ({n})",
                               data=approved_sif_json(), file_name="m03_approved_sif.json",
                               mime="application/json", key="m03_download")
            st.caption(f"Export format: {SCHEMA_ID}")


def _five_why(key: str, steps: list[str]) -> None:
    with rtl.block(key):
        for i, why in enumerate(steps, 1):
            st.markdown(f"{i}. {rtl.md_escape(why)}")


def _sif_json(*incidents) -> str:
    return json.dumps({"schema": SCHEMA_ID, "count": len(incidents),
                       "incidents": [to_sif(i) for i in incidents]}, ensure_ascii=False, indent=2)
