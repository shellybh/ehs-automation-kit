# G3 review: m05 toolbox talk (W3-B) – READY (test fixed after the re-review)

**What it does.** Takes the month's seeded and approved m03 incidents, scrubs names, phones, IDs and e-mails, asks an LLM for a 5-minute Hebrew talk and 3 questions, and refuses output that contains a name. A month with no incident calls no model. Monthly Action, Streamlit tab, README.

**Re-review of the privacy fix.** Whole suite passes (248 tests), `ruff check` clean. No eval (SPEC does not require one).

- **Blocker 1, output check on dumped JSON: closed in code.** `make_talk` now checks title, talk and each question as raw strings.
- **Blocker 2, names and phones reaching the prompt: closed.** Every name word (including מלכה, שמש, בן), combined prefixes, Hebrew geresh and the four listed phone formats are removed. The limits are in the README.
- **Done when** ("no employee name in prompt or output"): met for the prompt in the tested forms; met for the output only within m03's name rule (see gaps).

**Fixed after the re-review (builder's run, not re-reviewed)**
- The regression test for blocker 1 injected a full name and passed on the old code. It now injects only a first name; with `model_dump_json()` put back, the talk-field case fails.
- The README sentence on short names and prefixes was added.

The other tests are real: removing prefixes, geresh handling, the new phone pattern or the output check each makes tests fail.

**Remaining gaps (not blockers)**
- Output check misses מרום, מלכה, פאר, שמש, בשיר, דגן, בן and כץ alone, names with the prefixes מ, ש, ב, ה, כ, and (per README) geresh variants. A full name is still caught.
- Phones not caught: `050.123.4567`, `(050) 1234567`, `972501234567` without `+`, en-dash separator. README says the list is fixed.
- Input misses niqqud inside a name, a name glued to a digit or `_`, and four or more prefix letters. Unlikely in real text.
- Demo talk wording: settled by the owner, not re-reviewed.

**From the first review, not re-checked**
- `max_tokens=2048` on the Claude path may truncate the talk; `stop_reason` is not checked.
- Demo mode returns the same fixture after new November approvals; other months with incidents fail with "fixture not found".
- A length-validation error can show unchecked model text in the UI.
- Hebrew has no right-to-left styling (not viewed in a browser).
