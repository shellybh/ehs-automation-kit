# SPEC – EHS Automation Kit

Source of truth for builders: intent, decisions, data contracts and module specs. Decisions are dated where they were taken or changed.

## 1. Intent and why
Five small automations for the routine work of a plant safety officer, each turning a manual EHS (environment, health and safety) process into an automated one. They connect into one flow: photo findings and incident reports that the direct manager and then the safety officer approve become corrective actions, overdue actions and items left waiting for approval are flagged to a higher level, and approved incidents and findings feed the monthly toolbox talk. The LLM only drafts, a person decides, and the demo runs with no API key.

## 2. Goals, non-goals, anti-goals
**Goals**
- 5 modules, each small enough to build in 1–3 Claude Code sessions and demo in under 2 minutes.
- One Streamlit app with a tab per module that runs with **no API key** (demo mode on saved fixtures).
- Each module has pytest tests. The two LLM-judgment modules (photo hazards, corrective actions) also have a small eval set with a measured score.
- One approval queue connects it into one system: what the safety officer approves (photo findings and incident reports) feeds the corrective-action queue and the toolbox talk.

**Non-goals (out of scope)**
Procedure gap analysis, the SIF model, user permissions, links to real systems (ERP, LMS), real WhatsApp messages (the demo takes text; audio upload is supported in code but untested, see decision 5).

**Anti-goals (a failure even if it works)**
- Any real data: no real employer, private system, employee name or real incident. Everything is fictional.
- An LLM where fixed rules are enough (dates, frequencies, overdue checks are Python).
- Wrong professional content (a wrong regulatory frequency means a missed check or training). Hence decision 4b.
- An LLM that fills a missing field with a guess. It must flag the field as missing.

## 3. Decisions (2026-11-30)
| # | Question | Decision |
|---|---|---|
| 1 | Presentation | One Streamlit app, a tab per module, on saved fixtures by default. A GIF per tab in the README |
| 2 | Where n8n runs | Locally with `npx n8n@<pinned 2.x>` (the npm path is deprecated from n8n 3.0, so the version is pinned). The workflow is exported as JSON into the repo. The Streamlit demo does **not** depend on n8n |
| 3 | LLM provider | Thin layer `common/llm.py`. **Gemini free tier is the default** for live mode (demo data only: Google uses free-tier data to improve its products). **Claude is optional** (Haiku 5.5; Sonnet 5.5 for comparison), needs a paid API key |
| 4a | Module m01 matrix | Harmful noise, periodic safety training, work at height, forklift operation. **No chemicals or dust**: the README Limitations section explains why (frequency depends on environmental monitoring results and further conditions) |
| 4b | Frequencies and sources | An agent drafts `docs/m01_matrix_draft.md` with links to official sources. **A safety officer verifies every row before m01 is built.** An unverified row is left out |
| 5 | Voice demo (m03) | **Changed 2026-12-07:** text only, no TTS clips. Voice transcription (faster-whisper) is supported in code but has never been run or tested on real audio, and the m03 README says so. (Original 2026-11-30 decision: synthetic TTS clips in he/ar/ru) |
| 6 | Images (m02) | About 10 images, no identifiable people, no company names, with `CREDITS.md`: free-licence photos (e.g. Wikimedia Commons) or, where none can be found, synthetic images generated with an image model and marked as synthetic (GP: 3 real + 5 synthetic). A safety officer approves each image and labels the expected hazards (eval ground truth) |
| 7 | Approvals (**2026-12-13**) | One approval queue for m02 and m03: the reporter's direct manager, then the safety officer (a reporter with no manager: the officer only). A manager's rejection is a recommendation; only the officer ends an item, and every rejection needs a reason. A serious or critical accident, or a near miss, hazard or photo finding with a critical risk, waits at both from the start, and the officer may decide first. The officer may correct the report type and the severity or risk level; the model's value is kept (**these three rules: 2026-12-25**). Owner from a list. Items waiting too long are escalated in plain Python. Design: `docs/superpowers/specs/2026-12-13-shared-approval-queue-design.md` |

**Change from the original spec (decision 3):** the doc's runtime model table (Haiku 5.5 in every module, Batch API in the toolbox talk) applies to the optional Claude path only. The README "cost per 100 operations" table shows Gemini free tier = $0; Claude figures come from list prices (Haiku 5.5 $0.10 / $0.50 per 1M input/output tokens, Sonnet 5.5 $2 / $10) until live runs are logged.

## 4. Shared principles
- **Demo mode by default.** `EHS_MODE=demo` reads saved responses from `fixtures/`; no key, no cost. `EHS_MODE=live` calls the provider set by `EHS_LLM_PROVIDER` (`gemini` default, or `claude`).
- **Keys only in `.env`** (gitignored); `.env.example` lists the names with empty values. Never print a key.
- **Cost log per call:** provider, model, input/output tokens, estimated cost, to `logs/llm_calls.jsonl` (gitignored).
- **Structured output** validated with Pydantic. On a broken response, one retry, then a clear error, never a silent default.
- **Disclaimer in every README:** a support tool for the safety officer, not a substitute for a professional decision.
- **Every module has its own folder,** a one-page README (the problem in the plant, what is automated, how to run) and its own tests. Modules connect through local queue files (`data/queue/`).
- **Shared code once** in `common/`. Fictional plant data once in `data/`.
- **Security:** gitleaks job in CI; `.env` ignored.

## 5. Repo layout
Folders are numbered by build order. Python packages can't start with a digit, so they use an `mNN_` prefix (lead's call).

```
ehs-automation-kit/
  common/            llm.py, config.py, data.py, schemas.py, cost_log.py
  data/              fictional plant: employees, roles, exposures, incidents, corrective actions (CSV/JSON)
  fixtures/          saved LLM responses for demo mode, per module
  modules/
    m01_compliance_dates/    spec module 3
    m02_photo_hazards/       spec module 5
    m03_incident_intake/     spec module 1 (incl. n8n/workflow.json)
    m04_corrective_actions/  spec module 4
    m05_toolbox_talk/        spec module 6
  app/streamlit_app.py       tab registry; each module adds its own ui.py
  tests/
  docs/              matrix draft, reviews/wave-N/, diagram
  .github/workflows/ ci.yml (gitleaks + pytest + README sections check), schedules for m01, m04, m05
```

## 6. Data contracts (fixed in wave 0, `common/schemas.py`)
Parallel waves depend on these; changing one needs the lead's approval.
- `Employee`, `Role`, `Exposure`: fictional plant (Faker `he_IL`).
- `Requirement` (exposure/role → check or training, frequency in months, source URL, `verified: bool`) and `ComplianceItem` (employee, requirement, last done, next due, status).
- `Finding` (m02 output: hazard, risk level, suggested corrective action, image ref).
- `Item` and `Decision` (`common/approvals.py`, **added 2026-12-13**): a submitted incident or finding with its reporter and date, and one approve or reject per stage (manager, officer), with the officer's corrected level if it was changed. An item's status is derived from its decisions.
- `ActionEvent` (`modules/m04_corrective_actions/actions.py`, **added 2026-12-25**): reported done, sent back or closed, with who, when and a note. The owner or the officer reports done; only the officer closes, and must write how it was verified. An action's state is its last event.
- `CorrectiveAction` (m04 input queue: text, owner, due date, source = incident/finding/manual; plus classification fields filled by m04).
- `Incident` (m03 output: structured Hebrew form, report type (`accident`, `near_miss`, `hazard`: **added 2026-12-25**), severity for an accident or risk level for the other two, category, missing fields list, 5 Why draft, routed-to role). Also exported as JSON for the separate SIF project (format documented in m03 README).

**Wave 0 additions (approved at G0, 2026-11-30):**
- `Exposure.last_done: date | None`: the source of "last done" for m01 (no separate completions file).
- `Exposure.kind` is one of `noise`, `work_at_height`, `forklift`, `general` (`general` = periodic safety training, every employee has it). Matches decision 4a.
- `Employee.manager_id` (weekly email per manager in m01); `Incident.language` (he/ar/ru), `Incident.location`, `Incident.occurred_on` (monthly filter in m05); `CorrectiveAction.source_ref`, `CorrectiveAction.status` (open/closed, for overdue escalation in m04).
- Incidents carry **no employee name**. m05's "no name in prompt or output" test injects names into its own test input.

## 7. Modules
| ID | Spec # | Module | Input → output | Tech | Non-trivial part | Done when |
|---|---|---|---|---|---|---|
| m01 | 3 | Compliance dates (medical checks and training) | employee × role × exposure → what is due and when, exceptions list, weekly email per manager (written as a file) | Python + Pandas + GitHub Actions, **no LLM** | the exposure→requirement matrix is based on official sources; README explains "why no AI" | only verified rows used; tests cover due/overdue/edge dates; scheduled Action produces the report |
| m02 | 5 | Photo from a safety walk → findings | image → hazards with risk level and suggested corrective action, sent for approval (manager, then officer) | vision LLM (Gemini default, Claude optional) | each finding is approved on its own and then becomes a task checked in m04; images downscaled before sending | eval on ~10 labelled images with a recall score; demo works on fixtures |
| m03 | 1 | Incident and near-miss report analyser | voice note or free text (Hebrew, Arabic, Russian) → structured Hebrew form, report type, severity or risk level, category, 5 Why draft, routing, then approval (manager, then officer) | faster-whisper (local) + LLM structured JSON + n8n | multilingual production workers; missing fields are flagged, never guessed | tests on text fixtures in 3 languages; n8n workflow JSON in repo (no audio clips: decision 5, 2026-12-07) |
| m04 | 4 | Corrective-action quality checker | actions table → hierarchy-of-controls class, stronger suggestion, escalation of overdue actions | LLM classification + GitHub Actions (escalation) | classification follows the hierarchy of controls | eval set of ~20 labelled actions with an accuracy score; overdue escalation is plain Python |
| m05 | 6 | Toolbox talk | this month's approved incidents and findings, with their corrective actions → a short talk (about 2 minutes, 150-500 words) and 3 questions, no names | LLM + GitHub Actions (monthly) | built on m03 data; removes personal details automatically (tested) | test proves no employee name reaches the prompt or the output |

## 8. Left to builders (builder's call, note it in the module README)
- Exact Gemini free-tier model names (check the pricing page at build time; must support image input for m02).
- How n8n reaches the Python code (recommended: n8n Webhook → HTTP Request to a small local endpoint in m03).
- Whisper model size (start small; CI never downloads a model, tests use text fixtures).
- GIF capture method for the README (e.g. Playwright screenshots + a GIF encoder).
- Python 3.12 for the venv and CI (widest wheel support).
