"""Streamlit tab: the employee uploads a photo, sees the draft findings and sends them for
approval (the direct manager, then the safety officer: app/approval_ui.py)."""
from pathlib import Path

import streamlit as st

from app import labels as L
from app import rtl, ui_kit
from app.labels import bi
from common import approvals, llm
from common.config import get_settings
from modules.m02_photo_hazards.analyze import analyze_image
from modules.m02_photo_hazards.imaging import downscale

TITLE = L.PHOTO_HAZARDS
ROLE = "employee"
IMG_DIR = Path(__file__).parent / "eval_images"
KEY = "m02_findings"


def render() -> None:
    s = get_settings()
    ui_kit.title(L.NAME_PHOTO_HAZARDS,
                 "Upload a photo from the safety walk and get a fast, automatic analysis "
                 "of the hazard",
                 "מעלים תמונה מסיור הבטיחות ומקבלים ניתוח מהיר ואוטומטי של המפגע")
    ui_kit.process_strip(ui_kit.PHOTO)
    st.info("Support tool: the reporter's manager, then the safety officer, approve every finding. "
            "Only approved findings become corrective actions.")
    if s.mode == "demo":
        st.warning("Demo mode: findings are hand-written fixtures for the 8 eval images, "
                   "not model output. Uploaded photos need live mode and an API key.")

    names = sorted(p.name for p in IMG_DIR.glob("img*.jpg"))
    with ui_kit.section("input", "Your photo", "התמונה שלך", "m02_photo"):
        upload = st.file_uploader("Upload a photo (jpg/png)", type=["jpg", "jpeg", "png"])
        pick = st.selectbox("...or pick an eval image", names)
        if upload is not None:
            data, ref = upload.getvalue(), upload.name
        else:
            data, ref = (IMG_DIR / pick).read_bytes(), pick
        st.image(data, caption=ref, width=480)
        analyze = st.button("Analyze photo", type="primary")

    if analyze:
        try:
            with ui_kit.model_call():
                findings, unclear = analyze_image(data, ref, settings=s)
            st.session_state[KEY] = {"ref": ref, "findings": findings, "unclear": unclear,
                                     "image": downscale(data)}
        except llm.LLMError as e:
            st.session_state.pop(KEY, None)
            st.error(f"Could not analyze: {e}")

    state = st.session_state.get(KEY)
    if not state:
        return
    for note in state["unclear"]:
        st.caption(f"Model could not assess: {rtl.md_escape(note)}")
    if not state["findings"]:
        st.success("No hazards reported for this photo.")
        return

    with ui_kit.section("result", "Findings", "ממצאים", "m02_findings"):
        st.write(bi(f"Findings for {state['ref']}", f"ממצאים עבור {state['ref']}"))
        for f in state["findings"]:
            st.write(_finding_md(f))
    _submit_section(state)


def _submit_section(state: dict) -> None:
    staff = approvals.employees()
    with ui_kit.section("action", "Send for approval", "שליחה לאישור", "m02_send"):
        reporter = st.selectbox("Who is reporting (demo, no login)", list(staff), index=None,
                                format_func=lambda i: f"{staff[i].name} ({i})", key="m02_reporter")
        if not st.button("Send for approval", key="m02_submit", type="primary"):
            return
        if reporter is None:
            st.warning("Choose who is reporting first.")
            return
        try:
            outcomes = approvals.submit_findings(state["findings"], reporter, state["image"])
        except ValueError as e:  # the queue is busy
            st.error(str(e))
            return
        queued, urgent, waiting, approved = 0, 0, 0, 0
        for f, outcome in zip(state["findings"], outcomes):
            if outcome == "queued":
                queued += 1
                urgent += approvals.is_urgent(f)
            elif outcome == "already_rejected":
                reason = approvals.rejection_reason(f"F-{f.finding_id}") or ""
                st.error(f"Rejected earlier: {rtl.md_escape(f.hazard)}. "
                         f"Reason: {rtl.md_escape(reason)}")
            elif outcome == "already_approved":
                approved += 1
            else:
                waiting += 1
        if queued:
            manager = approvals.manager_of(reporter)
            first = f"{approvals.person_name(manager)} ({queued} finding(s))"
            if manager and urgent:
                first += f", {approvals.OFFICER} ({urgent} critical, at once)"
            st.success(f"Sent for approval to: {first}")
        if waiting:
            st.info(f"{waiting} finding(s) are already waiting for approval.")
        if approved:
            st.info(f"{approved} finding(s) were already approved.")


def _finding_md(f) -> str:
    # model text is untrusted: the bold comes from here only
    return (f"**{rtl.md_escape(f.hazard)}** ({f.risk_level})  \n"
            f"Action: {rtl.md_escape(f.suggested_action)}")
