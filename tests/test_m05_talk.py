"""m05 toolbox talk: month selection, scrubbing before the prompt, output check, no-incident months."""
import re
from datetime import date, timedelta

import pytest
from pydantic import ValidationError
from queue_helpers import add_approved, reject_incident

from common import approvals, clock, llm
from common.config import Settings
from common.data import load_employees, load_incidents
from common.schemas import Finding, Incident
from modules.m05_toolbox_talk.privacy import REDACTED, has_personal_details, scrub
from modules.m05_toolbox_talk.source import Event, latest_month, month_events
from modules.m05_toolbox_talk.talk import (
    NoIncidents,
    PersonalDataError,
    ToolboxTalk,
    build_prompt,
    main,
    make_talk,
    to_markdown,
)

BODY_OK = " ".join(["מילה"] * 300)  # 300 words: inside the 150-500 range of a short talk
QUESTIONS_OK = ["שאלה אחת?", "שאלה שתיים?", "שאלה שלוש?"]
PHONE_FORMS = ["050-123-4567", "050 1234567", "+972501234567", "03-123-4567", "050-1234567"]


def sections_of(text: str = BODY_OK, key: str = "מפתח", heading: str = "נושא") -> list[dict]:
    """Two topics of two points each; `text` (the bulk of the words) sits in the first point."""
    point = {"key_he": key, "text_he": "נקודה קצרה"}
    return [{"heading_he": heading, "points": [{"key_he": key, "text_he": text}, point]},
            {"heading_he": "נושא שני", "points": [point, point]}]


def make(title: str = "כותרת", sections: list[dict] | None = None,
         questions: list[str] | None = None) -> ToolboxTalk:
    return ToolboxTalk(title_he=title, sections=sections or sections_of(),
                       questions_he=questions or QUESTIONS_OK)


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    """Never call a live model, whatever .env says (conftest.py keeps data/queue/ untouched)."""
    monkeypatch.setenv("EHS_MODE", "demo")
    return approvals.queue_dir()


# --- independent checker (written here, not imported from the code under test) -----------------

DROP_MARKS = str.maketrans("", "", "׳״'’`\"")  # geresh, gershayim, apostrophes
PREFIX_LETTERS = "והבכלמש"


def _employee_words() -> set[str]:
    return {w.translate(DROP_MARKS) for e in load_employees()
            for w in re.split(r"[\s-]+", e.name)}


def leaked_words(text: str) -> list[str]:
    """Tokens that are an employee name word once geresh marks and up to 3 prefix letters
    are removed. Over-matching is fine for this check: it only has to find leaks."""
    names = _employee_words()
    hits = []
    for token in re.findall(r"[\w׳״'’`\"]+", text):
        word = token.translate(DROP_MARKS)
        stems = [word[k:] for k in range(4)
                 if k < len(word) and all(c in PREFIX_LETTERS for c in word[:k])]
        if any(stem in names for stem in stems):
            hits.append(token)
    return hits


def hard_variants(part: str) -> list[str]:
    """Hebrew prefixes (single and combined) and geresh / apostrophe spellings of ג, ז, צ."""
    prefixes = ["", "ב", "ה", "ו", "כ", "ל", "מ", "ש", "וה", "שה", "כש", "שמ", "לכש", "ושב"]
    out = [p + part for p in prefixes]
    for i, ch in enumerate(part):
        if ch in "גזצ":
            out += [part[: i + 1] + mark + part[i + 1:] for mark in ("׳", "'", "’")]
    return out


def make_incident(iid: str, occurred: str, description: str = "ניצוץ בלוח חשמל",
                  five_why: list[str] | None = None) -> Incident:
    return Incident(incident_id=iid, occurred_on=date.fromisoformat(occurred),
                    reported_on=date(2026, 12, 1), language="he", description_he=description,
                    location=None, report_type="accident", severity="minor", category="electrical",
                    missing_fields=[],
                    five_why=five_why or [], routed_to="Safety Coordinator")


def boom(*_args, **_kwargs):
    raise AssertionError("the model must not be called")


def fake_talk(prompts: list, body: str = BODY_OK):
    def generate(module, name, schema, prompt, **_kwargs):
        prompts.append(prompt)
        return make(sections=sections_of(body))
    return generate


def echo_talk(prompts: list):
    """A model that copies the lines of the prompt that carry a redaction into its talk."""
    def generate(module, name, schema, prompt, **_kwargs):
        prompts.append(prompt)
        echoed = "\n".join(line for line in prompt.splitlines() if REDACTED in line)
        return make(sections=sections_of(f"{BODY_OK}\n\n{echoed}"))
    return generate


# --- which incidents: SPEC §6 (occurred_on), m03 store contract ----------------------------

def test_month_is_selected_on_event_date_not_report_date(isolated):
    late = make_incident("M03-late0001", "2026-10-30").model_copy(
        update={"reported_on": date(2026, 11, 2)})  # reported in November, happened in October
    add_approved(late)
    assert "M03-late0001" in [e.event_id for e in month_events("2026-10")]
    assert "M03-late0001" not in [e.event_id for e in month_events("2026-11")]


def test_pending_and_rejected_incidents_are_never_read(isolated):
    approvals.submit_incident(make_incident("M03-pend0001", "2026-11-05"))
    approvals.submit_incident(make_incident("M03-rej00001", "2026-11-06"))
    reject_incident("M03-rej00001")
    ids = {e.event_id for e in month_events("2026-11")}
    assert "M03-pend0001" not in ids and "M03-rej00001" not in ids


def test_missing_store_counts_as_empty(isolated):
    assert not isolated.exists()
    ids = [e.event_id for e in month_events("2026-11")]
    assert len(ids) == 8 and all(i.startswith("I") for i in ids)  # seeded demo rows only


def test_same_incident_in_seed_and_store_is_counted_once(isolated):
    seeded = next(i for i in load_incidents() if i.incident_id == "I025")
    add_approved(seeded)
    assert [e.event_id for e in month_events("2026-11")].count("I025") == 1


def test_bad_month_is_rejected():
    with pytest.raises(ValueError):
        month_events("2026-13")


def test_latest_month_comes_from_seed_and_store(isolated):
    assert latest_month() == "2026-11"
    add_approved(make_incident("M03-dec00001", "2026-12-02"))
    assert latest_month() == "2026-12"


# --- input scrubbing (before the prompt): aggressive ---------------------------------------------

def test_scrub_removes_names_and_contact_details():
    e1, e2 = load_employees()[0], load_employees()[1]
    text = (f"{e1.name} נפל; {e2.name.split()[0]} ראה. טלפון 050-1234567, "
            "מייל a.b@plant.example, ת.ז. 123456789")
    out = scrub(text)
    assert REDACTED in out
    assert leaked_words(out) == []
    for pii in ("050-1234567", "a.b@plant.example", "123456789"):
        assert pii not in out


def test_input_scrub_removes_everyday_word_parts():
    # "מרום" is a name part and also the word for height: the input scrub removes it
    # (over-removal is accepted), while the output check keeps the ordinary word (below)
    assert REDACTED in scrub("עבודה בגובה של מרום רב")


@pytest.mark.parametrize("phone", PHONE_FORMS)
def test_phone_formats_are_removed_on_input_and_refused_on_output(phone):
    text = f"לחזור אל {phone} בערב"
    assert scrub(text) == f"לחזור אל {REDACTED} בערב"
    assert has_personal_details(text)


@pytest.mark.parametrize("employee", load_employees(), ids=lambda e: e.employee_id)
def test_every_employee_in_every_hard_form_is_removed_from_the_prompt(employee, isolated):
    """Full name, each name word, with prefixes and combined prefixes, and geresh spellings."""
    forms = [employee.name] + [v for part in re.split(r"[\s-]+", employee.name)
                               for v in hard_variants(part)]
    description = " ".join(forms)
    assert leaked_words(description), "control: the test input must really contain names"
    assert leaked_words(scrub(description)) == []
    assert REDACTED in scrub(description)
    inc = make_incident("M03-hc0001", "2026-11-05", description=description)
    assert leaked_words(build_prompt("2026-11", [Event.from_incident(inc)])) == []


def test_prompt_has_no_contact_details(isolated):
    inc = make_incident("M03-pii00001", "2026-11-04",
                        description="התקשר ל-050-1234567 או a.b@plant.example, ת.ז. 123456789")
    prompt = build_prompt("2026-11", [Event.from_incident(inc)])
    for pii in ("050-1234567", "a.b@plant.example", "123456789"):
        assert pii not in prompt


def test_prompt_contains_only_scrubbed_summaries(isolated):
    inc = make_incident("M03-only0001", "2026-11-04", description="נפילה מסולם",
                        five_why=["השערה לבדיקה: הסולם לא יציב"])
    prompt = build_prompt("2026-11", [Event.from_incident(inc)])
    assert "M03-only0001" not in prompt  # the incident id is not sent
    assert "נפילה מסולם" in prompt and "הסולם לא יציב" in prompt


def test_injected_names_reach_neither_prompt_nor_output(isolated, monkeypatch):
    """The test puts employee names into its own input incident and checks the prompt and the
    talk that comes back. The model echoes the redacted lines, so the output is not empty."""
    e1, e2 = load_employees()[0], load_employees()[1]
    description = f"{e1.name} איבד שיווי משקל; {e2.name.split()[0]} דיווח על כך"
    add_approved(make_incident("M03-inj00001", "2026-11-03", description=description,
                               five_why=[f"השערה לבדיקה: {e2.name} פתח את המגן"]))
    prompts: list[str] = []
    monkeypatch.setattr(llm, "generate", echo_talk(prompts))

    result = make_talk("2026-11", settings=Settings(mode="demo"))

    assert e1.name not in prompts[0] and REDACTED in prompts[0]
    assert leaked_words(prompts[0]) == []
    assert REDACTED in result.sections[0].points[0].text_he  # non-vacuous: real output text
    assert not any(has_personal_details(f) for f in result.all_strings())


# --- output check: raw strings, m03's name rule, every field --------------------------------

@pytest.mark.parametrize("where", ["title", "talk", "heading", "key", "point", "question"])
def test_name_after_a_paragraph_break_is_refused_in_every_field(where, isolated, monkeypatch):
    # first name only: the old JSON-dump check missed it, while a full name was partly caught
    name = load_employees()[0].name.split()[0]
    add_approved(make_incident("M03-nl000001", "2026-11-03", description="נפילה מסולם"))

    def generate(module, _name, schema, prompt, **_kwargs):
        title, questions = "כותרת", list(QUESTIONS_OK)
        kw = {"text": BODY_OK, "key": "מפתח", "heading": "נושא"}
        if where == "title":
            title = name
        elif where == "talk":
            kw["text"] = f"{BODY_OK}\n\n{name} נפל"  # name starts a paragraph, after a line break
        elif where == "point":
            kw["text"] = f"{BODY_OK} {name}"
        elif where in ("heading", "key"):
            kw[where] = name  # nested fields, not only the top-level strings
        else:
            questions[0] = f"{name}?"
        return make(title, sections_of(**kw), questions)

    monkeypatch.setattr(llm, "generate", generate)
    with pytest.raises(PersonalDataError):
        make_talk("2026-11", settings=Settings(mode="demo"))


def test_name_echoed_by_the_model_is_refused(isolated, monkeypatch):
    e1 = load_employees()[0]
    add_approved(make_incident("M03-inj00002", "2026-11-03", description="נפילה מסולם"))
    monkeypatch.setattr(llm, "generate", fake_talk([], body=f"{BODY_OK} {e1.name}"))
    with pytest.raises(PersonalDataError):
        make_talk("2026-11", settings=Settings(mode="demo"))


def test_output_check_keeps_ordinary_words_and_clean_talks_pass():
    assert not has_personal_details("עבודה בגובה של מרום רב")
    assert has_personal_details(load_employees()[0].name)  # control: the check can fire


# --- no incident, no invented talk ------------------------------------------------------------

def test_month_without_incidents_calls_no_model(monkeypatch):
    monkeypatch.setattr(llm, "generate", boom)
    result = make_talk("2026-12")
    assert isinstance(result, NoIncidents) and result.month == "2026-12"


def test_cli_writes_a_no_incident_note_without_a_model(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "generate", boom)
    main(["--month", "2026-12", "--out", str(tmp_path)])
    text = (tmp_path / "talk-2026-12.md").read_text(encoding="utf-8")
    assert "לא נכתב" in text and "## " not in text  # no title, no talk, no questions


# --- output shape -------------------------------------------------------------------------------

def test_talk_needs_exactly_three_questions():
    with pytest.raises(ValidationError):
        make(questions=["א", "ב"])
    with pytest.raises(ValidationError):
        make(questions=["א", "ב", "ג", "ד"])


def test_talk_must_be_a_short_talk_across_all_sections():
    with pytest.raises(ValidationError):
        make(sections=sections_of("קצר מאוד"))
    with pytest.raises(ValidationError):
        make(sections=sections_of(" ".join(["מילה"] * 900)))
    # the words are counted over every section, not in one field: 6 points of 50 words fit
    chunk = " ".join(["מילה"] * 50)
    three = [{"heading_he": "נושא", "points": [{"key_he": "מפתח", "text_he": chunk}] * 2}] * 3
    assert make(sections=three)


def test_a_two_minute_talk_of_225_words_is_valid_and_the_limits_are_the_documented_ones():
    from modules.m05_toolbox_talk.talk import MAX_WORDS, MIN_WORDS
    assert (MIN_WORDS, MAX_WORDS) == (150, 500)
    # 225 words in total: the length the live model writes and the user accepted
    assert make(sections=sections_of(" ".join(["מילה"] * 217)))  # + 8 words in the other points
    with pytest.raises(ValidationError):
        make(sections=sections_of(" ".join(["מילה"] * 100)))  # 100 + 8 words: too short


def test_prompt_gives_a_structure_that_reaches_the_word_range():
    """Models count words badly: the prompt asks for a shape (3-4 sections, 3-4 points of two
    full sentences) whose smallest case, 3 x 3 x about 20 words, is already above MIN_WORDS."""
    from modules.m05_toolbox_talk.talk import build_prompt
    prompt = build_prompt("2026-11", [])
    assert "3 or 4 sections" in prompt and "3 or 4 points" in prompt
    assert "two full sentences" in prompt and "one or two sentences" not in prompt


def test_prompt_asks_for_a_short_talk_not_five_minutes():
    from modules.m05_toolbox_talk.talk import build_prompt
    prompt = build_prompt("2026-11", [])
    assert "200-350 words" in prompt and "5-minute" not in prompt


def test_sections_and_points_have_bounds():
    point = {"key_he": "מפתח", "text_he": BODY_OK}
    with pytest.raises(ValidationError):  # one section
        make(sections=[{"heading_he": "נושא", "points": [point, point]}])
    with pytest.raises(ValidationError):  # one point in a section
        make(sections=[{"heading_he": "א", "points": [point]}, {"heading_he": "ב",
                                                                 "points": [point, point]}])
    with pytest.raises(ValidationError):  # seven points in a section
        make(sections=[{"heading_he": "א", "points": [point] * 7}] * 2)


def test_demo_fixture_for_november_is_valid_and_clean():
    result = make_talk("2026-11", settings=Settings(mode="demo"))
    assert isinstance(result, ToolboxTalk) and len(result.questions_he) == 3
    assert 2 <= len(result.sections) <= 5
    assert all(2 <= len(sec.points) <= 6 for sec in result.sections)
    assert all(f.strip() for f in result.all_strings())  # non-vacuous: every field has text
    assert not any(has_personal_details(f) for f in result.all_strings())


def test_cli_writes_the_talk_for_a_month_with_a_fixture(tmp_path):
    main(["--month", "2026-11", "--out", str(tmp_path)])
    lines = (tmp_path / "talk-2026-11.md").read_text(encoding="utf-8").splitlines()
    assert sum(line.startswith(("1. ", "2. ", "3. ")) for line in lines) == 3
    assert sum(line.startswith("### ") for line in lines) >= 2
    assert any(line.startswith("- **") for line in lines)


def test_markdown_has_one_heading_per_section_bold_keys_and_numbered_questions():
    talk = make(sections=sections_of(key="מפתח אחד", heading="כותרת ראשונה"))
    md = to_markdown(talk, "2026-11")
    assert "## כותרת" in md and "1. שאלה אחת?" in md and "3. שאלה שלוש?" in md
    assert md.count("\n### ") == 2 and "### כותרת ראשונה" in md
    assert "- **מפתח אחד**: " in md
    assert md.count("- **") == 4  # every point is a bullet with a bold key


def test_ui_escapes_every_field_so_model_markdown_stays_inert():
    evil = "**x** # y [a](http://e.example) ![i](u) <b>z</b>"
    talk = make(title=evil, questions=[evil] * 3,
                sections=sections_of(f"{BODY_OK} {evil}", key=evil, heading=evil))
    md = to_markdown(talk, "2026-11")
    # the only unescaped bold markers are the renderer's own: one pair per point
    assert md.replace("\\*", "").count("**") == 2 * 4
    assert "](" not in md.replace("\\]\\(", "") and "![" not in md.replace("!\\[", "")
    assert "<b>" not in md.replace("\\<b\\>", "")
    # structure is unchanged by the evil text: headings and bullets exist only where rendered
    assert md.count("\n### ") == 2


# --- findings and approved corrective actions ----------------------------------------------------

THIS_MONTH = clock.today().strftime("%Y-%m")


def approve_finding(hazard="כבל חשוף", action="להחליף את הכבל", officer=True) -> str:
    approvals.submit_finding(Finding(finding_id="img01-aaaa-01", image_ref="img01.jpg",
                                     hazard=hazard, risk_level="high", suggested_action="x"),
                             "E003")
    item_id, due = "F-img01-aaaa-01", clock.today() + timedelta(days=7)
    approvals.approve(item_id, "manager", action, approvals.OFFICER, due)
    if officer:
        approvals.approve(item_id, "officer", action, approvals.OFFICER, due)
    return "img01-aaaa-01"


def test_approved_finding_and_its_action_reach_the_prompt():
    approve_finding()
    prompt = build_prompt(THIS_MONTH, month_events(THIS_MONTH))
    assert "כבל חשוף" in prompt and "להחליף את הכבל" in prompt


def test_manager_approval_alone_is_not_read():
    finding_id = approve_finding(officer=False)
    assert finding_id not in [e.event_id for e in month_events(THIS_MONTH)]


def test_names_in_an_approved_action_are_scrubbed():
    name = load_employees()[1].name
    approve_finding(action=f"להדריך את {name}")
    prompt = build_prompt(THIS_MONTH, month_events(THIS_MONTH))
    assert leaked_words(prompt) == [] and REDACTED in prompt


def test_approved_incident_carries_its_action_and_replaces_the_seed_row():
    seeded = next(i for i in load_incidents() if i.incident_id == "I025")
    add_approved(seeded)
    [event] = [e for e in month_events("2026-11") if e.event_id == "I025"]
    assert event.action == "פעולה"
