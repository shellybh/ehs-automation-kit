import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import registry

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_app_starts_without_key(monkeypatch):
    for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    at = AppTest.from_file(APP).run(timeout=30)
    assert not at.exception
    assert len(at.tabs) >= 1
    assert "demo" in " ".join(m.value for m in at.caption).lower()


def test_discover_skips_modules_not_built_yet():
    # wave 0: no module has a ui.py yet, so only the placeholder tab exists
    tabs = registry.discover()
    assert tabs[0][0] == "Overview"


def test_discover_loads_a_module_ui(tmp_path, monkeypatch):
    pkg = tmp_path / "fake_mod"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "ui.py").write_text("TITLE = 'Fake'\ndef render():\n    pass\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(registry, "MODULE_UIS", ["fake_mod.ui", "nope.ui"])
    titles = [t for t, _ in registry.discover()]
    assert titles == ["Overview", "Fake"]


def test_sections_group_tabs_by_role():
    grouped = registry.sections()
    assert list(grouped) == ["employee", "manager"]
    assert [t for t, _ in grouped["employee"]] == [
        "Photo hazards · זיהוי מפגעים בתמונה", "Incident intake · דיווח על אירוע"]
    assert [t for t, _ in grouped["manager"]] == [
        "Checks and training due · מועדי בדיקות והדרכות",
        "Corrective actions · פעולות מתקנות", "Toolbox talk · שיחת בטיחות"]


def test_every_tab_title_is_bilingual_and_has_no_module_prefix():
    titles = [t for tabs in registry.sections().values() for t, _ in tabs]
    titles += list(registry.ROLES.values()) + [m.TITLE for m in registry._modules()]
    assert len(titles) >= 8
    for title in titles:
        en, sep, he = title.partition(" · ")
        assert sep and en.strip() and re.search(r"[א-ת]", he), title
        assert not title.lower().startswith("m0"), title


def test_app_has_two_pages_with_tabs_inside(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = AppTest.from_file(APP).run(timeout=60)
    assert not at.exception
    labels = [t.label for t in at.tabs]
    assert labels[0] == "For employees · לעובדים" and "For managers · למנהלים" in labels
    assert (labels.index("Incident intake · דיווח על אירוע")
            < labels.index("For managers · למנהלים")
            < labels.index("Toolbox talk · שיחת בטיחות"))
    assert len(labels) == 2 + 2 + 3  # photo approval is inside Corrective actions
