import json
import re
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from common import clock, hebrew, llm
from common.config import ROOT, Settings
from common.data import load_employees, load_incidents
from common.schemas import Incident
from modules.m03_incident_intake import extract

INPUTS = ROOT / "fixtures" / "m03_incident_intake" / "inputs"
DEMO = Settings(mode="demo")
NAMES = ["he_01", "he_02", "ar_01", "ar_02", "ru_01", "ru_02"]
PREFIXES = ("עובדה מהדיווח:", "השערה לבדיקה:")


def text(name):
    return (INPUTS / f"{name}.txt").read_text(encoding="utf-8").strip()


@pytest.mark.parametrize("name", NAMES)
def test_demo_fixture_gives_valid_incident_in_each_language(name):
    inc = extract.extract_incident(text(name), name=name, settings=DEMO)
    assert isinstance(inc, Incident)
    assert inc.language == name[:2]
    assert re.search(r"[\u0590-\u05ff]", inc.description_he)  # Hebrew form
    assert inc.five_why and inc.routed_to
    assert inc.incident_id.startswith("M03-")
    assert inc.reported_on == clock.today()
    assert all(w.startswith(PREFIXES) for w in inc.five_why)
    assert any(w.startswith("השערה לבדיקה:") for w in inc.five_why)


def test_demo_finds_fixture_from_text_alone():
    inc = extract.extract_incident(text("ru_01"), settings=DEMO)
    assert inc.language == "ru" and inc.occurred_on == date(2026, 11, 26)


def test_demo_unknown_text_is_clear_error():
    with pytest.raises(llm.LLMError, match="[Dd]emo"):
        extract.extract_incident("טקסט חדש שאין לו פיקסצ'ר", settings=DEMO)


def test_incident_without_location_and_time_is_flagged_not_filled():
    inc = extract.extract_incident(text("he_02"), name="he_02", settings=DEMO)
    assert inc.location is None
    assert {"location", "occurred_time"} <= set(inc.missing_fields)


def fake_generate(draft: dict):
    def gen(module, name, schema, prompt, **kw):
        return schema(**draft)
    return gen


BASE = dict(occurred_on="2026-11-26", occurred_time="08:00", location="X", description_he="תיאור",
            report_type="accident", severity="minor", category="cut",
            five_why=["השערה לבדיקה: a"], routed_to="Safety Coordinator",
            missing_fields=[])


def test_model_that_lists_field_as_missing_but_fills_it_is_overridden(monkeypatch):
    draft = {**BASE, "location": "מחסן ראשי", "missing_fields": ["location"]}
    monkeypatch.setattr(extract.llm, "generate", fake_generate(draft))
    inc = extract.extract_incident("some report", language="he", settings=DEMO)
    assert inc.location is None and "location" in inc.missing_fields


def test_blank_location_and_null_time_flagged_even_if_model_forgot(monkeypatch):
    draft = {**BASE, "location": "  ", "occurred_time": None}
    monkeypatch.setattr(extract.llm, "generate", fake_generate(draft))
    inc = extract.extract_incident("some report", language="he", settings=DEMO)
    assert inc.location is None
    assert {"location", "occurred_time"} <= set(inc.missing_fields)


@pytest.mark.parametrize("draft", [{**BASE, "occurred_on": None},
                                   {**BASE, "missing_fields": ["occurred_on"]}])
def test_no_event_date_gives_incomplete_never_report_date(monkeypatch, draft):
    monkeypatch.setattr(extract.llm, "generate", fake_generate(draft))
    r = extract.extract_incident("some report", language="he", reported_on=date(2026, 11, 28),
                                 settings=DEMO)
    assert isinstance(r, extract.IncompleteReport) and not isinstance(r, Incident)
    assert r.reason == "event_date_missing" and "occurred_on" in r.missing_fields
    assert "date" in r.message

    inc = r.complete(date(2026, 11, 24))
    assert inc.occurred_on == date(2026, 11, 24) and inc.reported_on == date(2026, 11, 28)
    assert "occurred_on" not in inc.missing_fields
    with pytest.raises(ValueError):
        r.complete(None)


def test_supplied_event_date_is_used(monkeypatch):
    monkeypatch.setattr(extract.llm, "generate", fake_generate({**BASE, "occurred_on": None}))
    inc = extract.extract_incident("some report", language="he", occurred_on=date(2026, 11, 20),
                                   settings=DEMO)
    assert inc.occurred_on == date(2026, 11, 20)


def test_demo_sample_without_date_is_incomplete():
    r = extract.extract_incident(text("he_03"), settings=DEMO)
    assert isinstance(r, extract.IncompleteReport)


def test_five_why_must_mark_facts_and_hypotheses():
    with pytest.raises(ValueError):
        extract.IncidentDraft(**{**BASE, "five_why": ["unmarked cause"]})


def test_prompt_asks_for_marked_hypotheses():
    p = extract.build_prompt("t", "he")
    assert "השערה לבדיקה" in p and "עובדה מהדיווח" in p


def employee_full_name():
    return load_employees()[3].name


@pytest.mark.parametrize("field", ["description_he", "location", "five_why"])
def test_employee_name_in_output_is_blocked(monkeypatch, field):
    name = employee_full_name()
    for leak in (name, name.split()[0], "ל" + name.split()[0]):
        value = f"השערה לבדיקה: {leak} לא הודרך"
        draft = {**BASE, field: [value] if field == "five_why" else value}
        monkeypatch.setattr(extract.llm, "generate", fake_generate(draft))
        with pytest.raises(extract.NameInOutputError) as e:
            extract.extract_incident("some report", language="he", settings=DEMO)
        assert leak not in str(e.value)  # the error must not repeat the name


@pytest.mark.parametrize("field", ["description_he", "location", "five_why", "missing_fields"])
@pytest.mark.parametrize("separator", ["\n", "\r\n", "\t"])
def test_employee_name_at_start_of_a_line_is_blocked(monkeypatch, field, separator):
    # separator is a real control character, as in a parsed model answer
    value = f"השערה לבדיקה: לא ברור{separator}{employee_full_name().split()[0]} לא הודרך"
    draft = {**BASE, field: [value] if field in ("five_why", "missing_fields") else value}
    monkeypatch.setattr(extract.llm, "generate", fake_generate(draft))
    with pytest.raises(extract.NameInOutputError):
        extract.extract_incident("some report", language="he", settings=DEMO)


@pytest.mark.parametrize("name", NAMES)
def test_no_employee_name_in_demo_output(name):
    out = extract.extract_incident(text(name), name=name, settings=DEMO).model_dump_json()
    assert not [e.name for e in load_employees() if e.name in out]
    assert extract.names_in(out) == []


def test_name_check_has_no_false_positive_on_plant_data():
    for i in load_incidents():
        assert extract.names_in(i.model_dump_json()) == []


def test_unknown_routing_role_is_rejected():
    with pytest.raises(ValueError):
        extract.IncidentDraft(**{**BASE, "routed_to": "CEO"})


def test_language_detected_by_script():
    assert extract.detect_language("שלום עולם") == "he"
    assert extract.detect_language("مرحبا بالعالم") == "ar"
    assert extract.detect_language("привет мир") == "ru"
    with pytest.raises(ValueError):
        extract.detect_language("hello world")


def test_prompt_forbids_guessing_and_has_no_names_ask():
    p = extract.build_prompt("report text", "ru")
    assert "missing" in p.lower() and "guess" in p.lower()


# retry / error behaviour goes through the real common/llm.py with a fake provider
class FakeGemini:
    replies: list = []
    calls = 0

    def __init__(self, api_key):
        self.models = self

    def generate_content(self, model, contents, config):
        type(self).calls += 1
        return SimpleNamespace(text=type(self).replies.pop(0), usage_metadata=SimpleNamespace(
            prompt_token_count=1, candidates_token_count=1))


def live(tmp_path):
    return Settings(mode="live", provider="gemini", gemini_model="m", gemini_key="k",
                    log_path=tmp_path / "log.jsonl")


def test_live_retry_then_success_and_bad_routing_triggers_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(llm.genai, "Client", FakeGemini)
    bad = json.dumps({**BASE, "routed_to": "CEO"})  # fails the role validator -> retry
    FakeGemini.calls, FakeGemini.replies = 0, [bad, json.dumps(BASE)]
    inc = extract.extract_incident("report", language="he", settings=live(tmp_path))
    assert FakeGemini.calls == 2 and inc.routed_to == "Safety Coordinator"


def test_live_two_bad_answers_raise_no_silent_default(tmp_path, monkeypatch):
    monkeypatch.setattr(llm.genai, "Client", FakeGemini)
    FakeGemini.calls, FakeGemini.replies = 0, ["nope", "{}"]
    with pytest.raises(llm.LLMError):
        extract.extract_incident("report", language="he", settings=live(tmp_path))
    assert FakeGemini.calls == 2


@pytest.mark.parametrize("supplied", [date(2026, 11, 29), None])
def test_event_date_after_report_date_is_rejected(monkeypatch, supplied):
    draft = {**BASE, "occurred_on": "2026-11-29"}  # None supplied: the model's date is checked too
    monkeypatch.setattr(extract.llm, "generate", fake_generate(draft))
    with pytest.raises(ValueError, match="later than the report date"):
        extract.extract_incident("r", language="he", reported_on=date(2026, 11, 28),
                                 occurred_on=supplied, settings=DEMO)


def test_event_on_report_date_is_accepted_and_supplied_date_overrides_model(monkeypatch):
    monkeypatch.setattr(extract.llm, "generate", fake_generate({**BASE, "occurred_on": "2026-11-30"}))
    inc = extract.extract_incident("r", language="he", reported_on=date(2026, 11, 28),
                                   occurred_on=date(2026, 11, 28), settings=DEMO)
    assert inc.occurred_on == date(2026, 11, 28)


def test_completing_with_a_future_date_is_rejected(monkeypatch):
    monkeypatch.setattr(extract.llm, "generate", fake_generate({**BASE, "occurred_on": None}))
    r = extract.extract_incident("r", language="he", reported_on=date(2026, 11, 28), settings=DEMO)
    with pytest.raises(ValueError, match="later than the report date"):
        r.complete(date(2026, 11, 29))


TOMORROW = clock.today() + timedelta(days=1)


@pytest.mark.parametrize("kw", [dict(reported_on=TOMORROW), dict(occurred_on=TOMORROW),
                                dict(reported_on=TOMORROW, occurred_on=TOMORROW)])
def test_future_dates_are_rejected(monkeypatch, kw):
    monkeypatch.setattr(extract.llm, "generate", fake_generate(BASE))
    with pytest.raises(ValueError, match="in the future"):
        extract.extract_incident("r", language="he", settings=DEMO, **kw)


def test_prompt_puts_stated_time_in_description():
    p = extract.build_prompt("t", "he")
    line = next(x for x in p.splitlines() if x.startswith("- description_he"))
    assert "time of day" in line and "only if the report states it" in line


def test_he_03_routes_to_warehouse_manager():
    r = extract.extract_incident(text("he_03"), settings=DEMO)
    assert r.fields["routed_to"] == "Warehouse Manager"


def _live_answers(tmp_path, monkeypatch, *answers):
    """Run ar_01 through the real llm.py; an answer may be an exception. Returns (form, prompts)."""
    prompts, queue = [], list(answers)

    def call(s, prompt, *a, **kw):
        prompts.append(prompt)
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer, ensure_ascii=False), 1, 1

    monkeypatch.setattr(llm, "_call_gemini", call)
    return extract.extract_incident(text("ar_01"), name="ar_01", settings=live(tmp_path)), prompts


ARABIC_PLACE = {**BASE, "location": "ممر الإنتاج"}


def test_form_with_arabic_text_is_asked_again_with_the_words(tmp_path, monkeypatch):
    out, prompts = _live_answers(tmp_path, monkeypatch, ARABIC_PLACE,
                                 {**BASE, "location": "מעבר הייצור"})
    assert out.location == "מעבר הייצור" and hebrew.untranslated(out) == []
    assert len(prompts) == 2 and prompts[1].count("ممر, الإنتاج") == 1


def test_hebrew_form_is_asked_only_once(tmp_path, monkeypatch):
    _, prompts = _live_answers(tmp_path, monkeypatch, {**BASE, "location": "מכונת CNC בקו 2"})
    assert len(prompts) == 1


def test_report_is_not_lost_when_the_second_answer_is_still_in_arabic(tmp_path, monkeypatch):
    out, prompts = _live_answers(tmp_path, monkeypatch, ARABIC_PLACE, ARABIC_PLACE)
    assert isinstance(out, Incident) and len(prompts) == 2
    assert hebrew.untranslated(out) == ["ممر", "الإنتاج"]


def test_report_is_not_lost_when_the_second_call_fails(tmp_path, monkeypatch):
    out, _ = _live_answers(tmp_path, monkeypatch, ARABIC_PLACE, RuntimeError("down"))
    assert out.location == "ممر الإنتاج"


def test_the_answer_with_less_arabic_is_kept(tmp_path, monkeypatch):
    worse = {**ARABIC_PLACE, "description_he": "انزلق عامل على بقعة زيت"}
    out, _ = _live_answers(tmp_path, monkeypatch, ARABIC_PLACE, worse)
    assert out.description_he == BASE["description_he"]


def test_prompt_asks_to_translate_every_text_into_hebrew():
    assert "translate" in extract.build_prompt(text("ar_01"), "ar").lower()


def test_the_draft_can_be_read_before_the_time_is_dropped(monkeypatch):
    monkeypatch.setattr(extract.llm, "generate", fake_generate({**BASE, "occurred_time": "10:00"}))
    seen = []
    extract.extract_incident("some report", language="he", settings=DEMO, on_draft=seen.append)
    assert seen[0].occurred_time == "10:00"
