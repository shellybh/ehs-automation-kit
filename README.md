# EHS Automation Kit

**Five small automations for a plant safety officer's routine work, built so that dates stay plain Python, an LLM only drafts, and a person decides. Runs with no API key.**

[עברית](#ערכת-אוטומציות-ehs)

All data is fictional. Every LLM answer you see in the demo is a hand-written fixture. Results against a live model are in [Evaluation](#evaluation).

## Demo

One Streamlit app in demo mode, with two pages: **For employees** (m02 photo hazards, m03 incident intake) and **For managers** (m01 checks and training due, m04 corrective actions with the approval screen, m05 toolbox talk), one tab per module on each page. Every tab opens with the module name in Hebrew and English on one line, one line that says what it does, and a small process strip. The look is hi-vis (black and yellow, thick frames); the stripe on top of each box shows its purpose: green for what you enter, blue for what the system found, orange for what you do. The GIFs are recorded by [`scripts/capture_gifs.py`](scripts/capture_gifs.py).

### m01 Checks and training due (no LLM)
Which periodic checks and trainings are due or overdue, and a weekly e-mail file per manager. [Module README](modules/m01_compliance_dates/README.md)

![m01 tab: overdue counts, exceptions and a manager e-mail preview](docs/gifs/m01.gif)

### m02 Photo hazards
A safety-walk photo becomes draft findings. The person who took it sends them for approval: first the direct manager, then the safety officer (a critical finding reaches the officer at once). Only officer-approved findings become corrective actions. [Module README](modules/m02_photo_hazards/README.md)

![m02 tab: a photo, its findings sent for approval, approved by the manager and then by the safety officer](docs/gifs/m02.gif)

### m03 Incident intake
A worker's report in Hebrew, Arabic or Russian becomes a structured Hebrew form: an accident (with a severity), or a near miss or a hazard (with a risk level). Missing fields are flagged. The direct manager writes the corrective action, owner and due date; both see the original report next to the form. The safety officer may edit the action and correct the place, the description, the report type and the level, and approves or rejects. A manager's rejection is a recommendation: the officer decides. A serious or critical accident, and a near miss or a hazard with a critical risk, reach the officer at once, without waiting for the manager. A worker with no manager goes to the officer only. [Module README](modules/m03_incident_intake/README.md)

![m03 tab: a Russian report turned into a Hebrew form with missing location and time, approved by the manager and then by the safety officer](docs/gifs/m03.gif)

### m04 Corrective actions
One approval screen for reports and photo findings (manager, then safety officer); escalation of overdue actions and of items left waiting, in plain Python; a draft message to the person assigned to each approved action (not sent); closing an action only after the safety officer writes how it was verified; a hierarchy-of-controls class with a stronger suggestion. [Module README](modules/m04_corrective_actions/README.md)

![m04 tab: a draft message to the person assigned to an approved action, the overdue escalation table, an action reported done by its owner and closed by the safety officer, and classified corrective actions](docs/gifs/m04.gif)

### m05 Toolbox talk
The month's approved incidents and photo findings, with their corrective actions, become a short talk (about 2 minutes) in Hebrew and 3 questions. Names are removed before the prompt, and a table shows what the talk is built from. [Module README](modules/m05_toolbox_talk/README.md)

![m05 tab: a Hebrew toolbox talk and three discussion questions](docs/gifs/m05.gif)

## How it works

```mermaid
flowchart LR
    data[("data/<br/>fictional plant")]
    data --> m01["m01 Checks and training due<br/>Python rules, no LLM"]
    m01 --> mail["manager e-mail files"]

    photo["safety-walk photo"] --> m02["m02 Photo hazards<br/>vision LLM"]
    m02 --> ok1{"direct manager<br/>approves"}

    report["report: he / ar / ru"] --> m03["m03 Incident intake<br/>LLM form + Python checks"]
    m03 --> ok1
    ok1 --> ok2{"safety officer<br/>approves"}
    ok2 -->|"corrective action"| m04["m04 Corrective actions<br/>LLM class + Python escalation"]
    m04 --> msg["draft message to the person assigned<br/>(not sent)"]
    ok2 -->|"incidents and findings"| m05["m05 Toolbox talk<br/>Python scrub + LLM"]
    data --> m04
    data --> m05
```

One approval queue makes it one system: photo findings (m02) and incident reports (m03) pass the direct manager and then the safety officer. What the officer approves joins the corrective-action queue (m04) and feeds the toolbox talk (m05). The queue is kept in local JSON-lines files in `data/queue/` (not committed).

| Module | LLM? | Why / why not |
|---|---|---|
| m01 Checks and training due | No | A due date is a fixed legal rule (last done + frequency). It must be the same every time and explainable to an inspector. A model could get it wrong or invent a missing date. |
| m02 Photo hazards | Yes (vision) | Seeing a hazard in a photo cannot be written as rules. The result is a draft; the manager and then the officer approve or reject each finding. |
| m03 Incident intake | Yes | Free text in three languages needs language understanding. Python enforces the missing-field flags, the event date rule and the name check. |
| m04 Corrective actions | Partly | Judging the control level of a free-text action needs a model. Escalation is a date comparison, so it is plain Python. |
| m05 Toolbox talk | Partly | Turning incidents into a readable talk is writing work. The month filter, name scrubbing and "no incident, no talk" rule are plain Python. |

All LLM calls go through one thin layer, [`common/llm.py`](common/llm.py): demo mode reads a saved fixture; live mode calls Gemini (default) or Claude, validates the answer with Pydantic, retries once (telling the model which rule failed), then fails with a clear error.

Automation around the app: GitHub Actions schedules for m01 (weekly), m04 (weekly) and m05 (monthly) that upload report files and send nothing (they run in demo mode on the seeded data only, because `data/queue/` is not in git), and one local [n8n workflow](modules/m03_incident_intake/n8n/workflow.json) for m03. The n8n import and webhook calls were checked with n8n 2.49.9 in demo mode on 2026-12-08 (command-line import; the editor UI import was not tried).

## Evaluation

**Live runs with `gemini-3.5-flash-lite` (the smallest current Gemini model, free tier), 3 repeats of each eval: m02 and m04 on 2026-12-22, m05 on 2026-12-26 and m03 on 2026-12-27, the last two after their prompts changed. These are the only model-quality numbers here.** Mean and range are over the 3 repeats. Reports and the answers behind them: [`docs/evals/`](docs/evals/) (for m05, only the outcome and length of each talk). The demo fixtures are hand-written, so the demo scores further below check the pipeline. They are **not model accuracy**.

| Module | Live result, 3 repeats | What it means |
|---|---|---|
| m02 photo hazards | recall mean 88% (82% to 91%): real photos 2/2 in every repeat, synthetic images mean 85% | The blocked fire extinguisher (img03) was missed in all 3 repeats: the model reported the unstable pallet stack instead, and once listed access to the extinguisher as unclear. The judge is the same model, so the score may be generous |
| m03 incident intake | **0 of 18 missing fields filled in** (date, time or place the report does not state); report type (accident, near miss, hazard), event date and time of day correct in 7/7 reports in every repeat; **place correct: mean 62% (57% to 71%)**, 5/7, 4/7, 4/7 | The 18 are few: 6 missing fields in 3 of the 7 reports, times 3 repeats. They are counted after Python blanks what the model listed as missing, so this measures the whole pipeline, not the model alone. **The place is the weak field:** in all 3 repeats a maintenance workshop became an "equipment workshop" (ar_02), in correct Hebrew, so no check caught the wrong place; in all 3 the model joined the place in a Hebrew report (he_03) to the next word; in 2 of 3 the "production corridor" of another Arabic report (ar_01) came out as a non-word with an Arabic letter. 4 of the 21 forms kept letters of another alphabet after a second try, and all 4 were marked "needs translation" for the approvers. Seven short reports are a small set |
| m04 corrective actions | accuracy mean 97% (91% to 100%): 20/22, 22/22, 22/22 | Both misses were the 2 "not enough information" actions, classed as administrative in one repeat. The 22 actions are short and clear: an easy set |
| m05 toolbox talk | 36/36 valid talks; 0 names in prompts or talks | The 0 is weak evidence: none of the 30 demo events behind the talks contains a name or a contact detail. Name removal is checked by unit tests that put employee names in (`tests/test_m05_talk.py`). The talks are still short: 151 to 256 words, mean 184, and only 10 of 36 reached the 200 to 350 the prompt asks for (the minimum is 150) |

**The m05 length rule was relaxed after the first live run.** On 2026-12-19 the rule was 450 to 800 words (a 5-minute talk); the model wrote about 210 words and 0/12 talks were valid. On 2026-12-20 the rule became a short talk of 150 to 500 words, and every later result is measured against that rule. A first run under it, on 2026-12-22, gave 29/36 (6 talks too short; that report was overwritten by the re-run and is not in the repo). The prompt then got a shape to follow (3 or 4 sections of 3 or 4 points, two sentences each), and the retry now tells the model which rule failed. With both changes the result was 34/36 on 2026-12-22; which one helped more was not measured. The 36/36 above is from 2026-12-26, after the demo incidents and the way the prompt describes them (report type, risk level) changed, so the two results are not a like-for-like comparison.

What the live runs also found: the first m04 run failed on the 2 "not enough information" actions because our schema required a rationale the model rightly left empty (fixed, with a test). Providers answer 429 and 5xx under load, and the free tier allows about 15 calls a minute, so `common/llm.py` waits and retries (up to 155 seconds in an eval; in the app up to 30 seconds, with a message on the screen). A stronger model (`gemini-3.5-flash`) was too slow to finish a run on 2026-12-19 (one trivial call took 116 s), so it was not measured.

| Check | Result (demo mode, fixtures) | What it shows |
|---|---|---|
| `pytest` | 610 passed | Rules, validation, queues, privacy checks, UI and workflow files |
| m02 recall on 8 labelled images | 11/11 = 100% | Pipeline and keyword matcher. The fixtures were written to match the labels |
| m03 fields on 7 sample reports | date, time, place and report type 7/7; 0 invented | Pipeline and scoring |
| m04 accuracy on 22 labelled actions | 19/22 = 86% | Pipeline and scoring. The 3 misses were written into the fixture on purpose |

m04 per class: elimination 3/4, substitution 2/4, engineering 4/4, administrative 4/4, PPE 4/4, "not enough information" 2/2.

```bash
uv run pytest
uv run python -m modules.m02_photo_hazards.eval
uv run python -m modules.m04_corrective_actions.eval
uv run python -m modules.m03_incident_intake.eval
uv run python -m modules.m05_toolbox_talk.eval
```

In live mode, `--runs 3` repeats an eval and shows mean and range, and `--out file.json` saves the details of every answer.

- Labels: the m02 labels were approved before use (who approved each one and when: [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md)); a safety officer verified the m04 labels (2026-12-08); the human reviewer checked the m03 labels against the report texts (2026-12-22), the report type labels, which were added later (2026-12-26), and the time and place values (2026-12-27).
- m02 measures recall only; extra findings are not penalised. Its LLM judge runs on the same provider and model as the analyzer, which risks self-grading bias.
- m03 compares the event date and the time with the labels. A place counts as correct when it has the expected key words, no known misreading and no letters of another alphabet. The eval also checks that fields are flagged as missing exactly when the text does not state them, and that a date, time or place the text does not state was not filled in; it does not look for invented details in the description or the 5 Why. The Hebrew description, severity, risk level, category and the 5 Why are not scored. m05 checks for names and contact details in the prompt and in the talk, and the talk's shape and length.

## Limitations

- **Model quality is measured on one small model.** `gemini-3.5-flash-lite`, 3 repeats per eval (see Evaluation). Claude and larger Gemini models were not measured. The sets are small, so one more miss moves a score by several points.
- **Live path is tested only with Gemini.** `.env.example` leaves the model names empty on purpose; names change fast (`gemini-2.5-flash` was already closed to new users in December 2026). The optional Claude path in `common/llm.py` caps output at `max_tokens=8192` and has never run against the real API; a cut-off answer from either provider now raises a clear error.
- **Demo mode answers only the saved samples:** the 8 eval images, 7 sample reports, the seeded actions and the November 2026 talk. Items approved during the demo do not change that talk: choose their month in the m05 tab to see them in its events table.
- **Voice notes** are supported in code (faster-whisper) but have never been run on real audio.
- **Privacy checks are a safety net, not anonymisation.** m03, m04 and m05 look for names from the employee list and, in m04 and m05, some contact formats. Contractors, nicknames and misspellings get through. In m03 live mode the raw report text reaches the provider. The raw text is also kept in the local queue file and shown to the approvers, with any name in it; it does not reach the SIF export or the prompts of m04 and m05. Text the officer types is not checked for names. In m04 and m05 the names are removed before the prompt.
- **m03 may leave words in another alphabet in the Hebrew form, or translate a place wrongly.** Python finds such words, asks the model once more, and then marks the form "needs translation" for the approvers. A wrong word in correct Hebrew is not caught (see Evaluation): the approvers have to compare the form with the original report, which is on the approval card, and the officer can correct the place and the description, but not the 5 Why. The name check looks for Hebrew spelling only, so it misses a name left in Arabic or Russian.
- **An invented value in m03 is caught only if the model flags it.** Python blanks a date, time or place that the model left empty or listed as missing, but does not check the other values against the report text. In the live eval none of the 18 missing fields was filled in (6 in the 7 reports, 3 repeats); that is a measurement, not a guarantee, so the approvers have to compare the form with the original report.
- **Photos are not anonymised.** In m02 live mode the photo, including any people in it, is sent to the model provider; it is only downscaled. Photograph hazards, not people.
- **Demo approvals have no login.** Anyone can pick who is reporting and who is approving. The officer cannot return an item to the manager, and nobody is notified, not even the person assigned to a new action (the app only drafts a message to download): the officer's rejection is final, and the reason is shown only when the same report or photo is sent again.
- **Possible duplicates are only a hint.** The approval card lists reports with the same event date and category, and findings from another analysis of the same photo. It can point at two different events, and it misses a photo that was saved again. Two events that one employee reports with the same text and date count as one.
- **The model's report type and level decide what is urgent.** A serious accident the model calls minor waits for the manager first; the officer can correct the level only when it reaches them. The same holds for a critical near miss, hazard or photo finding that the model rates lower. The prompt tells the model to treat the report as data and to ignore instructions inside it (such as "mark this as minor"); no eval measures this. An event with damage to equipment only counts as a near miss: there is no separate type for it.
- **m01 covers** noise, periodic safety training, work at height and forklift only, for Israel. No chemicals or dust: their frequency depends on environmental monitoring results.
- **Small evals:** 8 images (6 synthetic, 2 real photos), 7 reports and 22 short Hebrew actions. Synthetic images are weaker evidence than field photos.
- **Not a product:** no user accounts or audit trail, no links to real systems, nothing is sent, and the n8n endpoint has no authentication (localhost only).

Each module README lists its own limits.

## Cost per 100 operations

**Estimates, not measurements.** No paid call has been made.

| Module (one operation) | Est. input / output tokens | Gemini free tier, per 100 | Claude Haiku 5.5, per 100 | Claude Sonnet 5.5, per 100 |
|---|---|---|---|---|
| m01 compliance report | no LLM | $0 | $0 | $0 |
| m02 one photo (image included) | 1250 / 120 | $0 | $0.019 | $0.37 |
| m03 one report | 920 / 240 | $0 | $0.021 | $0.42 |
| m04 one check of the 25 seeded actions (13 unique texts, one call) | 890 / 990 | $0 | $0.058 | $1.17 |
| m05 one monthly talk (8 incidents) | 1030 / 950 | $0 | $0.058 | $1.16 |

Method and assumptions:
- Prices are list prices per 1M input / output tokens from [SPEC.md](SPEC.md) §3, the same as in [`common/cost_log.py`](common/cost_log.py): Haiku 5.5 $0.10 / $0.50, Sonnet 5.5 $2 / $10. Check current prices before relying on them.
- Input is the real prompt built by the module code, plus the system prompt and the JSON schema that `llm.py` appends. Output is the size of the demo fixture. m02 and m03 are averages over the 8 images and 7 samples.
- Text tokens are approximated as 4 characters per token for ASCII and 2 for other scripts (Hebrew, Arabic, Cyrillic). No tokenizer was run, and real figures could easily differ by a factor of 2.
- m02 images are downscaled to a longest side of 1024 px; image tokens are approximated as width x height / 750 (about 950 on average).
- In the live run of 2026-12-26, m05 talks had 151 to 256 words; the demo fixture has 265, so the m05 output estimate is probably a little high.
- Not included: the one retry, the second m03 call when words are left in another alphabet, the m02 eval judge call, model reasoning tokens, and batch or prompt-caching discounts (not implemented).
- Gemini free tier has rate limits, and Google may use its data to improve products: demo data only.

## Key design decisions

| Decision | Why | Alternative not taken |
|---|---|---|
| Demo mode with saved fixtures by default | Anyone can run it with no key and no cost; tests are deterministic | A live-only demo: needs a key, costs money, changes between runs |
| Rules in Python wherever a rule exists (dates, overdue, month filter) | Exact, testable, explainable | Asking the LLM for everything |
| m03: Python flags and blanks the date, time or place that the model left empty or listed as missing | A field the model itself is unsure of never looks filled in. An invented value the model does not flag is not caught; the eval measures that | Relying only on the prompt; checking every value against a quote from the report (stronger, not built) |
| Two people approve before anything enters a queue: the direct manager, then the safety officer | The judgement and responsibility stay with people, and everything passes the same two stations | Writing model output straight to the task list; a separate approval flow per module |
| Only rows verified by a safety officer in the m01 matrix, each with an official source | A wrong regulatory frequency is worse than a missing one | Frequencies taken from a model's memory or secondary sites |
| Gemini free tier as the default, Claude optional | Live use can start at $0 | Claude only |
| One thin LLM layer with Pydantic validation | One place for retry, errors and the cost log | A framework, or SDK calls in every module |
| All m04 actions in one call | Fewer calls | One call per action |
| JSON-lines files between modules | Enough for a demo, readable, no setup | A database |
| Streamlit demo independent of n8n | The demo runs with Python alone | Making n8n part of the app |
| Text-only voice demo | Clips could not be produced reliably on the dev machine | Synthetic TTS clips |

## Tech stack

Python 3.12, pandas, Pydantic, Streamlit, Pillow, google-genai and anthropic SDKs, Faker (demo data), pytest, ruff, GitHub Actions (CI with gitleaks, plus three scheduled workflows), n8n (one workflow). Optional extras: `audio` (faster-whisper), `gif` (Playwright, to re-record the GIFs with an installed Microsoft Edge). Exact versions are pinned in [`pyproject.toml`](pyproject.toml).

## About the demo data

- A fictional plant in [`data/`](data/): 40 employees, 7 roles, 93 exposures, 30 incidents and 25 corrective actions, generated by [`scripts/generate_data.py`](scripts/generate_data.py) with Faker `he_IL` and a fixed seed, frozen at 2026-11-30. No real employer, person or incident.
- m02: 8 images: 2 real photos (one free-licence photo from Wikimedia Commons, one taken for this project) and 6 synthetic images generated with Google Gemini, with their prompts. Authors and licences: [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).
- m03: 7 hand-written sample reports (3 Hebrew, 2 Arabic, 2 Russian).
- Fixtures in [`fixtures/`](fixtures/) are hand-written example answers, not model output.
- The m01 requirement matrix with its sources: [docs/m01_matrix_draft.md](docs/m01_matrix_draft.md) (verified by a safety officer on 2026-11-30; not legal advice).

## Run it locally

Needs [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 if missing). No API key. Clone the repository, open a terminal in its folder, then:

```bash
uv sync --extra dev
uv run python -m streamlit run app/streamlit_app.py
```

Tests and reports:

```bash
uv run pytest
uv run python -m modules.m01_compliance_dates.report --today 2026-11-30 --out reports/m01
uv run python -m modules.m04_corrective_actions.escalation --today 2026-11-30
uv run python -m modules.m05_toolbox_talk.talk --month 2026-11 --out reports/m05
```

Live mode (tested with Gemini only): copy `.env.example` to `.env`, set `EHS_MODE=live`, a key and a model name. Demo data only. More detail: [docs/setup.md](docs/setup.md).

## Built with agents

The code was written by Claude Code agents; a safety officer set the scope, verified the professional content and approved each wave.

- **The human part:** setting the scope, verifying the m01 requirement matrix, approving the images and labelling their expected hazards, verifying the m04 labels, and approving the gates between waves.
- **The agents' part:** a lead session split the work into waves; builder subagents (Sonnet or Haiku) wrote tests and code, each in its own git worktree; a read-only review agent wrote a one-page review per module.

The process, the model table, the task log and the per-module reviews are in [docs/process/](docs/process/).

## License

Code: [MIT](LICENSE). The images in `modules/m02_photo_hazards/eval_images/` are not covered by it: each keeps the terms listed in [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).

## Disclaimer

A support tool for the safety officer, not a substitute for a professional decision, an official inspection or an incident investigation. Demo data only. Not legal advice: check the current regulations before relying on any date.

---

<div dir="rtl">

# ערכת אוטומציות EHS

**חמש אוטומציות קטנות לעבודה השוטפת של ממונה בטיחות במפעל: תאריכים מחושבים בפייתון רגיל, מודל שפה רק מנסח טיוטה, ואדם מחליט. רץ בלי מפתח API.**

[English](#ehs-automation-kit)

כל הנתונים בדויים. כל תשובת מודל שמופיעה בהדגמה היא fixture שנכתב ביד. תוצאות מול מודל חי נמצאות ב[הערכה](#הערכה).

## הדגמה

אפליקציית Streamlit אחת במצב הדגמה, עם שני דפים: **For employees** (m02 זיהוי מפגעים בתמונה, m03 דיווח על אירוע) ו-**For managers** (m01 מועדי בדיקות והדרכות, m04 פעולות מתקנות עם מסך האישור, m05 שיחת בטיחות), ולשונית לכל מודול בכל דף. כל לשונית נפתחת בשם המודול בעברית ובאנגלית בשורה אחת, שורה שמסבירה מה הוא עושה, ותרשים תהליך קטן. העיצוב בולט לעין (שחור וצהוב, מסגרות עבות); הפס שבראש כל תיבה מראה את תפקידה: ירוק למה שמזינים, כחול למה שהמערכת מצאה, כתום למה שעושים. את ה-GIF מקליט הסקריפט [`scripts/capture_gifs.py`](scripts/capture_gifs.py).

### מודול m01: מועדי בדיקות והדרכות (בלי מודל שפה)
אילו בדיקות והדרכות תקופתיות מגיעות או באיחור, וקובץ דוא"ל שבועי לכל מנהל. [README המודול](modules/m01_compliance_dates/README.md)

![לשונית m01: מספר הפריטים באיחור, חריגים ותצוגה מקדימה של דוא"ל למנהל](docs/gifs/m01.gif)

### מודול m02: זיהוי מפגעים בתמונה
תמונה מסיור בטיחות הופכת לטיוטת ממצאים. מי שצילם שולח אותם לאישור: קודם המנהל הישיר, ואחריו ממונה הבטיחות (ממצא קריטי מגיע לממונה מיד). רק ממצאים שהממונה אישר הופכים לפעולות מתקנות. [README המודול](modules/m02_photo_hazards/README.md)

![לשונית m02: תמונה וממצאים שנשלחים לאישור, אישור מנהל ואישור ממונה](docs/gifs/m02.gif)

### מודול m03: דיווח על אירוע
דיווח עובד בעברית, ערבית או רוסית הופך לטופס מובנה בעברית: תאונה (עם חומרה), או כמעט תאונה ומפגע (עם רמת סיכון). שדות חסרים מסומנים. המנהל הישיר כותב את הפעולה המתקנת, האחראי ותאריך היעד; שניהם רואים את הדיווח המקורי לצד הטופס. ממונה הבטיחות יכול לתקן את הפעולה, את המקום, את התיאור, את סוג הדיווח ואת הדרגה, ומאשר או דוחה. דחייה של מנהל היא המלצה בלבד, והממונה מחליט. תאונה חמורה או קריטית, וכמעט תאונה או מפגע ברמת סיכון קריטית, מגיעים לממונה מיד, בלי לחכות למנהל. עובד בלי מנהל ישיר עובר לממונה בלבד. [README המודול](modules/m03_incident_intake/README.md)

![לשונית m03: דיווח ברוסית שהופך לטופס בעברית, עם מקום ושעה חסרים, ומאושר על ידי המנהל ואחריו הממונה](docs/gifs/m03.gif)

### מודול m04: פעולות מתקנות
מסך אישור אחד לדיווחים ולממצאי תמונה (מנהל, ואחריו ממונה); פעולות באיחור ופריטים שמחכים לאישור יותר מדי זמן מדווחים לדרג גבוה יותר (בפייתון רגיל); טיוטת הודעה לאחראי לביצוע של כל פעולה שאושרה (לא נשלחת); סגירת פעולה רק אחרי שהממונה כתב איך אימת את הביצוע; וסיווג לפי מדרג הבקרות עם הצעה חזקה יותר. [README המודול](modules/m04_corrective_actions/README.md)

![לשונית m04: טיוטת הודעה לאחראי לביצוע, טבלת הסלמה, פעולה שהאחראי דיווח שבוצעה והממונה סגר, ופעולות מתקנות מסווגות](docs/gifs/m04.gif)

### מודול m05: שיחת בטיחות
האירועים וממצאי התמונה שאושרו בחודש, עם הפעולות המתקנות שלהם, הופכים לשיחה קצרה (כ-2 דקות) בעברית ו-3 שאלות. שמות מוסרים לפני ה-prompt, וטבלה מראה ממה השיחה נבנתה. [README המודול](modules/m05_toolbox_talk/README.md)

![לשונית m05: שיחת בטיחות בעברית ושלוש שאלות לדיון](docs/gifs/m05.gif)

## איך זה עובד

</div>

```mermaid
flowchart RL
    data[("data/<br/>מפעל בדוי")]
    data --> m01["m01 מועדי בדיקות והדרכות<br/>חוקי פייתון, בלי מודל"]
    m01 --> mail["קובצי דואל למנהלים"]

    photo["תמונה מסיור"] --> m02["m02 זיהוי מפגעים בתמונה<br/>מודל ראייה"]
    m02 --> ok1{"אישור<br/>המנהל הישיר"}

    report["דיווח: he / ar / ru"] --> m03["m03 דיווח על אירוע<br/>טופס במודל + בדיקות בפייתון"]
    m03 --> ok1
    ok1 --> ok2{"אישור<br/>ממונה הבטיחות"}
    ok2 -->|"פעולה מתקנת"| m04["m04 פעולות מתקנות<br/>סיווג במודל + הסלמה בפייתון"]
    m04 --> msg["טיוטת הודעה לאחראי לביצוע<br/>(לא נשלחת)"]
    ok2 -->|"אירועים וממצאים"| m05["m05 שיחת בטיחות<br/>ניקוי בפייתון + מודל"]
    data --> m04
    data --> m05
```

<div dir="rtl">

תור אישורים אחד הופך את זה למערכת אחת: ממצאי תמונה (m02) ודיווחי אירועים (m03) עוברים מנהל ישיר ואחריו ממונה בטיחות. מה שהממונה אישר נכנס לתור הפעולות המתקנות (m04) ומזין את שיחת הבטיחות (m05). התור נשמר בקובצי JSON-lines מקומיים ב-`data/queue/` (לא נשמרים ב-git).

| מודול | מודל שפה? | למה כן / למה לא |
|---|---|---|
| m01 מועדי בדיקות והדרכות | לא | מועד הבא הוא חוק קבוע (ביצוע אחרון + תדירות). הוא חייב להיות זהה בכל הרצה וניתן להסבר מול מפקח. מודל עלול לטעות או להמציא תאריך חסר. |
| m02 זיהוי מפגעים בתמונה | כן (ראייה) | אי אפשר לכתוב חוקים שמזהים מפגע בתמונה. התוצאה היא טיוטה; המנהל ואחריו הממונה מאשרים או דוחים כל ממצא. |
| m03 דיווח על אירוע | כן | טקסט חופשי בשלוש שפות דורש הבנת שפה. פייתון אוכף את סימון השדות החסרים, את כלל תאריך האירוע ואת בדיקת השמות. |
| m04 פעולות מתקנות | חלקית | שיפוט רמת הבקרה של פעולה בטקסט חופשי דורש מודל. הסלמה היא השוואת תאריכים, ולכן פייתון רגיל. |
| m05 שיחת בטיחות | חלקית | הפיכת אירועים לשיחה קריאה היא עבודת כתיבה. סינון החודש, ניקוי השמות והכלל "אין אירוע, אין שיחה" הם פייתון רגיל. |

כל קריאות המודל עוברות בשכבה דקה אחת, [`common/llm.py`](common/llm.py): מצב הדגמה קורא fixture שמור; מצב חי קורא ל-Gemini (ברירת מחדל) או ל-Claude, מאמת את התשובה עם Pydantic, מנסה שוב פעם אחת (ואומר למודל איזה כלל הופר), ואז נכשל עם שגיאה ברורה.

אוטומציה מסביב לאפליקציה: תזמוני GitHub Actions ל-m01 (שבועי), m04 (שבועי) ו-m05 (חודשי) שמעלים קובצי דוח ולא שולחים דבר (הם רצים במצב הדגמה על נתוני הדמו בלבד, כי `data/queue/` לא נשמר ב-git), ו-[workflow אחד של n8n](modules/m03_incident_intake/n8n/workflow.json) ל-m03. ייבוא ה-workflow וקריאות ה-webhook נבדקו עם n8n 2.49.9 במצב הדגמה ב-2026-12-08 (ייבוא משורת הפקודה; ייבוא דרך ממשק העורך לא נוסה).

## הערכה

**הרצות חיות עם `gemini-3.5-flash-lite` (מודל Gemini הקטן ביותר הנוכחי, שכבה חינמית), 3 חזרות לכל eval: m02 ו-m04 ב-2026-12-22, m05 ב-2026-12-26 ו-m03 ב-2026-12-27, שני האחרונים אחרי שהפרומפטים שלהם השתנו. אלה המספרים היחידים כאן על איכות מודל.** הממוצע והטווח הם על פני 3 החזרות. הדוחות והתשובות שמאחוריהם: [`docs/evals/`](docs/evals/) (ב-m05 רק התוצאה והאורך של כל שיחה). ה-fixtures של ההדגמה נכתבו ביד, ולכן ציוני הדמו בהמשך בודקים את הצינור **ואינם דיוק מודל**.

| מודול | תוצאה חיה, 3 חזרות | מה זה אומר |
|---|---|---|
| m02 זיהוי מפגעים | recall ממוצע 88% (82% עד 91%): צילומים אמיתיים 2/2 בכל חזרה, תמונות סינתטיות 85% בממוצע | המטף החסום (img03) הוחמץ בכל 3 החזרות: המודל דיווח במקומו על ערימת משטחים לא יציבה, ופעם אחת רשם את הגישה למטף כ"לא ברור". השופט הוא אותו מודל, ולכן הציון עשוי להיות מקל |
| m03 דיווח על אירוע | **0 מתוך 18 שדות חסרים מולאו** (תאריך, שעה או מקום שהדיווח לא מציין); סוג הדיווח (תאונה, כמעט תאונה, מפגע), תאריך האירוע והשעה נכונים ב-7/7 דיווחים בכל חזרה; **המקום נכון: ממוצע 62% (57% עד 71%)**, 5/7, 4/7, 4/7 | 18 הוא מספר קטן: 6 שדות חסרים ב-3 מתוך 7 הדיווחים, כפול 3 חזרות. הספירה נעשית אחרי שפייתון מרוקן את מה שהמודל רשם כחסר, ולכן היא מודדת את כל הצינור ולא את המודל לבדו. **המקום הוא השדה החלש:** בכל 3 החזרות סדנת תחזוקה הפכה ל"סדנת הציוד" (ar_02), בעברית תקינה, ולכן שום בדיקה לא תפסה את המקום השגוי; בכל 3 החזרות המודל חיבר את המקום בדיווח בעברית (he_03) למילה שאחריו; ב-2 מתוך 3 "מעבר הייצור" בדיווח אחר בערבית (ar_01) הפך למילה לא קיימת עם אות ערבית. ב-4 מתוך 21 הטפסים נשארו אותיות מאלפבית אחר גם אחרי ניסיון שני, וכל ה-4 סומנו למאשרים "דורש תרגום". שבעה דיווחים קצרים הם סט קטן |
| m04 פעולות מתקנות | דיוק ממוצע 97% (91% עד 100%): 20/22, 22/22, 22/22 | שתי ההחמצות היו 2 הפעולות "אין מספיק מידע", שסווגו כבקרה מנהלית בחזרה אחת. 22 הפעולות קצרות וברורות: סט קל |
| m05 שיחת בטיחות | 36/36 שיחות תקינות; 0 שמות בפרומפטים או בשיחות | ה-0 הוא ראיה חלשה: באף אחד מ-30 אירועי הדמו שמאחורי השיחות אין שם או פרט קשר. הסרת השמות נבדקת בבדיקות יחידה שמכניסות שמות עובדים (`tests/test_m05_talk.py`). השיחות עדיין קצרות: 151 עד 256 מילים, ממוצע 184, ורק 10 מתוך 36 הגיעו ל-200 עד 350 שהפרומפט מבקש (המינימום 150) |

**כלל האורך של m05 הוקל אחרי ההרצה החיה הראשונה.** ב-2026-12-19 הכלל היה 450 עד 800 מילים (שיחה של 5 דקות); המודל כתב כ-210 מילים ו-0/12 שיחות היו תקינות. ב-2026-12-20 הכלל שונה לשיחה קצרה של 150 עד 500 מילים, וכל התוצאות שאחריו נמדדו מול הכלל הזה. הרצה ראשונה לפיו, ב-2026-12-22, נתנה 29/36 (6 שיחות קצרות מדי; הדוח שלה נדרס בהרצה החוזרת ואינו בריפו). אחר כך הפרומפט קיבל מבנה לעקוב אחריו (3 או 4 חלקים של 3 או 4 נקודות, שני משפטים בכל נקודה), והניסיון החוזר אומר עכשיו למודל איזה כלל הופר. עם שני השינויים התוצאה הייתה 34/36 ב-2026-12-22; לא נמדד איזה מהם עזר יותר. ה-36/36 שלמעלה הוא מ-2026-12-26, אחרי שאירועי הדמו והתיאור שלהם בפרומפט (סוג דיווח, רמת סיכון) השתנו, ולכן שתי התוצאות אינן השוואה של אותם תנאים.

מה עוד נמצא בהרצות החיות: הריצה הראשונה של m04 נכשלה על 2 הפעולות "אין מספיק מידע", כי הסכמה שלנו דרשה נימוק שהמודל נכון השאיר ריק (תוקן, עם בדיקה). ספקים עונים 429 ו-5xx בעומס, והשכבה החינמית מאפשרת כ-15 קריאות בדקה, ולכן `common/llm.py` מחכה ומנסה שוב (עד 155 שניות ב-eval; באפליקציה עד 30 שניות, עם הודעה במסך). מודל חזק יותר (`gemini-3.5-flash`) היה איטי מדי כדי להשלים הרצה ב-2026-12-19 (קריאה פשוטה אחת לקחה 116 שניות), ולכן לא נמדד.

| בדיקה | תוצאה (מצב הדגמה) | מה היא מראה |
|---|---|---|
| `pytest` | 610 עברו | חוקים, אימות, תורים, בדיקות פרטיות, ממשק וקובצי workflow |
| recall של m02 על 8 תמונות מתויגות | 11/11 = 100% | הצינור ומתאם מילות המפתח. ה-fixtures נכתבו כך שיתאימו לתוויות |
| שדות m03 על 7 דיווחי הדוגמה | תאריך, שעה, מקום וסוג דיווח 7/7; 0 הומצאו | הצינור והניקוד |
| דיוק m04 על 22 פעולות מתויגות | 19/22 = 86% | הצינור והניקוד. 3 ההחמצות נכתבו ל-fixture בכוונה |

תוצאות m04 לפי קטגוריה: ביטול המפגע 3/4, החלפה 2/4, בקרה הנדסית 4/4, בקרה מנהלית 4/4, ציוד מגן אישי 4/4, "אין מספיק מידע" 2/2.

</div>

```bash
uv run pytest
uv run python -m modules.m02_photo_hazards.eval
uv run python -m modules.m04_corrective_actions.eval
uv run python -m modules.m03_incident_intake.eval
uv run python -m modules.m05_toolbox_talk.eval
```

<div dir="rtl">

במצב חי, `--runs 3` חוזר על eval ומציג ממוצע וטווח, ו-`--out file.json` שומר את הפרטים של כל תשובה.

- תוויות: תוויות m02 אושרו לפני השימוש (מי אישר כל אחת ומתי: [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md)); ממונה בטיחות אימתה את תוויות m04 (2026-12-08); הבודק האנושי בדק את תוויות m03 מול טקסט הדיווחים (2026-12-22), את תוויות סוג הדיווח שנוספו אחר כך (2026-12-26), ואת ערכי השעה והמקום (2026-12-27).
- m02 מודד recall בלבד; ממצאים עודפים לא נענשים. השופט שלו רץ על אותו ספק ואותו מודל כמו המנתח, ויש בכך סיכון להטיית ציון עצמי.
- m03 משווה את תאריך האירוע ואת השעה לתוויות. מקום נחשב נכון כשיש בו מילות המפתח הצפויות, בלי טעות קריאה מוכרת ובלי אותיות מאלפבית אחר. ה-eval בודק גם ששדות מסומנים כחסרים בדיוק כשהטקסט לא מציין אותם, ושתאריך, שעה או מקום שהטקסט לא מציין לא מולאו; הוא לא מחפש פרטים שהומצאו בתיאור או ב-5 Why. התיאור בעברית, החומרה, רמת הסיכון, הקטגוריה וה-5 Why לא נמדדים. m05 בודק שמות ופרטי קשר בפרומפט ובשיחה, ואת המבנה והאורך של השיחה.

## מגבלות

- **איכות המודל נמדדה על מודל קטן אחד.** `gemini-3.5-flash-lite`, 3 חזרות לכל eval (ראו הערכה). Claude ומודלי Gemini גדולים יותר לא נמדדו. הסטים קטנים, ולכן החמצה אחת נוספת מזיזה ציון בכמה נקודות.
- **המסלול החי נבדק רק עם Gemini.** `.env.example` משאיר את שמות המודלים ריקים בכוונה; שמות משתנים מהר (`gemini-2.5-flash` כבר נסגר למשתמשים חדשים בדצמבר 2026). מסלול Claude האופציונלי ב-`common/llm.py` מגביל פלט ל-`max_tokens=8192` ומעולם לא רץ מול ה-API האמיתי; תשובה שנקטעה, אצל כל אחד מהספקים, מעלה עכשיו שגיאה ברורה.
- **מצב הדגמה עונה רק על הדוגמאות השמורות:** 8 תמונות ההערכה, 7 דיווחים לדוגמה, פעולות הדמו והשיחה של נובמבר 2026. פריטים שאושרו בזמן ההדגמה לא משנים את השיחה: בוחרים את החודש שלהם בלשונית m05 כדי לראות אותם בטבלת האירועים.
- **הודעות קוליות** נתמכות בקוד (faster-whisper) אבל מעולם לא הורצו על אודיו אמיתי.
- **בדיקות הפרטיות הן רשת ביטחון, לא אנונימיזציה.** m03, m04 ו-m05 מחפשים שמות מרשימת העובדים, ו-m04 ו-m05 גם חלק מפורמטי יצירת הקשר. קבלנים, כינויים ושגיאות כתיב עוברים. במצב חי ב-m03 טקסט הדיווח המקורי מגיע לספק. הטקסט המקורי גם נשמר בקובץ התור המקומי ומוצג למאשרים, עם כל שם שמופיע בו; הוא לא מגיע לייצוא SIF או לפרומפטים של m04 ו-m05. טקסט שהממונה מקליד לא נבדק לשמות. ב-m04 וב-m05 השמות מוסרים לפני הפרומפט.
- **ב-m03 עלולות להישאר בטופס העברי מילים באלפבית אחר, והמקום עלול להיות מתורגם לא נכון.** פייתון מוצא מילים כאלה, מבקש מהמודל לנסות פעם נוספת, ואז מסמן את הטופס "דורש תרגום" למאשרים. מילה שגויה בעברית תקינה לא נתפסת (ראו הערכה): המאשרים צריכים להשוות את הטופס לדיווח המקורי, שמופיע בכרטיס האישור, והממונה יכול לתקן את המקום ואת התיאור, אבל לא את ה-5 Why. בדיקת השמות מחפשת רק כתיב עברי, ולכן תחמיץ שם שנשאר בערבית או ברוסית.
- **ערך שהומצא ב-m03 נתפס רק אם המודל סימן אותו.** פייתון מרוקן תאריך, שעה או מקום שהמודל השאיר ריק או רשם כחסר, אבל לא בודק את שאר הערכים מול טקסט הדיווח. ב-eval החי אף אחד מ-18 השדות החסרים לא מולא (6 ב-7 הדיווחים, 3 חזרות); זו מדידה ולא ערובה, ולכן המאשרים צריכים להשוות את הטופס לדיווח המקורי.
- **התמונות לא עוברות אנונימיזציה.** במצב חי ב-m02 התמונה, כולל אנשים שמופיעים בה, נשלחת לספק המודל; היא רק מוקטנת. מצלמים מפגעים, לא אנשים.
- **באישורים בהדגמה אין התחברות.** כל אחד יכול לבחור מי מדווח ומי מאשר. הממונה לא יכול להחזיר פריט למנהל, ואין התראות, גם לא לאחראי לביצוע של פעולה חדשה (האפליקציה רק מנסחת הודעה להורדה): דחייה של הממונה היא סופית, והסיבה מוצגת רק כששולחים שוב את אותו דיווח או תמונה.
- **סימון כפילויות הוא רק רמז.** כרטיס האישור מציג דיווחים עם אותו תאריך אירוע ואותה קטגוריה, וממצאים מניתוח אחר של אותה תמונה. הוא עלול להצביע על שני אירועים שונים, ולא מזהה תמונה שנשמרה מחדש. שני אירועים שעובד אחד מדווח עליהם באותו טקסט ותאריך נספרים כאחד.
- **סוג הדיווח והדרגה שהמודל קובע מכריעים מה דחוף.** תאונה חמורה שהמודל סימן כקלה מחכה קודם למנהל, והממונה יכול לתקן אותם רק כשהדיווח מגיע אליו. כך גם כמעט תאונה, מפגע או ממצא מתמונה שהם קריטיים והמודל דירג נמוך יותר. הפרומפט אומר למודל להתייחס לדיווח כנתונים ולהתעלם מהוראות שכתובות בו (למשל "תסמן כקל"); אין eval שמודד את זה. אירוע עם נזק לציוד בלבד נחשב כמעט תאונה: אין לו סוג נפרד.
- **m01 מכסה** רעש, הדרכת בטיחות תקופתית, עבודה בגובה ומלגזה בלבד, לפי הדין בישראל. בלי כימיקלים או אבק: התדירות שלהם תלויה בתוצאות ניטור סביבתי.
- **הערכות קטנות:** 8 תמונות (6 סינתטיות, 2 צילומים אמיתיים), 7 דיווחים ו-22 פעולות קצרות בעברית. תמונות סינתטיות הן ראיה חלשה יותר מצילומי שטח.
- **זה לא מוצר:** אין חשבונות משתמשים או תיעוד פעולות, אין חיבור למערכות אמיתיות, שום דבר לא נשלח, ולנקודת הקצה של n8n אין אימות (localhost בלבד).

כל README של מודול מפרט את המגבלות שלו.

## עלות ל-100 פעולות

**הערכות, לא מדידות.** לא בוצעה אף קריאה בתשלום.

| מודול (פעולה אחת) | טוקנים משוערים קלט / פלט | Gemini free tier, per 100 | Claude Haiku 5.5, per 100 | Claude Sonnet 5.5, per 100 |
|---|---|---|---|---|
| m01 דוח מועדי בדיקות והדרכות | אין מודל שפה | $0 | $0 | $0 |
| m02 תמונה אחת (כולל התמונה) | 1250 / 120 | $0 | $0.019 | $0.37 |
| m03 דיווח אחד | 920 / 240 | $0 | $0.021 | $0.42 |
| m04 בדיקה אחת של 25 פעולות הדמו (13 טקסטים ייחודיים, קריאה אחת) | 890 / 990 | $0 | $0.058 | $1.17 |
| m05 שיחה חודשית אחת (8 אירועים) | 1030 / 950 | $0 | $0.058 | $1.16 |

שיטה והנחות:
- המחירים הם מחירי מחירון למיליון טוקני קלט / פלט מתוך [SPEC.md](SPEC.md) סעיף 3, זהים לאלה שב-[`common/cost_log.py`](common/cost_log.py): Haiku 5.5 $0.10 / $0.50, Sonnet 5.5 $2 / $10. יש לבדוק מחירים עדכניים לפני שמסתמכים עליהם.
- הקלט הוא ה-prompt האמיתי שקוד המודול בונה, בתוספת הוראת המערכת וסכמת ה-JSON ש-`llm.py` מוסיף. הפלט הוא גודל ה-fixture של ההדגמה. ב-m02 וב-m03 זה ממוצע על 8 התמונות ו-7 הדוגמאות.
- טוקני טקסט מוערכים ב-4 תווים לטוקן ב-ASCII ו-2 בכתבים אחרים (עברית, ערבית, קירילית). לא הורץ tokenizer, והמספרים האמיתיים יכולים בקלות להיות שונים פי 2.
- תמונות m02 מוקטנות לצלע ארוכה של 1024 פיקסלים; טוקני התמונה מוערכים כרוחב x גובה / 750 (כ-950 בממוצע).
- בהרצה החיה של 2026-12-26, שיחות m05 היו באורך 151 עד 256 מילים; ב-fixture של ההדגמה יש 265, ולכן הערכת הפלט של m05 כנראה מעט גבוהה.
- לא נכללים: הניסיון החוזר, הקריאה השנייה ב-m03 כשנשארות מילים באלפבית אחר, קריאת השופט בהערכת m02, טוקני חשיבה של המודל, והנחות batch או prompt caching (לא מומשו).
- ל-Gemini free tier יש מגבלות קצב, ו-Google רשאית להשתמש בנתונים לשיפור מוצריה: נתוני דמו בלבד.

## החלטות תכנון מרכזיות

| החלטה | למה | החלופה שלא נבחרה |
|---|---|---|
| מצב הדגמה עם fixtures שמורים כברירת מחדל | כל אחד יכול להריץ בלי מפתח ובלי עלות; הטסטים דטרמיניסטיים | הדגמה חיה בלבד: דורשת מפתח, עולה כסף ומשתנה בין הרצות |
| חוקי פייתון בכל מקום שיש בו חוק (תאריכים, איחורים, סינון חודש) | מדויק, ניתן לבדיקה ולהסבר | לבקש הכול ממודל השפה |
| ב-m03 פייתון מסמן ומרוקן תאריך, שעה או מקום שהמודל השאיר ריק או רשם כחסר | שדה שהמודל עצמו לא בטוח בו לא ייראה מלא. ערך שהומצא בלי סימון לא נתפס, וה-eval מודד את זה | להסתמך רק על ה-prompt; לבדוק כל ערך מול ציטוט מהדיווח (חזק יותר, לא נבנה) |
| שני אנשים מאשרים לפני שמשהו נכנס לתור: המנהל הישיר ואחריו ממונה הבטיחות | השיפוט והאחריות נשארים אצל בני אדם, והכול עובר את אותן שתי תחנות | לכתוב את פלט המודל ישירות לרשימת המשימות; תהליך אישור נפרד לכל מודול |
| רק שורות במטריצת m01 שאומתו על ידי ממונה בטיחות, כל אחת עם מקור רשמי | תדירות רגולטורית שגויה גרועה מתדירות חסרה | תדירויות מזיכרון של מודל או מאתרים משניים |
| Gemini free tier כברירת מחדל, Claude אופציונלי | שימוש חי יכול להתחיל ב-$0 | Claude בלבד |
| שכבת LLM דקה אחת עם אימות Pydantic | מקום אחד לניסיון חוזר, לשגיאות וליומן העלויות | framework, או קריאות SDK בכל מודול |
| כל פעולות m04 בקריאה אחת | פחות קריאות | קריאה לכל פעולה |
| קובצי JSON-lines בין המודולים | מספיק להדגמה, קריא, בלי התקנות | מסד נתונים |
| הדגמת Streamlit לא תלויה ב-n8n | ההדגמה רצה עם פייתון בלבד | להפוך את n8n לחלק מהאפליקציה |
| הדגמת קול בטקסט בלבד | לא ניתן היה להפיק קטעי שמע באופן אמין במחשב הפיתוח | קטעי TTS סינתטיים |

## טכנולוגיות

הפרויקט בנוי עם Python 3.12, pandas, Pydantic, Streamlit, Pillow, ה-SDK של google-genai ושל anthropic, Faker (נתוני דמו), pytest, ruff, GitHub Actions (CI עם gitleaks, ושלושה workflows מתוזמנים), n8n (workflow אחד). תוספות אופציונליות: `audio` (faster-whisper), `gif` (Playwright, להקלטה מחדש של ה-GIF עם Microsoft Edge מותקן). הגרסאות המדויקות נעולות ב-[`pyproject.toml`](pyproject.toml).

## על נתוני הדמו

- מפעל בדוי ב-[`data/`](data/): 40 עובדים, 7 תפקידים, 93 חשיפות, 30 אירועים ו-25 פעולות מתקנות, שנוצרו על ידי [`scripts/generate_data.py`](scripts/generate_data.py) עם Faker `he_IL` ו-seed קבוע, מוקפאים לתאריך 2026-11-30. בלי מעסיק, אדם או אירוע אמיתיים.
- m02: 8 תמונות: 2 צילומים אמיתיים (אחד ברישיון חופשי מ-Wikimedia Commons, ואחד שצולם לפרויקט) ו-6 תמונות סינתטיות שנוצרו עם Google Gemini, עם הפרומפטים שלהן. יוצרים ורישיונות: [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).
- m03: 7 דיווחים לדוגמה שנכתבו ביד (3 בעברית, 2 בערבית, 2 ברוסית).
- ה-fixtures ב-[`fixtures/`](fixtures/) הם תשובות לדוגמה שנכתבו ביד, לא פלט של מודל.
- מטריצת הדרישות של m01 עם המקורות: [docs/m01_matrix_draft.md](docs/m01_matrix_draft.md) (אומתה על ידי ממונה בטיחות ב-2026-11-30; אינה ייעוץ משפטי).

## הרצה מקומית

דרוש [uv](https://docs.astral.sh/uv/) (מתקין את Python 3.12 אם חסר). לא דרוש מפתח API. משכפלים את המאגר, פותחים מסוף בתיקייה שלו, ואז:

</div>

```bash
uv sync --extra dev
uv run python -m streamlit run app/streamlit_app.py
```

<div dir="rtl">

טסטים ודוחות:

</div>

```bash
uv run pytest
uv run python -m modules.m01_compliance_dates.report --today 2026-11-30 --out reports/m01
uv run python -m modules.m04_corrective_actions.escalation --today 2026-11-30
uv run python -m modules.m05_toolbox_talk.talk --month 2026-11 --out reports/m05
```

<div dir="rtl">

מצב חי (נבדק עם Gemini בלבד): מעתיקים את `.env.example` ל-`.env`, מגדירים `EHS_MODE=live`, מפתח ושם מודל. נתוני דמו בלבד. פירוט נוסף: [docs/setup.md](docs/setup.md).

## נבנה עם סוכנים

את הקוד כתבו סוכני Claude Code; ההיקף, אימות התוכן המקצועי ואישור כל גל נעשו על ידי ממונה בטיחות.

- **החלק של האדם:** החלטה על ההיקף, אימות מטריצת הדרישות של m01, אישור התמונות ותיוג המפגעים הצפויים בהן, אימות תוויות m04, ואישור שערי המעבר בין הגלים.
- **החלק של הסוכנים:** סשן מוביל חילק את העבודה לגלים; תת-סוכנים בונים (Sonnet או Haiku) כתבו טסטים וקוד, כל אחד ב-git worktree משלו; סוכן סקירה לקריאה בלבד כתב עמוד סקירה לכל מודול.

התהליך, טבלת המודלים, יומן המשימות והסקירות לכל מודול ב-[docs/process/](docs/process/).

## רישיון

הקוד: [MIT](LICENSE). התמונות בתיקייה `modules/m02_photo_hazards/eval_images/` אינן כלולות בו: לכל אחת התנאים המפורטים ב-[CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).

## הבהרה

כלי עזר לממונה הבטיחות, לא תחליף להחלטה מקצועית, לביקורת רשמית או לתחקיר אירוע. נתוני דמו בלבד. אינו ייעוץ משפטי: יש לבדוק את התקנות העדכניות לפני שמסתמכים על תאריך כלשהו.

</div>
