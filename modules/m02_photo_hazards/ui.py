"""Streamlit tab: the employee uploads a photo and sees the findings. The officer's part
(render_approval: approve or delete each finding, send it to the m04 queue) is drawn inside the
corrective-actions tab on the manager page, where those actions are tracked."""
from datetime import date
from pathlib import Path

import streamlit as st

from app import labels as L
from app import rtl, ui_kit
from app.labels import bi
from common import llm
from common.action_queue import default_due_date, default_queue_path
from common.config import get_settings
from modules.m02_photo_hazards.action_queue import enqueue_approved
from modules.m02_photo_hazards.analyze import analyze_image

TITLE = L.PHOTO_HAZARDS
ROLE = "employee"
IMG_DIR = Path(__file__).parent / "eval_images"
KEY = "m02_findings"
ORDER = ["low", "medium", "high", "critical"]


def render() -> None:
    s = get_settings()
    ui_kit.title(L.NAME_PHOTO_HAZARDS,
                 "Upload a photo from the safety walk and get a fast, automatic analysis "
                 "of the hazard",
                 "מעלים תמונה מסיור הבטיחות ומקבלים ניתוח מהיר ואוטומטי של המפגע")
    ui_kit.process_strip(ui_kit.PHOTO)
    st.info("Support tool: the safety officer approves or deletes every finding on the manager page "
            "(Corrective actions tab). Only approved findings go to the corrective-action queue.")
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
            findings, unclear = analyze_image(data, ref, settings=s)
            st.session_state[KEY] = {"ref": ref, "findings": findings, "unclear": unclear}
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
        st.caption("Waiting for the safety officer: see the manager page, tab Corrective actions.")


def _finding_md(f) -> str:
    # model text is untrusted: the bold comes from here only
    return (f"**{rtl.md_escape(f.hazard)}** ({f.risk_level})  \n"
            f"Action: {rtl.md_escape(f.suggested_action)}")


def render_approval() -> None:
    """The officer's part, drawn inside the corrective-actions tab (modules/m04_corrective_actions)."""
    ui_kit.subtitle("New findings from photos", "ממצאים חדשים מתמונות")
    state = st.session_state.get(KEY)
    if not state:
        st.info("No photo analyzed yet. Analyze a photo on the employee page, tab Photo hazards.")
        return
    if not state["findings"]:
        st.success("No hazards reported for this photo.")
        return

    with ui_kit.section("action", "Approve findings",
                        "אישור ממצאים", "m02_decide"):
        st.write(bi(f"Findings for {state['ref']}", f"ממצאים עבור {state['ref']}"))
        for f in list(state["findings"]):
            c1, c2, c3 = st.columns([6, 1, 1])
            c1.write(_finding_md(f))
            f.approved_by_officer = c2.checkbox("Approve", value=f.approved_by_officer,
                                                key=f"ap_{f.finding_id}")
            if c3.button("Delete", key=f"del_{f.finding_id}"):
                state["findings"].remove(f)
                st.rerun()

    approved = [f for f in state["findings"] if f.approved_by_officer]
    with ui_kit.section("input", "Owner and due date", "אחראי ותאריך יעד", "m02_owner"):
        owner = st.text_input("Action owner", value="")
        worst = max((f.risk_level for f in approved), key=ORDER.index, default="medium")
        due = st.date_input("Due date", value=default_due_date(worst), min_value=date.today())
    with ui_kit.section("action", "Send to the queue", "שליחה לתור", "m02_send"):
        if st.button(f"Send {len(approved)} approved finding(s) to the m04 queue", type="primary"):
            if not approved:
                st.warning("Nothing approved yet.")
            elif not owner.strip():
                st.warning("Enter an action owner first.")
            else:
                n = enqueue_approved(state["findings"], owner.strip(), due)
                st.success(f"{n} new action(s) written to {default_queue_path().name} "
                           f"({len(approved) - n} already queued).")

