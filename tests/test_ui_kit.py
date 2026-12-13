"""Design F helpers: section boxes, process strips, status cards, and no user text in st.html."""
from html import escape
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import registry, ui_kit

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
HOSTILE = '<img src=x onerror=alert(1)>'


def _html(at) -> list[str]:
    return [h.value if hasattr(h, "value") else str(h) for h in at.get("html")]


def test_helpers_escape_even_hostile_arguments():
    def app():
        from app import ui_kit
        with ui_kit.section("input", '<img src=x onerror=alert(1)>', "x", "t"):
            pass
        ui_kit.process_strip([('<img src=x onerror=alert(1)>', "x"), ("b", "y")])
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception
    html = "".join(_html(at))
    assert "<img" not in html and "&lt;img" in html


def test_helpers_reject_unknown_kinds_and_steps():
    with pytest.raises(ValueError):
        with ui_kit.section("nope", "a", "b", "k"):
            pass
    with pytest.raises(ValueError):
        ui_kit.status_card("nope", "a", "ב", 1, "k")


def test_section_and_card_keys_become_container_classes():
    def app():
        from app import ui_kit
        with ui_kit.section("result", "A", "ב", "demo"):
            ui_kit.status_card("over", "Overdue", "באיחור", 3, "demo")
    at = AppTest.from_function(app).run(timeout=30)
    assert not at.exception
    assert at.metric[0].value == "3"
    html = "".join(_html(at))
    assert "ehs-sec-blue" in html
    assert at.metric[0].label == "Overdue · באיחור"
    assert 'class="ehs-he" dir="rtl" lang="he">באיחור<' in html  # Hebrew on its own line




def test_m01_has_status_cards(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")

    def app():
        from modules.m01_compliance_dates import ui
        ui.render()
    at = AppTest.from_function(app).run(timeout=60)
    assert not at.exception
    assert [m.label for m in at.metric] == [
        "Overdue · באיחור", "Due within 30 days · תוך 30 יום", "Exceptions · חריגים"]
    src = open(ui_kit.__file__, encoding="utf-8").read()
    assert 'key=f"card_{kind}_{key}"' in src


def test_no_user_or_model_text_reaches_html_helpers():
    """Only code constants are passed to ui_kit: the arguments are string literals."""
    import ast
    from pathlib import Path
    root = Path(ui_kit.__file__).resolve().parents[1] / "modules"
    for path in root.glob("m0*/ui.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "section"
                    and getattr(node.func.value, "id", "") == "ui_kit"):
                kind, en, he, key = node.args[:4]
                assert isinstance(kind, ast.Constant) and isinstance(key, ast.Constant)
                for a in (en, he):
                    # a literal, or an f-string whose only fields are ints named n
                    if isinstance(a, ast.JoinedStr):
                        names = {v.value.id for v in a.values
                                 if isinstance(v, ast.FormattedValue)}
                        assert names <= {"n"}, (path.name, names)
                    else:
                        assert isinstance(a, ast.Constant), (path.name, ast.dump(a))


def _tab_html(render, monkeypatch) -> str:
    monkeypatch.setenv("EHS_MODE", "demo")
    at = AppTest.from_string(
        f"from {render.__module__} import {render.__name__} as r\nr()").run(timeout=60)
    assert not at.exception, render
    return "".join(_html(at))


def test_every_module_tab_has_a_process_strip_and_no_marked_step(monkeypatch):
    for tabs in registry.sections().values():
        for title, render in tabs:
            html = _tab_html(render, monkeypatch)
            assert "ehs-strip" in html and "ehs-step-human" not in html, title


def test_every_tab_draws_a_section_box(monkeypatch):
    for tabs in registry.sections().values():
        for title, render in tabs:
            assert "ehs-sec-head" in _tab_html(render, monkeypatch), title


def test_headings_put_hebrew_on_its_own_line_and_escape():
    out = ui_kit._stack_html("<b>Title</b>", "כותרת")
    assert out.count('class="ehs-en"') == 1 and out.count('class="ehs-he"') == 1
    assert "<b>" not in out and "&lt;b&gt;" in out
    assert " · " not in out  # no longer one line with a middle dot


def test_module_tabs_use_the_short_two_line_title():
    import pathlib
    for ui in pathlib.Path("modules").glob("*/ui.py"):
        text = ui.read_text(encoding="utf-8")
        assert "st.subheader(" not in text, ui
        assert "ui_kit.title(" in text or "ui_kit.subtitle(" in text, ui


def test_tab_heading_repeats_the_tab_name_and_adds_one_line(monkeypatch):
    """The heading at the top of each tab shows the same name as its tab button."""
    for tabs in registry.sections().values():
        for title, render in tabs:
            html = _tab_html(render, monkeypatch)
            en, he = title.split(" · ")
            assert f'class="ehs-en" dir="ltr">{escape(en)}<' in html, title
            assert f'lang="he">{escape(he)}<' in html, title
            # Hebrew first, English after it, in the same heading element (one line)
            assert html.index(f'lang="he">{escape(he)}<') < html.index(f'dir="ltr">{escape(en)}<'), title
            assert html.count('class="ehs-lede"') == 1, title


def test_process_strip_joins_separate_steps_with_arrows():
    def app():
        from app import ui_kit
        ui_kit.process_strip(ui_kit.INCIDENT)
    at = AppTest.from_function(app).run(timeout=30)
    html = "".join(_html(at))
    assert html.count('role="listitem"') == 4 and html.count('class="ehs-arrow"') == 3


def test_header_art_is_static():
    assert "<script" not in ui_kit.HEADER_SVG and "<text" not in ui_kit.HEADER_SVG
    from app import style
    assert "data:image/svg+xml,%3Csvg" in style.CSS and "__HEADER_ART__" not in style.CSS


def test_each_page_has_the_modules_caption_above_its_tabs(monkeypatch):
    monkeypatch.setenv("EHS_MODE", "demo")
    at = AppTest.from_file(APP).run(timeout=60)
    assert not at.exception
    assert "".join(_html(at)).count("מודולים לבחירתך") == 2
