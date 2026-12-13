"""Hebrew renders right to left; model text stays text (no HTML, images or links)."""
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from app import registry, rtl
from common.schemas import Incident
from modules.m03_incident_intake import store, ui
from modules.m05_toolbox_talk import ui as talk_ui
from modules.m05_toolbox_talk.talk import TalkPoint, TalkSection, ToolboxTalk

HOSTILE = '<img src=x onerror=alert(1)> ![p](http://e.invalid/a.png) [l](javascript:1) שלום'
INCIDENT = Incident(incident_id="M03-test", occurred_on=date(2026, 12, 1), reported_on=date(2026, 12, 2),
                    language="he", description_he=f"תיאור {HOSTILE}", severity="minor", category="slip",
                    five_why=[f"סיבה {HOSTILE}"], routed_to="Maintenance Technician")


@pytest.fixture(autouse=True)
def demo(monkeypatch, tmp_path):
    monkeypatch.setenv("EHS_MODE", "demo")
    monkeypatch.setattr(store, "default_store_path", lambda: tmp_path / "m03_incidents.jsonl")


def assert_safe(at, marker: str, count: int):
    shown = [m for m in at.markdown if marker in m.value]
    assert len(shown) == count
    for m in shown:
        assert not m.proto.allow_html
        assert rtl.md_escape(HOSTILE) in m.value and HOSTILE not in m.value
    assert not [m for m in at.markdown if m.proto.allow_html]


def test_md_escape_neutralises_html_images_and_links():
    out = rtl.md_escape(HOSTILE)
    for raw in ("<img", "![", "](", "<", ">"):
        assert raw not in out.replace("\\" + raw, "")
    assert rtl.md_escape("שלום, מה קרה?\n\nבדקו.") == "שלום, מה קרה?\n\nבדקו\\."


def test_css_is_static_and_scoped_to_rtl_containers():
    assert "direction: rtl" in rtl.CSS and "st-key-rtl_" in rtl.CSS


def test_m05_talk_is_escaped(monkeypatch):
    point = TalkPoint(key_he=f"מפתח {HOSTILE}", text_he=f"שיחה {HOSTILE}")
    talk = ToolboxTalk.model_construct(
        title_he=f"כותרת {HOSTILE}", questions_he=[f"שאלה {HOSTILE}"] * 3,
        sections=[TalkSection(heading_he=f"נושא {HOSTILE}", points=[point, point])] * 2)
    monkeypatch.setattr(talk_ui, "make_talk", lambda month, settings=None: talk)

    def app():
        from modules.m05_toolbox_talk import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.button(key="m05_write").click().run(timeout=30)
    assert not at.exception and not at.error
    assert_safe(at, "שלום", 1)


def test_m03_form_is_escaped(monkeypatch):
    monkeypatch.setattr(ui, "extract_incident", lambda text, settings=None: INCIDENT)

    def app():
        from modules.m03_incident_intake import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=30)
    at.button(key="m03_analyze").click().run(timeout=30)
    assert not at.exception
    assert_safe(at, "שלום", 2)  # description and one 5 Why step


def test_m03_pending_incident_is_escaped():
    store.add_pending(INCIDENT)

    def app():
        from modules.m03_incident_intake import ui
        ui.render_approval()
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception
    assert_safe(at, "שלום", 2)


def test_overview_describes_the_five_tabs():
    def app():
        from app import registry
        registry.discover()[0][1]()
    at = AppTest.from_function(app).run(timeout=30)
    text = " ".join(m.value for m in at.markdown)
    assert "when it is built" not in text
    for title, _ in registry.discover()[1:]:
        assert title in text
