"""A form the model could not fully translate still reaches the approvers, with a warning."""
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from common import approvals
from common.schemas import Incident
from modules.m03_incident_intake import sif_export, ui

HEBREW = Incident(incident_id="M03-tr", occurred_on=date(2026, 11, 24), reported_on=date(2026, 11, 25),
                  language="ar", description_he="עובד החליק ונפל", location="מעבר הייצור",
                  report_type="accident", severity="minor", category="slip",
                  five_why=["עובדה מהדיווח: כתם שמן"], routed_to="Line Supervisor")
ARABIC = HEBREW.model_copy(update={"location": "ممر الإنتاج"})


@pytest.fixture(autouse=True)
def demo(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")


def approval_screen():
    from app import approval_ui
    approval_ui.render()


def report_screen():
    from modules.m03_incident_intake import ui
    ui.render()


def warnings(at) -> str:
    assert not at.exception
    return " ".join(w.value for w in at.warning)


@pytest.mark.parametrize("incident, shown", [(ARABIC, True), (HEBREW, False)])
def test_approval_card_warns_about_words_left_in_arabic(incident, shown):
    approvals.submit_incident(incident)
    text = warnings(AppTest.from_function(approval_screen).run(timeout=30))
    assert ("דורש תרגום" in text) == shown and ("الإنتاج" in text) == shown


def test_report_form_warns_and_can_still_be_sent(monkeypatch):
    monkeypatch.setattr(ui, "extract_incident", lambda text, settings=None: ARABIC)
    at = AppTest.from_function(report_screen).run(timeout=30)
    at.button(key="m03_analyze").click().run(timeout=30)
    assert "דורש תרגום" in warnings(at)
    assert at.button(key="m03_submit")


def test_sif_record_that_needs_translation_needs_review():
    assert sif_export.to_sif(ARABIC)["needs_review"] is True
    assert sif_export.to_sif(HEBREW)["needs_review"] is False
