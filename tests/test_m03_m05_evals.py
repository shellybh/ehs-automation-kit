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
    monkeypatch.setattr(m05_eval.source, "_all_approved",
                        lambda: {"a": type("I", (), {"occurred_on": date(2026, 11, 3)})()})
    monkeypatch.setattr(m05_eval.talk, "build_prompt", lambda m, i: "clean")
    monkeypatch.setattr(m05_eval.source, "month_incidents", lambda m: [])
    r = m05_eval.run_eval(runs=2, settings=live)
    assert (r.runs, r.refused, r.invalid, r.valid) == (2, 1, 1, 0)


def test_m05_eval_flags_a_name_in_the_prompt(monkeypatch):
    from common.data import load_employees
    name = load_employees()[0].name
    monkeypatch.setattr(m05_eval.talk, "build_prompt", lambda m, i: f"עובד {name} נפל")
    assert m05_eval.run_eval(settings=DEMO).prompt_leaks >= 1
