from streamlit.testing.v1 import AppTest

from app import registry


def test_m02_tab_registered_and_renders_in_demo(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    assert "Photo hazards · זיהוי מפגעים בתמונה" in [t for t, _ in registry.discover()]

    def app():
        from modules.m02_photo_hazards import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception


def test_m02_approval_is_inside_the_corrective_actions_tab(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    from modules.m02_photo_hazards import ui
    from modules.m04_corrective_actions import ui as m04
    assert ui.ROLE == "employee" and m04.ROLE == "manager"
    assert m04.render_photo_approval is ui.render_approval

    def app():
        from modules.m02_photo_hazards import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.button[0].click().run(timeout=30)  # Analyze photo
    assert not at.exception
    assert not at.checkbox  # the employee page has no approve box or send button
    assert not [b for b in at.button if "Send" in b.label]

    def approval(ui_state=None):
        from modules.m02_photo_hazards import ui
        ui.render_approval()
    at2 = AppTest.from_function(approval)
    at2.session_state[ui.KEY] = at.session_state[ui.KEY]
    at2.run(timeout=30)
    assert not at2.exception
    assert at2.checkbox and [b for b in at2.button if "Send" in b.label]


def test_model_text_in_findings_is_escaped(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        import streamlit as st

        from common.schemas import Finding
        from modules.m02_photo_hazards import ui
        finding = Finding(finding_id="F1", image_ref="x.jpg", hazard="![x](http://e.test/a.png)",
                          risk_level="high", suggested_action="[click](http://e.test)")
        st.session_state[ui.KEY] = {"ref": "x.jpg", "findings": [finding], "unclear": []}
        ui.render_approval()
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception
    shown = " ".join(m.value for m in at.markdown)
    assert "![x](" not in shown and "[click](" not in shown
