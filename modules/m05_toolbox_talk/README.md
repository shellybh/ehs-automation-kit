# m05 Toolbox talk

## The problem
Every month the safety officer reads the month's incidents and writes a short talk for the crews: what happened, what to do, and three questions to start a discussion. It takes time, and the talk is only as good as the officer's memory of the month. Incident summaries also contain details about people that must not reach a talk, a prompt or a printed sheet.

## What is automated
For one month (an incident by its **event date**, `occurred_on`; a photo finding by the date it was submitted):
1. **Read** the seeded demo incidents (`data/incidents.json`) and the incidents and photo findings the **safety officer approved** (`common/approvals.py`), each with its approved corrective action. Pending and rejected items are never used. The tab lists these events in a table (date, type, level, category; no free text).
2. **Remove personal details before the prompt:** every word of every employee name in `data/employees.csv` is replaced with `[הוסר]`, with Hebrew prefixes (alone or combined, such as מאלעד, שאלעד, כשאלעד) and geresh or apostrophe spellings (תורג׳מן). Ordinary words that are also name parts (מרום, שמש) are removed too: over-removal is accepted. Phone numbers (050-123-4567, 050 1234567, +972501234567, 03-123-4567), Israeli ID numbers and e-mail addresses are removed. Only the summaries leave Python: type, severity or risk, category, description or hazard, causes and the corrective action. No id, no reporter, no owner.
3. **Write** a short talk (about 2 minutes) in Hebrew and exactly 3 questions through `common/llm.py`. The talk is validated by Pydantic: a title, 2 to 5 sections (one topic each, a heading and 2 to 6 points, each point a short key phrase plus text), 3 questions, and 150 to 500 words across all sections (the prompt asks for 200 to 350). Bold keys, headings and bullets are added by the renderer, never taken from Markdown in the model's text, which is escaped.
4. **Check the answer:** the title, the talk and each question are checked as raw text (not the JSON dump, where a line break is `\n`). If any contains a name (m03's rule, so ordinary words such as מרום pass) or a contact detail, the talk is refused (`PersonalDataError`).
5. **No incident, no talk.** A month with no approved event calls no model and writes a note only. Nothing is invented.

Why an LLM here: turning a list of incidents into a readable talk is writing work. The month filter, the scrubbing and the "no incident" rule are plain Python, because they must be exact.

## How to run
- Demo (no API key, the default): `uv run python -m modules.m05_toolbox_talk.talk --month 2026-11 --out reports/m05`, or the **Toolbox talk** tab in `uv run python -m streamlit run app/streamlit_app.py`. Demo mode reads `fixtures/m05_toolbox_talk/2026-11.json`, which is **hand-written** (not model output) and exists for November 2026 only. That stays the tab's default month in demo mode, and items approved during a demo do not change its text.
- Live: set `EHS_MODE=live`, a provider key and a model name in `.env`. Calls are logged by `common/cost_log.py`.
- Monthly: `.github/workflows/m05_monthly.yml` runs on the 1st of each month for the previous month, and can be started by hand with a month. It uploads `reports/m05` as an artifact. It runs in demo mode and needs no secrets.
- Tests: `uv run pytest` (the tests in `tests/test_m05_*.py`).

## Limitations
- **Scrubbing is a safety net, not anonymisation.** The input rule removes every word of every name in `data/employees.csv`, with prefixes and geresh spellings, and the phone, ID and e-mail formats above. It does not catch contractors or visitors who are not in the list, nicknames, misspellings (for example a name written with a different spelling of the same sound), names in Latin, Arabic or Cyrillic letters, a name split by a line break or a symbol, or a person described by job and shift. The real incident text should be reviewed before it leaves the plant.
- **Two rules, on purpose.** The input rule is aggressive: a prompt may lose an ordinary word, which is accepted. The output rule is m03's name rule on raw text, so a clean talk that contains an ordinary word such as מרום is not refused. The output rule can miss a name that the input rule would catch, such as a geresh spelling; the model is not given the names in the first place, so that gap is narrow but real. The output check does not catch an everyday-word or two-letter name part on its own (for example בן or מרום), nor a name with the prefixes מ, ש, ב, ה or כ (for example מאלעד); it catches whole-word names of three or more letters, with ו or ל.
- Phone formats are a fixed list. Other formats (for example with brackets, or a number split across lines) are not caught.
- In live mode the scrubbed prompt is what the provider sees; the input is scrubbed in Python before it leaves.
- The demo talk is hand-written and has not been checked by a native Hebrew speaker or a safety professional. Demo tests check structure (3 questions, length, no names), not the quality of the advice.
- The talk's causes come from the incident drafts. Items marked as hypotheses are asked to be checked in the talk, but the code cannot verify that.

## Disclaimer
Demo data only: fictional plant, fictional incidents, no real people. This is a support tool for the safety officer, not a substitute for a professional decision. The officer reads and approves every talk before it is used with a crew.
