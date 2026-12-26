"""A busy model provider (HTTP 429 / 5xx): a person at the screen is told what is happening and does
not wait for minutes. Evals keep the long waits. No network: the provider call is replaced."""
import time
from types import SimpleNamespace

import pytest
from pydantic import BaseModel
from streamlit.testing.v1 import AppTest

from app import ui_kit
from common import llm
from common.config import Settings

BUTTONS = {"modules.m02_photo_hazards.ui": "Analyze photo",
           "modules.m03_incident_intake.ui": "Analyze report",
           "modules.m04_corrective_actions.ui": "Check 25 actions",
           "modules.m05_toolbox_talk.ui": "Write talk"}
LIVE = Settings(mode="live", gemini_model="g", gemini_key="k")


class Out(BaseModel):
    label: str


class Busy(Exception):
    code = 429


@pytest.fixture
def busy(monkeypatch):
    """The provider is always busy. Returns the waits that were asked for."""
    waits = []

    def call(*args):
        raise Busy("secret-detail")
    monkeypatch.setattr(llm, "_call_gemini", call)
    # only llm.py's clock: Streamlit's own test runner also sleeps
    monkeypatch.setattr(llm, "time", SimpleNamespace(sleep=waits.append, monotonic=time.monotonic))
    return waits


def test_the_evals_keep_the_long_waits(busy):
    with pytest.raises(llm.LLMError):
        llm.generate("m", "n", Out, "p", settings=LIVE)
    assert busy == list(llm.BUSY_WAITS_SECONDS)


def test_other_waits_hold_only_inside_the_block_and_are_announced(busy):
    said = []
    with llm.busy_waits((1, 2), said.append):
        with pytest.raises(llm.LLMError):
            llm.generate("m", "n", Out, "p", settings=LIVE)
    assert busy == said == [1, 2]
    with pytest.raises(llm.LLMError):
        llm.generate("m", "n", Out, "p", settings=LIVE)
    assert busy[2:] == list(llm.BUSY_WAITS_SECONDS)


def test_the_error_says_the_model_is_busy_and_to_try_later(busy):
    with pytest.raises(llm.LLMError, match="busy.*429.*try again") as e:
        llm.generate("m", "n", Out, "p", settings=LIVE)
    assert "secret-detail" not in str(e.value)


@pytest.mark.parametrize("module", BUTTONS)
def test_every_tab_tells_the_person_and_stops_after_half_a_minute(module, busy, monkeypatch):
    for name, value in (("EHS_MODE", "live"), ("GEMINI_API_KEY", "k"), ("EHS_GEMINI_MODEL", "g")):
        monkeypatch.setenv(name, value)
    said = []
    monkeypatch.setattr(ui_kit, "busy_message", lambda s: said.append(s) or f"busy {s}")

    def app(module):
        import importlib
        importlib.import_module(module).render()
    at = AppTest.from_function(app, args=(module,)).run(timeout=60)
    if "m05" in module:
        at.text_input(key="m05_month").set_value("2026-11").run(timeout=60)
    next(b for b in at.button if b.label == BUTTONS[module]).click().run(timeout=60)
    assert not at.exception
    assert said == busy and 0 < sum(busy) <= 30
    assert any("busy" in e.value and "try again" in e.value for e in at.error)
    assert not any(i.value.startswith("busy ") for i in at.info)  # the message is gone at the end


def test_the_message_is_in_both_languages_with_the_seconds():
    text = ui_kit.busy_message(10)
    assert text.count("10") == 2 and "busy" in text and "עמוס" in text
