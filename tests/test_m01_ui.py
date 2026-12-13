from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import registry

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_m01_tab_is_registered():
    assert "Checks and training due · מועדי בדיקות והדרכות" in [t for t, _ in registry.discover()]


def test_m01_tab_renders_without_key(monkeypatch):
    for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    at = AppTest.from_file(APP).run(timeout=60)
    assert not at.exception
    assert len(at.dataframe) >= 2  # due/overdue table and exceptions table


def test_m01_tab_has_column_filters_and_filtering_works(monkeypatch):
    for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)

    def app():
        from modules.m01_compliance_dates import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=60)
    assert not at.exception
    keys = {m.key for m in at.multiselect}
    assert {"m01_due_filter_name", "m01_due_filter_status"} <= keys
    assert at.multiselect(key="m01_due_filter_status").label == "Status · סטטוס"
    assert at.multiselect(key="m01_due_filter_check_type").label == "Type · סוג"
    before = len(at.dataframe[0].value)
    at.multiselect(key="m01_due_filter_status").set_value(["Overdue · באיחור"]).run(timeout=60)
    assert not at.exception
    after = at.dataframe[0].value
    assert 0 < len(after) <= before and set(after["status"]) == {"Overdue · באיחור"}
    assert "requirement" in at.dataframe[1].value.columns  # exceptions table has the name


def test_m01_tables_show_readable_values_and_the_mail_preview_is_keyed(monkeypatch):
    def app():
        from modules.m01_compliance_dates import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=60)
    assert not at.exception
    due = at.dataframe[0].value
    assert set(due["check_type"]) <= {"Medical check · בדיקה רפואית", "Training · הדרכה"}
    assert "medical_check" not in set(due["check_type"])
    # the e-mail sits in a keyed container, and the CSS shrinks headings only inside it
    from app import style
    from modules.m01_compliance_dates import ui
    src = open(ui.__file__, encoding="utf-8").read()
    assert 'st.container(key="m01_mail_preview")' in src
    assert ".st-key-m01_mail_preview h1" in style.CSS


def test_readable_keeps_unknown_codes_and_does_not_change_the_input():
    import pandas as pd

    from modules.m01_compliance_dates import ui
    raw = pd.DataFrame({"status": ["overdue", "weird"], "issue": ["missing date", "x"]})
    shown = ui.readable(raw)
    assert list(shown["status"]) == ["Overdue · באיחור", "weird"]
    assert list(shown["issue"]) == ["Missing date · תאריך חסר", "x"]
    assert list(raw["status"]) == ["overdue", "weird"]
