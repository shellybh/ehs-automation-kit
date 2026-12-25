from streamlit.testing.v1 import AppTest

from app import registry
from common import approvals


def test_m02_tab_registered_and_renders_in_demo(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    assert "Photo hazards · זיהוי מפגעים בתמונה" in [t for t, _ in registry.discover()]

    def app():
        from modules.m02_photo_hazards import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception


def analyzed_tab():
    def app():
        from modules.m02_photo_hazards import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    return at.button[0].click().run(timeout=30)  # Analyze photo


def test_photo_is_sent_for_approval_from_the_employee_tab(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = analyzed_tab()
    at.button(key="m02_submit").click().run()
    assert at.warning and approvals.waiting() == {}
    at.selectbox(key="m02_reporter").set_value("E003").run()
    at.button(key="m02_submit").click().run()
    assert not at.exception and not at.checkbox
    items = approvals.waiting()["E001"]
    assert items and all(approvals.image_path(i).exists() for i in items)
    assert any(approvals.person_name("E001") in s.value for s in at.success)


def test_resending_a_rejected_finding_shows_the_reason(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = analyzed_tab()
    at.selectbox(key="m02_reporter").set_value("E003").run()
    at.button(key="m02_submit").click().run()
    for item in approvals.waiting()["E001"]:
        approvals.reject(item.item_id, "manager", "לא ברור")
        approvals.reject(item.item_id, "officer", "כפול")
    at.button(key="m02_submit").click().run()
    assert not at.exception and approvals.waiting() == {}
    assert any("כפול" in e.value for e in at.error)
