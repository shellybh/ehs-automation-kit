import json
from datetime import date

import pytest

from common.config import ROOT, Settings
from modules.m03_incident_intake import eval as m03_eval
from modules.m03_incident_intake import extract
from modules.m05_toolbox_talk import eval as m05_eval

DEMO = Settings(mode="demo")


def test_m03_labels_cover_every_sample_text():
    ids = {r["id"] for r in m03_eval.load_eval_set()["reports"]}
    files = {p.stem for p in (ROOT / "fixtures/m03_incident_intake/inputs").glob("*.txt")}
    assert ids == files


def test_m03_demo_eval_is_clean():
    r = m03_eval.run_eval(DEMO)
    assert (r.total, r.date_ok, r.time_ok, r.location_ok) == (7, 7, 7, 7)
    assert r.invented == 0 and not r.errors and not r.misses


def _he02_with(monkeypatch, **changes):
    """Demo fixture he_02 (date given; time and place not stated) with fields overwritten."""
    path = ROOT / "fixtures/m03_incident_intake/he_02.json"
    data = json.loads(path.read_text(encoding="utf-8")) | changes

    def fake(module, name, schema, *a, **kw):
        return schema.model_validate(data)

    monkeypatch.setattr(extract.llm, "generate", fake)


@pytest.mark.parametrize("changes", [
    {"location": "מחסן", "missing_fields": ["occurred_time"]},       # invented a place
    {"occurred_time": "08:00", "missing_fields": ["location"]},      # invented a time
])
def test_m03_eval_counts_an_invented_field(monkeypatch, changes):
    _he02_with(monkeypatch, **changes)
    row = next(r for r in m03_eval.load_eval_set()["reports"] if r["id"] == "he_02")
    text = (ROOT / "fixtures/m03_incident_intake/inputs/he_02.txt").read_text(encoding="utf-8")
    out = extract.extract_incident(text, name="he_02", settings=DEMO)
    r = m03_eval.Result()
    m03_eval.score_one(row, out, r)
    assert r.invented == 1 and r.misses


def test_m03_eval_counts_a_guessed_date(monkeypatch):
    _he02_with(monkeypatch)  # fixture has a date; the label for he_03 says the text has none
    row = next(r for r in m03_eval.load_eval_set()["reports"] if r["id"] == "he_03")
    text = (ROOT / "fixtures/m03_incident_intake/inputs/he_02.txt").read_text(encoding="utf-8")
    out = extract.extract_incident(text, name="he_02", settings=DEMO)
    r = m03_eval.Result()
    m03_eval.score_one(row, out, r)
    assert r.invented == 1 and ("he_03", "date") in r.misses


def test_m03_eval_survives_a_broken_answer(monkeypatch):
    def boom(*a, **kw):
        raise ValueError("bad")

    monkeypatch.setattr(m03_eval.extract, "extract_incident", boom)
    r = m03_eval.run_eval(DEMO)
    assert len(r.errors) == 7 and "ValueError" in r.errors[0][1]
    assert "No valid answer: 7/7" in m03_eval.format_report(r, "demo", False)


def test_m05_prompt_is_clean_for_every_month_even_in_demo():
    r = m05_eval.run_eval(settings=DEMO)
    assert r.prompt_leaks == 0
    assert r.valid == 1 and r.refused == 0 and r.invalid == 0  # only 2026-11 has a fixture
    assert any("2026-06" in n for n in r.notes)


def test_m05_eval_counts_refused_and_invalid(monkeypatch):
    from common.llm import LLMError
    answers = iter([m05_eval.talk.PersonalDataError("name"), LLMError("cut off")])

    def fake(month, settings=None):
        raise next(answers)

    monkeypatch.setattr(m05_eval.talk, "make_talk", fake)
    live = Settings(mode="live", fixtures_dir=DEMO.fixtures_dir)
    monkeypatch.setattr(m05_eval.source, "_all_events",
                        lambda: [type("E", (), {"on": date(2026, 11, 3)})()])
    monkeypatch.setattr(m05_eval.talk, "build_prompt", lambda m, i: "clean")
    monkeypatch.setattr(m05_eval.source, "month_events", lambda m: [])
    r = m05_eval.run_eval(runs=2, settings=live)
    assert (r.runs, r.refused, r.invalid, r.valid) == (2, 1, 1, 0)


def test_m05_eval_flags_a_name_in_the_prompt(monkeypatch):
    from common.data import load_employees
    name = load_employees()[0].name
    monkeypatch.setattr(m05_eval.talk, "build_prompt", lambda m, i: f"עובד {name} נפל")
    assert m05_eval.run_eval(settings=DEMO).prompt_leaks >= 1


def test_m03_eval_keeps_what_came_back_per_report():
    r = m03_eval.run_eval(DEMO)
    assert len(r.details) == 7
    he02 = next(d for d in r.details if d["id"] == "he_02")
    assert he02["event_date"] == "2026-11-25" and "location" in he02["missing_fields"]


def test_m03_several_runs_show_spread_and_per_run_counts():
    good = m03_eval.run_eval(DEMO)
    worse = m03_eval.Result(total=7, date_ok=3, time_ok=7, location_ok=7, invented=1,
                            errors=[("he_01", "x")])
    out = m03_eval.format_runs([good, worse], "live", False, header="HDR")
    assert out.startswith("HDR") and "Runs: 2" in out and "range" in out
    assert "per run: 0, 1" in out and "1/7" in out and "Run 1 in full:" in out


def test_m04_failed_call_is_a_visible_result_not_a_crash(monkeypatch):
    from common.llm import LLMError
    from modules.m04_corrective_actions import eval as m04

    def boom(*a, **kw):
        raise LLMError("cut off")

    monkeypatch.setattr(m04, "classify", boom)
    r = m04.run_eval(DEMO)
    assert r.correct == 0 and r.total == 22 and r.error == "cut off"
    assert "ERROR run 1: cut off" in m04.format_runs([r], "live", True)


def test_m04_keeps_predictions_and_shows_spread_over_runs():
    from modules.m04_corrective_actions import eval as m04
    a = m04.run_eval(DEMO)
    assert len(a.predictions) == 22
    worse = m04.Result(correct=11, total=22, by_label={"ppe": (1, 4)})
    out = m04.format_runs([a, worse], "live", True, header="HDR")
    assert out.startswith("HDR") and "Runs: 2" in out and "range" in out and "Run 1 in full:" in out


def test_m05_keeps_full_error_text_and_word_counts(monkeypatch):
    from common.llm import LLMError
    long = "x" * 350
    def boom(month, settings=None):
        raise LLMError(long)

    monkeypatch.setattr(m05_eval.talk, "make_talk", boom)
    live = Settings(mode="live", fixtures_dir=DEMO.fixtures_dir)
    r = m05_eval.run_eval(runs=1, settings=live)
    assert r.invalid >= 1 and any(long in n for n in r.notes)
    assert r.details[0]["outcome"] == "invalid" and r.details[0]["message"] == long


def test_m05_several_repeats_show_spread():
    a, b = m05_eval.Result(runs=4, valid=4), m05_eval.Result(runs=4, valid=0, invalid=4)
    out = m05_eval.format_runs([a, b], "live", header="HDR")
    assert "range 0% to 100%" in out and "Valid per repeat: 4/4, 0/4" in out


def _score(monkeypatch, sample, **changes):
    path = ROOT / f"fixtures/m03_incident_intake/{sample}.json"
    data = json.loads(path.read_text(encoding="utf-8")) | changes
    monkeypatch.setattr(extract.llm, "generate", lambda m, n, schema, *a, **kw: schema.model_validate(data))
    row = next(r for r in m03_eval.load_eval_set()["reports"] if r["id"] == sample)
    data_set = m03_eval.load_eval_set() | {"reports": [row]}
    monkeypatch.setattr(m03_eval, "load_eval_set", lambda: data_set)
    return m03_eval.run_eval(DEMO)


def test_m03_demo_values_of_time_and_place_are_right():
    r = m03_eval.run_eval(DEMO)
    assert (r.time_value_ok, r.location_value_ok) == (7, 7)


@pytest.mark.parametrize("time, ok", [("10:00", 1), ("22:00", 0), ("9:00", 0)])
def test_m03_eval_scores_the_value_of_the_time(monkeypatch, time, ok):
    r = _score(monkeypatch, "ar_01", occurred_time=time)
    assert (r.time_ok, r.time_value_ok) == (1, ok)
    assert (("ar_01", "time value") in r.misses) == (not ok)


def test_m03_eval_accepts_a_time_without_a_leading_zero(monkeypatch):
    assert _score(monkeypatch, "he_01", occurred_time="8:00").time_value_ok == 1


@pytest.mark.parametrize("sample, place, ok", [
    ("he_01", "אזור הטעינה במחסן", 1), ("he_01", "אזור הטעינה", 0), ("he_01", "מחסן", 0),
    ("ar_01", "מעבר הייצור", 1), ("ar_01", "מסر הייצור", 0),  # an Arabic letter inside
    ("he_03", "במחסן", 1), ("he_03", "מחסן קרטון", 0),  # "in the warehouse a carton fell", misread
    ("ar_02", "סדנת האחזקה", 1), ("ar_02", "סדנת התיקונים", 1), ("ar_02", "מחסן", 0),
])
def test_m03_eval_scores_the_value_of_the_place(monkeypatch, sample, place, ok):
    r = _score(monkeypatch, sample, location=place)
    assert (r.location_ok, r.location_value_ok) == (1, ok)
    assert ((sample, "location value") in r.misses) == (not ok)


def test_m03_eval_keeps_the_time_for_auditing():
    he01 = next(d for d in m03_eval.run_eval(DEMO).details if d["id"] == "he_01")
    assert he01["time"] == "08:00"


def test_m03_reports_show_the_value_scores():
    r = m03_eval.run_eval(DEMO)
    one = m03_eval.format_report(r, "demo", True)
    assert "Time value correct: 7/7" in one and "Location value correct: 7/7" in one
    several = m03_eval.format_runs([r, r], "live", True)
    assert "Time value correct: mean 100%" in several and "Location value correct: mean 100%" in several


def test_m03_eval_counts_forms_that_need_translation(monkeypatch):
    r = _score(monkeypatch, "ar_01", location="ممر الإنتاج")
    assert r.untranslated == 1 and r.location_value_ok == 0 and not r.errors
    assert "Forms with text left in another alphabet: 1/1 (should be 0)" in m03_eval.format_report(
        r, "live", True)
    assert "Forms with text left in another alphabet, per run: 1/1, 1/1" in m03_eval.format_runs(
        [r, r], "live", True)
