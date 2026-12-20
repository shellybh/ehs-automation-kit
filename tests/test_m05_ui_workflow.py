"""m05 Streamlit tab, tab registry and the monthly GitHub Action (structure only, nothing runs)."""
import importlib.util
from datetime import timedelta
from pathlib import Path

import yaml
from streamlit.testing.v1 import AppTest

from app import registry
from common import approvals, clock
from common.schemas import Finding

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "m05_monthly.yml"
README = ROOT / "modules" / "m05_toolbox_talk" / "README.md"
# scripts/ is not a package: load the checker by path, as tests/test_ci.py does
_spec = importlib.util.spec_from_file_location(
    "check_readme_sections", ROOT / "scripts" / "check_readme_sections.py")
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)


def test_tab_is_registered():
    assert "Toolbox talk · שיחת בטיחות" in [title for title, _ in registry.discover()]


def test_tab_renders_and_writes_the_demo_talk(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        from modules.m05_toolbox_talk import ui
        ui.render()

    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception
    at.button(key="m05_write").click().run(timeout=30)
    assert not at.exception and not at.error
    assert any("2026-11" in m.value for m in at.markdown)


def test_tab_shows_no_incident_note_for_an_empty_month(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        from modules.m05_toolbox_talk import ui
        ui.render()

    at = AppTest.from_function(app).run(timeout=30)
    at.text_input(key="m05_month").set_value("2026-12").run(timeout=30)
    at.button(key="m05_write").click().run(timeout=30)
    assert not at.exception and not at.error
    assert any("לא נכתב" in m.value for m in at.markdown)


def test_monthly_action_is_scheduled_and_has_no_secrets():
    text = WF.read_text(encoding="utf-8")
    wf = yaml.safe_load(text)
    on = wf.get("on", wf.get(True))  # PyYAML reads the bare key `on` as True
    assert [s["cron"] for s in on["schedule"]] == ["0 6 1 * *"]
    assert "modules.m05_toolbox_talk" in text and "3.12" in text
    assert "secrets." not in text and "API_KEY" not in text


def test_m05_readme_has_required_sections_and_disclaimer():
    text = README.read_text(encoding="utf-8")
    assert checker.missing_sections(text) == []
    assert "Demo data only" in text and "hand-written" in text


def approve_finding():
    approvals.submit_finding(Finding(finding_id="img01-aaaa-01", image_ref="img01.jpg",
                                     hazard="exposed cable", risk_level="high",
                                     suggested_action="x"), None)
    approvals.approve("F-img01-aaaa-01", "officer", "replace it", approvals.OFFICER,
                      clock.today() + timedelta(days=7))


def m05_tab():
    def app():
        from modules.m05_toolbox_talk import ui
        ui.render()
    return AppTest.from_function(app).run(timeout=30)


def test_demo_default_month_stays_november(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    approve_finding()
    assert m05_tab().text_input(key="m05_month").value == "2026-11"


def test_events_table_shows_an_approved_finding_in_demo(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    approve_finding()
    at = m05_tab()
    at.text_input(key="m05_month").set_value(clock.today().strftime("%Y-%m")).run(timeout=30)
    assert not at.exception
    table = at.dataframe[0].value
    assert any("Photo finding" in s for s in table["source"])
    assert list(table.columns) == ["date", "source", "level", "category"]
    assert "exposed cable" not in table.to_string()


def test_bad_month_shows_an_error_not_a_crash(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = m05_tab()
    at.text_input(key="m05_month").set_value("2026-13").run(timeout=30)
    assert not at.exception and at.error
