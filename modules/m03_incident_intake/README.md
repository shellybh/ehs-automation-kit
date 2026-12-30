# m03 Incident intake

## The problem
Production workers report accidents, near misses and hazards by voice note or a few lines of free text, in Hebrew, Arabic or Russian. The safety officer has to turn each one into a Hebrew form, judge what kind of report it is, how serious it is and its category, start a root-cause analysis and decide who handles it. Reports are often incomplete (no place, no time), and the form usually gets "filled in" by assumption.

## What is automated
Report (text; voice notes are supported in code but untested, see "Voice") -> structured Hebrew form: description, location, event date, report date, report type, severity or risk level, category, 5 Why draft, routed-to role. The LLM extracts and drafts; the reporter's manager and then the safety officer approve.

- **Report type:** an *accident* (someone was hurt or became ill) has a severity: minor, serious or critical. A *near miss* (an event, nobody hurt) and a *hazard* (an unsafe condition, no event) have a risk level: low, medium, high or critical, by the worst harm that could reasonably have happened. Python requires the level that fits the type and drops the other one. For a hazard the event date is the date it was seen.
- **Fields the model reports as missing are flagged and left empty.** The prompt tells the model to return `null` for anything not stated. In addition, Python checks the answer: date, time and location that are null, blank or listed by the model as missing end up in `missing_fields` and stay empty (a field the model lists as missing but filled anyway is blanked). A value the model invents without listing it as missing is not caught; the eval measures that.
- Pipeline: `transcribe.py` (faster-whisper, local, lazy import, default model `small`) -> `extract.py` (`common/llm.py`, Gemini default / Claude optional, validated `IncidentDraft` -> `Incident`, one retry then a clear error) -> `common/approvals.py` / `sif_export.py` -> optional n8n flow.
- `routed_to` must be one of the plant roles in `data/roles.csv`; any other value fails validation and triggers the retry.
- Language is detected by script (Hebrew / Arabic / Cyrillic letters) in Python, not by the LLM.
- **No event date, no incident.** `occurred_on` (event date) is required and is never filled from `reported_on` (the date the form was filled, default today). Without it, extraction returns `IncompleteReport` ("event date missing"); the tab and the endpoint ask the reporter for the date, and only then is the `Incident` created. An event date later than the report date or later than today, and a report date later than today, are rejected (module, endpoint and tab), whether it was read by the model or typed by the reporter. A date the reporter supplies overrides the date the model read. Missing time and location are only flagged. The time of day has no field in the contract: the prompt asks the model to put it in the Hebrew description, only when the report states it (not verified in code).
- **5 Why draft:** every step is marked `עובדה מהדיווח:` (stated in the report) or `השערה לבדיקה:` (a plausible root cause the model proposes, to verify). Unmarked steps fail validation. Only the 5 Why may contain proposals; the prompt tells the model not to guess form fields.
- **Hebrew form, checked in code:** `common/hebrew.py` looks in the location, description and 5 Why for words with letters of another alphabet (Latin letters are allowed). If it finds any, the model gets the list and one more try. If words are still left, the report is not lost: the form goes on to approval, the reporter's and approvers' screens show "Needs translation" with the words, and the SIF export sets `needs_review`.
- **No employee names:** after extraction, Python searches the model output for names from `data/employees.csv` and discards the draft on a hit (see Limitations).

## Approval (shared with m02)
The queue and its rules are in `common/approvals.py`; the screen is `app/approval_ui.py`, in the "Corrective actions" tab.

1. **Submit** (employee page, or the endpoint): the reporter picks their name. The incident is only queued.
2. **Direct manager** (`Employee.manager_id`): writes the corrective action, picks the owner from a list, sets the due date, and approves or recommends rejecting. Either way the item goes on to the officer.
3. **Safety officer:** sees what the manager proposed, may edit the three fields and correct the place, the description, the report type and the level, approves or rejects. An emptied place counts as missing; a filled one no longer does. The 5 Why cannot be edited, so a form with words of another alphabet there keeps `needs_review`. A serious or critical accident, or a near miss or hazard with a critical risk, is in front of the officer from the start; the manager may still propose an action until the officer decides. A reporter with no manager, or a report with no employee id, needs the officer only.
4. **Only the officer's approval** writes a `CorrectiveAction` (`source="incident"`) to the m04 queue and makes the incident visible to m05 and the SIF export.

Every rejection needs a reason. The officer's is final, and there is no return to the manager. Both approvers see the original report above the form. The officer's corrections are used by m05 and the SIF export; the model's value stays in `approval_items.jsonl`. Re-sending the same report is safe: the id hashes the event date and the report text (spaces and a final full stop do not count), so it reports its status (and the rejection reason). The same report from another employee, or without an employee, is a separate item (`-2`, `-3`) that goes to that reporter's own manager. A reworded report of the same event gets a new id. The approval card warns "This may be a duplicate" and lists the other reports with the same event date and category; it is a hint, and nothing is merged or blocked. Items waiting too long are escalated by m04.

Files in `data/queue/` (gitignored), UTF-8 JSON lines, append-only: `approval_items.jsonl` (each submitted incident or finding, with the reporter and the original report text kept outside the incident record, so neither reaches an m04 or m05 prompt or the SIF export) and `approval_decisions.jsonl` (one approve or reject per stage, with the officer's corrections if any). The endpoint takes an optional `employee_id`; an unknown id is rejected with 400.

## How to run
- Demo (no API key): `uv run python -m streamlit run app/streamlit_app.py`, tab "Incident intake". Demo reads `fixtures/m03_incident_intake/<sample>.json`: hand-written example responses (not model output) for the sample reports in `fixtures/m03_incident_intake/inputs/` (`he_02` and `ru_02` lack place and time, `he_03` lacks the event date, on purpose).
- Live: set `EHS_MODE=live`, a key and a model name in `.env`. Cost is logged by `common/cost_log.py`.
- Voice notes (never run on real audio): `uv sync --extra audio` (optional extra, pinned; the first run downloads the model from the Hugging Face hub). Then upload a clip in the tab or call `transcribe_audio(path)`. Tests and CI never download a model.
- n8n endpoint: `uv run python -m modules.m03_incident_intake.server` (127.0.0.1:8765, no auth, demo data only). `POST /incident` with `{"text": "...", "occurred_on": "2026-12-03", "reported_on": "2026-11-28"}` (both dates optional) returns only `{"status": "pending_approval", "incident_id": "M03-...", "message": "..."}` (no report content, no SIF record), or `{"status": "incomplete", "reason": "event_date_missing", ...}` (HTTP 200; resend with `occurred_on`). Re-sending a decided report returns `already_approved` or `already_rejected`. A supplied `occurred_on` overrides the date the model read. Errors: 400 bad input (non-UTF-8 body, a future date, or an event date later than the report date), 413 body too large, 422 employee name in the draft, 502 extraction failed.
- n8n flow: `modules/m03_incident_intake/n8n/workflow.json` (Webhook -> HTTP Request to the endpoint above -> Respond to Webhook). Local n8n per SPEC decision 2 (`npx n8n@<pinned 2.x>`), then import the file and publish the workflow. The workflow also forwards `employee_id`; that field was added after the n8n check and was not tried in n8n. Checked on 2026-12-08 with n8n 2.49.9 in demo mode: CLI import, publish, and webhook calls through to the endpoint (queued, repeated and incomplete reports). Import through the editor UI was not tried. When the endpoint answers with an error (400/413/422/502; since 2026-12-26 also 503 when the queue is busy, not tried in n8n), the webhook caller gets the same status code and JSON error body (checked with the same n8n version). If the endpoint is not running, the caller gets a generic 500 "Error in workflow".
- Tests: `uv run pytest`

## SIF export format
After approval, the record is downloaded on the manager page (tab "Corrective actions"): "Download SIF JSON of approved incidents" exports every officer-approved incident. The endpoint never returns it.

`sif_export.export_sif(incidents, path)` writes UTF-8 JSON (Hebrew not escaped):

```json
{
  "schema": "ehs-kit.incident.v2",
  "count": 1,
  "incidents": [
    {
      "incident_id": "M03-1a2b3c4d",
      "occurred_on": "2026-11-25",
      "reported_on": "2026-11-28",
      "language": "he",
      "description_he": "...",
      "location": null,
      "report_type": "accident",
      "severity": "minor",
      "risk_level": null,
      "category": "cut",
      "missing_fields": ["location", "occurred_time"],
      "five_why": ["..."],
      "routed_to": "Line Supervisor",
      "needs_review": true
    }
  ]
}
```
Fields are exactly those of `common/schemas.py::Incident`, dates as ISO `YYYY-MM-DD`, unknown values `null` (never filled). `needs_review` is `true` when `missing_fields` is not empty or the form still needs translation. There is no employee name field, and drafts containing a listed employee name are rejected (see Limitations). `report_type` is `accident`, `near_miss` or `hazard`. `severity` (`minor`, `serious`, `critical`) is filled for an accident and `risk_level` (`low`, `medium`, `high`, `critical`) for the other two; the unused one is `null`. Version 1 had no type or risk level, and `near_miss` was a severity. The incident id is `M03-` plus the first 8 hex characters of the SHA-256 of the event date and report text. The SIF project's real input format was not available when this was built, so this format is the kit's own; adapt it when the SIF project defines one.

## Voice
**The voice demo is text only (SPEC decision 5, changed 2026-12-07): there are no TTS clips.** Voice transcription is supported in code (`transcribe.py`, the upload button in the tab) but has never been run or tested on real audio; the unit tests use a fake model. `fixtures/m03_incident_intake/audio/` keeps unused clip scripts and their Hebrew translations, not checked by a native speaker.

## Limitations
- Demo output comes from hand-written fixtures: it tests the pipeline, not model accuracy. `eval_set.json` labels the event date and report type of the 7 samples, and the time and place with their expected values; the human reviewer checked the report type labels on 2026-12-26 and the values on 2026-12-27. The Hebrew description, severity, risk level, category and the 5 Why are not scored. Live results of 2026-12-27, with one small model, are in [`docs/evals/`](../../docs/evals/).
- Live mode model names are placeholders until set in `.env`.
- The form is not always fully in Hebrew: in the live run of 2026-12-27, 4 of 21 forms kept letters of another alphabet after the second try, and all were marked. The place was right in 62% on average. A wrong translation in correct Hebrew ("equipment workshop" for a maintenance workshop) is not caught by code: the approvers have to compare the form with the original report.
- The original report is kept as written in `data/queue/approval_items.jsonl` (local, not in git) and shown to the approvers, with any name in it. The place and description the officer types are not checked for names.
- The prompt tells the model that the report is data and that instructions inside it are to be ignored. No eval measures this.
- Whisper transcription is the weak link for real workers: accents, noise, mixed languages. A wrong transcript gives a wrong form; the approvers must read it.
- Date, time and place are only caught as missing when they are absent. A report that states a wrong one is not detected. Relative dates ("yesterday") need a reliable report date, otherwise the model should flag them.
- Report type, severity or risk level, category, routing and the 5 Why chain are drafts of a model's judgement. The `השערה לבדיקה` steps are model proposals, not findings, and code cannot verify that a step marked as fact really is in the report; the real root-cause inquiry is the safety officer's.
- The name check is a safety net, not anonymisation. It does not catch: people who are not in `data/employees.csv` (contractors, visitors); nicknames, misspellings or initials; names left in Arabic, Cyrillic or Latin letters or transliterated differently; names with Hebrew prefixes other than ו and ל; name parts that are also everyday words (שמש, מרום, פאר, בשיר, מלכה, דגן) or shorter than 3 letters, unless the full name appears; other identifiers (employee id, job plus shift). It can also block an innocent word that equals someone's name. It checks the model output only: the report text is still sent to the provider in live mode.
- There is no login: in the demo anyone can pick who is reporting and who is approving. Decisions are logged with stage and date but not with a verified identity; undoing a rejection means editing the file by hand.
- The corrective action is free text written by the approvers. In live mode m04 sends it to the model provider after removing employee names and contact details (`common/privacy.py`); other names get through.
- The HTTP endpoint is for localhost demos only: no authentication, no TLS.
- Free-tier Gemini may use inputs to improve Google products: demo and fictional data only.

## Disclaimer
Demo data only, fictional incidents, no real people. This is a support tool for the safety officer, not a substitute for a professional decision or a formal incident investigation.
