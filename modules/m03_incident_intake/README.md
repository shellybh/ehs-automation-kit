# m03 Incident intake

## The problem
Production workers report incidents and near misses by voice note or a few lines of free text, in Hebrew, Arabic or Russian. The safety officer has to turn each one into a Hebrew form, judge severity and category, start a root-cause analysis and decide who handles it. Reports are often incomplete (no place, no time), and the form usually gets "filled in" by assumption.

## What is automated
Report (text; voice notes are supported in code but untested, see "Voice") -> structured Hebrew form: description, location, event date, report date, severity, category, 5 Why draft, routed-to role. The LLM extracts and drafts; the reporter's manager approves.

- **Missing fields are flagged, never guessed.** The prompt tells the model to return `null` for anything not stated. In addition, Python enforces it: date, time and location that are null, blank or listed by the model as missing end up in `missing_fields` and stay empty (a field the model lists as missing but filled anyway is blanked).
- Pipeline: `transcribe.py` (faster-whisper, local, lazy import, default model `small`) -> `extract.py` (`common/llm.py`, Gemini default / Claude optional, validated `IncidentDraft` -> `Incident`, one retry then a clear error) -> `store.py` / `sif_export.py` -> optional n8n flow.
- `routed_to` must be one of the plant roles in `data/roles.csv`; any other value fails validation and triggers the retry.
- Language is detected by script (Hebrew / Arabic / Cyrillic letters) in Python, not by the LLM.
- **No event date, no incident.** `occurred_on` (event date) is required and is never filled from `reported_on` (the date the form was filled, default today). Without it, extraction returns `IncompleteReport` ("event date missing"); the tab and the endpoint ask the reporter for the date, and only then is the `Incident` created. An event date later than the report date or later than today, and a report date later than today, are rejected (module, endpoint and tab), whether it was read by the model or typed by the reporter. A date the reporter supplies overrides the date the model read. Missing time and location are only flagged. The time of day has no field in the contract: the prompt asks the model to put it in the Hebrew description, only when the report states it (not verified in code).
- **5 Why draft:** every step is marked `עובדה מהדיווח:` (stated in the report) or `השערה לבדיקה:` (a plausible root cause the model proposes, to verify). Unmarked steps fail validation. Only the 5 Why may contain proposals; form fields are never guessed.
- **No employee names:** after extraction, Python searches the model output for names from `data/employees.csv` and discards the draft on a hit (see Limitations).

## Manager approval and incident store (contract for m05)
The reporter's **direct manager** (`Employee.manager_id`) approves an incident; a reporter with no manager, or a report with no employee id, goes to the safety officer.

1. **Submit** (employee page): the reporter picks their name and submits. The incident is only queued as pending.
2. **Approve** (manager page, tab "Corrective actions"): the approver picks their name, sees only the incidents waiting for them, writes the corrective action and its due date, and approves or rejects.
3. Approval writes the incident to the approved store and a `CorrectiveAction` (`source="incident"`, owner = the approver) to the m04 queue. m04 then tracks it for overdue escalation. The approver writes the action, not the model, so the m04 AI check is not grading its own text.

Files in `data/queue/` (gitignored), UTF-8 JSON lines, append-only:

| File | Content |
|---|---|
| `m03_incidents.jsonl` | approved incidents, one `Incident` (`common/schemas.py`) per line |
| `m03_pending.jsonl` | incidents submitted in the app or through the endpoint / n8n, waiting for approval |
| `m03_reporters.jsonl` | who reported each one, kept out of the incident record so it never reaches a prompt or the SIF export |
| `m03_rejected.jsonl` | ids of rejected incidents |

An `incident_id` is stored once. The id hashes the event date and the report text, so re-sending the same report is safe (a rejected one stays rejected); a reworded report of the same event gets a new id.

The endpoint takes an optional `employee_id` (the reporter); an unknown id is rejected with 400.

**m05 reads two sources:** the seeded `data/incidents.json` and the approved store `m03_incidents.jsonl`. It never reads the pending or rejected files. The store may not exist yet (treat as empty). To select a month, filter on `occurred_on`, not `reported_on`.

## How to run
- Demo (no API key): `uv run python -m streamlit run app/streamlit_app.py`, tab "Incident intake". Demo reads `fixtures/m03_incident_intake/<sample>.json`: hand-written example responses (not model output) for the sample reports in `fixtures/m03_incident_intake/inputs/` (`he_02` and `ru_02` lack place and time, `he_03` lacks the event date, on purpose).
- Live: set `EHS_MODE=live`, a key and a model name in `.env`. Cost is logged by `common/cost_log.py`.
- Voice notes (never run on real audio): `uv sync --extra audio` (optional extra, pinned; the first run downloads the model from the Hugging Face hub). Then upload a clip in the tab or call `transcribe_audio(path)`. Tests and CI never download a model.
- n8n endpoint: `uv run python -m modules.m03_incident_intake.server` (127.0.0.1:8765, no auth, demo data only). `POST /incident` with `{"text": "...", "occurred_on": "2026-12-03", "reported_on": "2026-12-05"}` (both dates optional) returns only `{"status": "pending_approval", "incident_id": "M03-...", "message": "..."}` (no report content, no SIF record), or `{"status": "incomplete", "reason": "event_date_missing", ...}` (HTTP 200; resend with `occurred_on`). Re-sending a decided report returns `already_approved` or `already_rejected`. A supplied `occurred_on` overrides the date the model read. Errors: 400 bad input (non-UTF-8 body, a future date, or an event date later than the report date), 413 body too large, 422 employee name in the draft, 502 extraction failed.
- n8n flow: `modules/m03_incident_intake/n8n/workflow.json` (Webhook -> HTTP Request to the endpoint above -> Respond to Webhook). Local n8n per SPEC decision 2 (`npx n8n@<pinned 2.x>`), then import the file and publish the workflow. The workflow also forwards `employee_id`; that field was added after the n8n check and was not tried in n8n. Checked on 2026-12-08 with n8n 2.49.9 in demo mode: CLI import, publish, and webhook calls through to the endpoint (queued, repeated and incomplete reports). Import through the editor UI was not tried. When the endpoint answers with an error (400/413/422/502), the webhook caller gets the same status code and JSON error body (checked with the same n8n version). If the endpoint is not running, the caller gets a generic 500 "Error in workflow".
- Tests: `uv run pytest`

## SIF export format
After approval, the record is downloaded on the manager page (tab "Corrective actions"): "Download SIF JSON of approved incidents" exports the whole approved store. The endpoint never returns it.

`sif_export.export_sif(incidents, path)` writes UTF-8 JSON (Hebrew not escaped):

```json
{
  "schema": "ehs-kit.incident.v1",
  "count": 1,
  "incidents": [
    {
      "incident_id": "M03-1a2b3c4d",
      "occurred_on": "2026-12-02",
      "reported_on": "2026-12-05",
      "language": "he",
      "description_he": "...",
      "location": null,
      "severity": "minor",
      "category": "cut",
      "missing_fields": ["location", "occurred_time"],
      "five_why": ["..."],
      "routed_to": "Line Supervisor",
      "needs_review": true
    }
  ]
}
```
Fields are exactly those of `common/schemas.py::Incident`, dates as ISO `YYYY-MM-DD`, unknown values `null` (never filled). `needs_review` is `true` when `missing_fields` is not empty. There is no employee name field, and drafts containing a listed employee name are rejected (see Limitations). `severity` is one of `near_miss`, `minor`, `serious`, `critical`. The incident id is `M03-` plus the first 8 hex characters of the SHA-256 of the event date and report text. The SIF project's real input format was not available when this was built, so this v1 is the kit's own; adapt it when the SIF project defines one.

## Voice
**The voice demo is text only (SPEC decision 5, changed 2026-12-07): there are no TTS clips.** Voice transcription is supported in code (`transcribe.py`, the upload button in the tab) but has never been run or tested on real audio; the unit tests use a fake model. `fixtures/m03_incident_intake/audio/` keeps unused clip scripts and their Hebrew translations, not checked by a native speaker.

## Limitations
- Demo output comes from hand-written fixtures: it tests the pipeline, not model accuracy. There is no eval set for m03 (SPEC requires one only for m02 and m04).
- Live mode model names are placeholders until set in `.env`.
- Whisper transcription is the weak link for real workers: accents, noise, mixed languages. A wrong transcript gives a wrong form; the approver must read it.
- Date, time and place are only caught as missing when they are absent. A report that states a wrong one is not detected. Relative dates ("yesterday") need a reliable report date, otherwise the model should flag them.
- Severity, category, routing and the 5 Why chain are drafts of a model's judgement. The `השערה לבדיקה` steps are model proposals, not findings, and code cannot verify that a step marked as fact really is in the report; the real root-cause inquiry is the safety officer's.
- The name check is a safety net, not anonymisation. It does not catch: people who are not in `data/employees.csv` (contractors, visitors); nicknames, misspellings or initials; names left in Arabic, Cyrillic or Latin letters or transliterated differently; names with Hebrew prefixes other than ו and ל; name parts that are also everyday words (שמש, מרום, פאר, בשיר, מלכה, דגן) or shorter than 3 letters, unless the full name appears; other identifiers (employee id, job plus shift). It can also block an innocent word that equals someone's name. It checks the model output only: the report text is still sent to the provider in live mode.
- There is no login: in the demo anyone can pick who is reporting and who is approving. There is no audit trail of who approved and when; undoing a rejection means editing the file by hand.
- The corrective action is free text written by the approver. It is not checked for names, and in live mode m04 sends it to the model provider.
- The HTTP endpoint is for localhost demos only: no authentication, no TLS.
- Free-tier Gemini may use inputs to improve Google products: demo and fictional data only.

## Disclaimer
Demo data only, fictional incidents, no real people. This is a support tool for the safety officer, not a substitute for a professional decision or a formal incident investigation.
