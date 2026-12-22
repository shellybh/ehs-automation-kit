# EHS Automation Kit

**Five small automations for a plant safety officer's routine work, built so that dates stay plain Python, an LLM only drafts, and a person decides. Runs with no API key.**

[עברית](#ehs-automation-kit-בעברית)

All data is fictional. Every LLM answer you see in the demo is a hand-written fixture, and no module has been run against a live model yet.

## Demo

One Streamlit app in demo mode, with two pages: **For employees** (m02 photo hazards, m03 incident intake) and **For managers** (m01 checks and training due, m04 corrective actions with the approval screen, m05 toolbox talk), one tab per module on each page. Every tab opens with the module name in Hebrew and English on one line, one line that says what it does, and a small process strip. The look is hi-vis (black and yellow, thick frames); the stripe on top of each box shows its purpose: green for what you enter, blue for what the system found, orange for what you do. The GIFs are recorded by [`scripts/capture_gifs.py`](scripts/capture_gifs.py).

### m01 Checks and training due (no LLM)
Which periodic checks and trainings are due or overdue, and a weekly e-mail file per manager. [Module README](modules/m01_compliance_dates/README.md)

![m01 tab: overdue counts, exceptions and a manager e-mail preview](docs/gifs/m01.gif)

### m02 Photo hazards
A safety-walk photo becomes draft findings. The person who took it sends them for approval: first the direct manager, then the safety officer. Only officer-approved findings become corrective actions. [Module README](modules/m02_photo_hazards/README.md)

![m02 tab: a photo, its findings sent for approval, approved by the manager and then by the safety officer](docs/gifs/m02.gif)

### m03 Incident intake
A worker's report in Hebrew, Arabic or Russian becomes a structured Hebrew form; missing fields are flagged. The direct manager writes the corrective action, owner and due date; the safety officer reviews them, may edit them, and approves or rejects. A worker with no manager goes to the officer only. [Module README](modules/m03_incident_intake/README.md)

![m03 tab: a Russian report turned into a Hebrew form with missing location and time, approved by the manager and then by the safety officer](docs/gifs/m03.gif)

### m04 Corrective actions
One approval screen for reports and photo findings (manager, then safety officer); escalation of overdue actions and of items left waiting, in plain Python; a hierarchy-of-controls class with a stronger suggestion. [Module README](modules/m04_corrective_actions/README.md)

![m04 tab: overdue escalation table and classified corrective actions](docs/gifs/m04.gif)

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
    ok2 -->|"incidents and findings"| m05["m05 Toolbox talk<br/>Python scrub + LLM"]
    data --> m04
    data --> m05
```

One approval queue makes it one system: photo findings (m02) and incident reports (m03) pass the direct manager and then the safety officer. What the officer approves joins the corrective-action queue (m04) and feeds the toolbox talk (m05). The queue is two local JSON-lines files in `data/queue/` (not committed).

| Module | LLM? | Why / why not |
|---|---|---|
| m01 Checks and training due | No | A due date is a fixed legal rule (last done + frequency). It must be the same every time and explainable to an inspector. A model could get it wrong or invent a missing date. |
| m02 Photo hazards | Yes (vision) | Seeing a hazard in a photo cannot be written as rules. The result is a draft; the manager and then the officer approve or reject each finding. |
| m03 Incident intake | Yes | Free text in three languages needs language understanding. Python enforces the missing-field flags, the event date rule and the name check. |
| m04 Corrective actions | Partly | Judging the control level of a free-text action needs a model. Escalation is a date comparison, so it is plain Python. |
| m05 Toolbox talk | Partly | Turning incidents into a readable talk is writing work. The month filter, name scrubbing and "no incident, no talk" rule are plain Python. |

All LLM calls go through one thin layer, [`common/llm.py`](common/llm.py): demo mode reads a saved fixture; live mode calls Gemini (default) or Claude, validates the answer with Pydantic, retries once, then fails with a clear error.

Automation around the app: GitHub Actions schedules for m01 (weekly), m04 (weekly) and m05 (monthly) that upload report files and send nothing, and one local [n8n workflow](modules/m03_incident_intake/n8n/workflow.json) for m03. The n8n import and webhook calls were checked with n8n 2.49.9 in demo mode on 2026-12-08 (command-line import; the editor UI import was not tried).

## Evaluation

**One live run was made on 2026-12-19, with `gemini-3.5-flash-lite` (the smallest current Gemini model, free tier, one run per eval). It is the only evidence of model quality here.** The demo fixtures are hand-written, so the demo scores further below check the pipeline. They are **not model accuracy**. Raw outputs: [`docs/evals/`](docs/evals/).

| Module | Live result (`gemini-3.5-flash-lite`) | What it means |
|---|---|---|
| m02 photo hazards | recall 7/15 = 47% (real photos 1/3, synthetic 6/12) | Weak. It misses a third of the labelled hazards on synthetic images and two of three real photos |
| m03 incident intake | event date 5/6, time flagged 5/6, place flagged 4/6, **0 fields invented**, 1 of 7 reports without a valid answer | The "never guess" rule held on all valid answers. Extraction is not reliable yet (one Arabic report missed on all three checks) |
| m04 corrective actions | 22/22 = 100% | The 22 hand-written actions are small and clear, so this is a ceiling on an easy set, not proof of general accuracy |
| m05 toolbox talk | 0/12 valid talks | The model wrote about 210 words (2 calls measured); the schema requires 450 to 800. The check works as designed; this model does not follow the length |

What the live run also found: the first m04 run failed on the 2 "not enough information" actions because our schema required a rationale the model rightly left empty (fixed, with a test). Providers answer 429 and 5xx under load, and the free tier allows about 15 calls a minute, so `common/llm.py` now waits and retries. A stronger model (`gemini-3.5-flash`) was too slow to finish a run that day (one trivial call took 116 s), so it was not measured. The labels for m03 are drafts, not yet checked by the safety officer.

| Check | Result (demo mode, fixtures) | What it shows |
|---|---|---|
| `pytest` | 392 passed | Rules, validation, queues, privacy checks, UI and workflow files |
| m02 recall on 8 labelled images | 13/15 = 87% (real photos 3/3, synthetic 10/12) | Pipeline and keyword matcher. The 2 misses were left out of the fixtures on purpose |
| m04 accuracy on 22 labelled actions | 19/22 = 86% | Pipeline and scoring. The 3 misses were written into the fixture on purpose |

m04 per class: elimination 3/4, substitution 2/4, engineering 4/4, administrative 4/4, PPE 4/4, "not enough information" 2/2.

```bash
uv run pytest
uv run python -m modules.m02_photo_hazards.eval
uv run python -m modules.m04_corrective_actions.eval
uv run python -m modules.m03_incident_intake.eval
uv run python -m modules.m05_toolbox_talk.eval
```

- A safety officer approved the m02 images and labelled the expected hazards, and verified the m04 labels (2026-12-08).
- m02 measures recall only; extra findings are not penalised. In live mode it would use an LLM judge on the same provider as the analyzer, which risks self-grading bias.
- m03 has a small field-extraction check on its 7 sample reports (event date, time and place flagged exactly when the text states them, and nothing invented), with draft labels read from the texts and not yet checked by the safety officer. m05 has a name-leak and shape check (prompt and output, N runs per month). Both are scripts for a live run; in demo mode they only show the pipeline works.

## Limitations

- **Model quality is measured once, on one small model.** One run of `gemini-3.5-flash-lite` (see Evaluation): m02 recall 47%, m05 produced no valid talk. Claude and larger Gemini models were not measured, and a single run does not show run-to-run variation.
- **Live path is tested only with Gemini.** `.env.example` leaves the model names empty on purpose; names change fast (`gemini-2.5-flash` was already closed to new users in December 2026). The optional Claude path in `common/llm.py` caps output at `max_tokens=8192` and has never run against the real API; a cut-off answer from either provider now raises a clear error.
- **Demo mode answers only the saved samples:** the 8 eval images, 7 sample reports, the seeded actions and the November 2026 talk. Items approved during the demo do not change that talk: choose their month in the m05 tab to see them in its events table.
- **Voice notes** are supported in code (faster-whisper) but have never been run on real audio.
- **Privacy checks are a safety net, not anonymisation.** m03 and m05 look for names from the employee list and, in m05, some contact formats. Contractors, nicknames and misspellings get through. In m03 live mode the raw report text reaches the provider, and in m04 live mode the text of each corrective action is sent as written, with no name check.
- **Photos are not anonymised.** In m02 live mode the photo, including any people in it, is sent to the model provider; it is only downscaled. Photograph hazards, not people.
- **Demo approvals have no login.** Anyone can pick who is reporting and who is approving. The officer cannot return an item to the manager, and nobody is notified: rejection is final, and the reason is shown only when the same report or photo is sent again.
- **m01 covers** noise, periodic safety training, work at height and forklift only, for Israel. No chemicals or dust: their frequency depends on environmental monitoring results.
- **Small evals:** 8 images (5 of them synthetic) and 22 short Hebrew actions.
- **Not a product:** no user accounts or audit trail, no links to real systems, nothing is sent, and the n8n endpoint has no authentication (localhost only).

Each module README lists its own limits.

## Cost per 100 operations

**Estimates, not measurements.** No paid call has been made.

| Module (one operation) | Est. input / output tokens | Gemini free tier, per 100 | Claude Haiku 5.5, per 100 | Claude Sonnet 5.5, per 100 |
|---|---|---|---|---|
| m01 compliance report | no LLM | $0 | $0 | $0 |
| m02 one photo (image included) | 1250 / 120 | $0 | $0.019 | $0.37 |
| m03 one report | 760 / 230 | $0 | $0.019 | $0.38 |
| m04 one check of the 25 seeded actions (13 unique texts, one call) | 890 / 990 | $0 | $0.058 | $1.17 |
| m05 one monthly talk (8 incidents) | 940 / 1620 | $0 | $0.090 | $1.81 |

Method and assumptions:
- Prices are list prices per 1M input / output tokens from [SPEC.md](SPEC.md) §3, the same as in [`common/cost_log.py`](common/cost_log.py): Haiku 5.5 $0.10 / $0.50, Sonnet 5.5 $2 / $10. Check current prices before relying on them.
- Input is the real prompt built by the module code, plus the system prompt and the JSON schema that `llm.py` appends. Output is the size of the demo fixture. m02 and m03 are averages over the 8 images and 7 samples.
- Text tokens are approximated as 4 characters per token for ASCII and 2 for other scripts (Hebrew, Arabic, Cyrillic). No tokenizer was run, and real figures could easily differ by a factor of 2.
- m02 images are downscaled to a longest side of 1024 px; image tokens are approximated as width x height / 750 (about 950 on average).
- Not included: the one retry, the m02 eval judge call, model reasoning tokens, and batch or prompt-caching discounts (not implemented).
- Gemini free tier has rate limits, and Google may use its data to improve products: demo data only.

## Key design decisions

| Decision | Why | Alternative not taken |
|---|---|---|
| Demo mode with saved fixtures by default | Anyone can run it with no key and no cost; tests are deterministic | A live-only demo: needs a key, costs money, changes between runs |
| Rules in Python wherever a rule exists (dates, overdue, month filter) | Exact, testable, explainable | Asking the LLM for everything |
| "Missing, never guessed" enforced in code | A prompt instruction alone is not a guarantee | Trusting the model to return null |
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
- m02: 8 images, 3 free-licence photos from Wikimedia Commons and 5 synthetic images generated with Google Gemini. Authors and licences: [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).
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

Live mode (untested): copy `.env.example` to `.env`, set `EHS_MODE=live`, a key and a model name. Demo data only. More detail: [docs/setup.md](docs/setup.md).

## Built with agents

The code was written by Claude Code agents; a safety officer set the scope, verified the professional content and approved each wave.

- **The human part:** setting the scope, verifying the m01 requirement matrix, approving the images and labelling their expected hazards, verifying the m04 labels, and approving the gates between waves.
- **The agents' part:** a lead session split the work into waves; builder subagents (Sonnet or Haiku) wrote tests and code, each in its own git worktree; a read-only review agent wrote a one-page review per module.

The process and model table are in [ORCHESTRATION.md](ORCHESTRATION.md), the task log in [TASKS.md](TASKS.md).

## Related projects

- **SafetyRAG-HE:** a separate, deeper project (not yet published).
- **SIF:** a separate model project (not yet published). m03 can export incidents as JSON in this kit's own v1 format, which is to be adapted once SIF defines its input.

## License

Code: [MIT](LICENSE). The images in `modules/m02_photo_hazards/eval_images/` are not covered by it: each keeps the terms listed in [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).

## Disclaimer

A support tool for the safety officer, not a substitute for a professional decision, an official inspection or an incident investigation. Demo data only. Not legal advice: check the current regulations before relying on any date.

---

<div dir="rtl">

# EHS Automation Kit בעברית

**חמש אוטומציות קטנות לעבודה השוטפת של ממונה בטיחות במפעל: תאריכים מחושבים בפייתון רגיל, מודל שפה רק מנסח טיוטה, ואדם מחליט. רץ בלי מפתח API.**

[English](#ehs-automation-kit)

כל הנתונים בדויים. כל תשובת מודל שמופיעה בהדגמה היא fixture שנכתב ביד, ואף מודול עדיין לא הורץ מול מודל חי.

## הדגמה

אפליקציית Streamlit אחת במצב הדגמה, עם שני דפים: **For employees** (m02 זיהוי מפגעים בתמונה, m03 דיווח על אירוע) ו-**For managers** (m01 מועדי בדיקות והדרכות, m04 פעולות מתקנות עם מסך האישור, m05 שיחת בטיחות), ולשונית לכל מודול בכל דף. כל לשונית נפתחת בשם המודול בעברית ובאנגלית בשורה אחת, שורה שמסבירה מה הוא עושה, ותרשים תהליך קטן. העיצוב בולט לעין (שחור וצהוב, מסגרות עבות); הפס שבראש כל תיבה מראה את תפקידה: ירוק למה שמזינים, כחול למה שהמערכת מצאה, כתום למה שעושים. את ה-GIF מקליט הסקריפט [`scripts/capture_gifs.py`](scripts/capture_gifs.py).

### m01 מועדי בדיקות והדרכות (בלי מודל שפה)
אילו בדיקות והדרכות תקופתיות מגיעות או באיחור, וקובץ דוא"ל שבועי לכל מנהל. [README המודול](modules/m01_compliance_dates/README.md)

![לשונית m01: מספר הפריטים באיחור, חריגים ותצוגה מקדימה של דוא"ל למנהל](docs/gifs/m01.gif)

### m02 זיהוי מפגעים בתמונה
תמונה מסיור בטיחות הופכת לטיוטת ממצאים. מי שצילם שולח אותם לאישור: קודם המנהל הישיר, ואחריו ממונה הבטיחות. רק ממצאים שהממונה אישר הופכים לפעולות מתקנות. [README המודול](modules/m02_photo_hazards/README.md)

![לשונית m02: תמונה וממצאים שנשלחים לאישור, אישור מנהל ואישור ממונה](docs/gifs/m02.gif)

### m03 דיווח על אירוע
דיווח עובד בעברית, ערבית או רוסית הופך לטופס מובנה בעברית; שדות חסרים מסומנים. המנהל הישיר כותב את הפעולה המתקנת, האחראי ותאריך היעד; ממונה הבטיחות בודק, יכול לתקן, ומאשר או דוחה. עובד בלי מנהל ישיר עובר לממונה בלבד. [README המודול](modules/m03_incident_intake/README.md)

![לשונית m03: דיווח ברוסית שהופך לטופס בעברית, עם מקום ושעה חסרים, ומאושר על ידי המנהל ואחריו הממונה](docs/gifs/m03.gif)

### m04 פעולות מתקנות
מסך אישור אחד לדיווחים ולממצאי תמונה (מנהל, ואחריו ממונה); פעולות באיחור ופריטים שמחכים לאישור יותר מדי זמן מדווחים לדרג גבוה יותר (בפייתון רגיל); וסיווג לפי מדרג הבקרות עם הצעה חזקה יותר. [README המודול](modules/m04_corrective_actions/README.md)

![לשונית m04: טבלת הסלמה ופעולות מתקנות מסווגות](docs/gifs/m04.gif)

### m05 שיחת בטיחות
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
    ok2 -->|"אירועים וממצאים"| m05["m05 שיחת בטיחות<br/>ניקוי בפייתון + מודל"]
    data --> m04
    data --> m05
```

<div dir="rtl">

תור אישורים אחד הופך את זה למערכת אחת: ממצאי תמונה (m02) ודיווחי אירועים (m03) עוברים מנהל ישיר ואחריו ממונה בטיחות. מה שהממונה אישר נכנס לתור הפעולות המתקנות (m04) ומזין את שיחת הבטיחות (m05). התור הוא שני קובצי JSON-lines מקומיים ב-`data/queue/` (לא נשמרים ב-git).

| מודול | מודל שפה? | למה כן / למה לא |
|---|---|---|
| m01 מועדי בדיקות והדרכות | לא | מועד הבא הוא חוק קבוע (ביצוע אחרון + תדירות). הוא חייב להיות זהה בכל הרצה וניתן להסבר מול מפקח. מודל עלול לטעות או להמציא תאריך חסר. |
| m02 זיהוי מפגעים בתמונה | כן (ראייה) | אי אפשר לכתוב חוקים שמזהים מפגע בתמונה. התוצאה היא טיוטה; המנהל ואחריו הממונה מאשרים או דוחים כל ממצא. |
| m03 דיווח על אירוע | כן | טקסט חופשי בשלוש שפות דורש הבנת שפה. פייתון אוכף את סימון השדות החסרים, את כלל תאריך האירוע ואת בדיקת השמות. |
| m04 פעולות מתקנות | חלקית | שיפוט רמת הבקרה של פעולה בטקסט חופשי דורש מודל. הסלמה היא השוואת תאריכים, ולכן פייתון רגיל. |
| m05 שיחת בטיחות | חלקית | הפיכת אירועים לשיחה קריאה היא עבודת כתיבה. סינון החודש, ניקוי השמות והכלל "אין אירוע, אין שיחה" הם פייתון רגיל. |

כל קריאות המודל עוברות בשכבה דקה אחת, [`common/llm.py`](common/llm.py): מצב הדגמה קורא fixture שמור; מצב חי קורא ל-Gemini (ברירת מחדל) או ל-Claude, מאמת את התשובה עם Pydantic, מנסה שוב פעם אחת, ואז נכשל עם שגיאה ברורה.

אוטומציה מסביב לאפליקציה: תזמוני GitHub Actions ל-m01 (שבועי), m04 (שבועי) ו-m05 (חודשי) שמעלים קובצי דוח ולא שולחים דבר, ו-[workflow אחד של n8n](modules/m03_incident_intake/n8n/workflow.json) ל-m03. ייבוא ה-workflow וקריאות ה-webhook נבדקו עם n8n 2.49.9 במצב הדגמה ב-2026-12-08 (ייבוא משורת הפקודה; ייבוא דרך ממשק העורך לא נוסה).

## הערכה

**בוצעה הרצה חיה אחת ב-2026-12-19, עם `gemini-3.5-flash-lite` (מודל Gemini הקטן ביותר הנוכחי, שכבה חינמית, הרצה אחת לכל eval). זו הראיה היחידה כאן לאיכות מודל.** ה-fixtures של ההדגמה נכתבו ביד, ולכן ציוני הדמו בהמשך בודקים את הצינור ואינם דיוק מודל. הפלטים הגולמיים: [`docs/evals/`](docs/evals/).

| מודול | תוצאה חיה (`gemini-3.5-flash-lite`) | מה זה אומר |
|---|---|---|
| m02 זיהוי מפגעים | recall 7/15 = 47% (תמונות אמיתיות 1/3, סינתטיות 6/12) | חלש. מחמיץ שליש מהמפגעים המתויגים בתמונות סינתטיות ושניים משלוש התמונות האמיתיות |
| m03 דיווח על אירוע | תאריך 5/6, שעה מסומנת 5/6, מקום מסומן 4/6, **0 שדות שהומצאו**, דיווח אחד מ-7 בלי תשובה תקינה | כלל "לא מנחשים" החזיק בכל התשובות התקינות. החילוץ עוד לא אמין (דיווח אחד בערבית נכשל בכל שלוש הבדיקות) |
| m04 פעולות מתקנות | 22/22 = 100% | 22 הפעולות נכתבו ביד והן קצרות וברורות, ולכן זה תקרה על סט קל ולא הוכחה לדיוק כללי |
| m05 שיחת בטיחות | 0/12 שיחות תקינות | המודל כתב כ-210 מילים (נמדדו 2 קריאות) והסכמה דורשת 450 עד 800. הבדיקה פועלת כמתוכנן; המודל הזה לא עומד באורך |

מה עוד נמצא בהרצה: הריצה הראשונה של m04 נכשלה על 2 הפעולות "אין מספיק מידע", כי הסכמה שלנו דרשה נימוק שהמודל נכון השאיר ריק (תוקן, עם בדיקה). ספקים עונים 429 ו-5xx בעומס, והשכבה החינמית מאפשרת כ-15 קריאות בדקה, ולכן `common/llm.py` מחכה ומנסה שוב. מודל חזק יותר (`gemini-3.5-flash`) היה איטי מדי כדי להשלים הרצה באותו יום (קריאה פשוטה אחת לקחה 116 שניות), ולכן לא נמדד. התוויות של m03 הן טיוטה שעוד לא נבדקה על ידי ממונה הבטיחות.

| בדיקה | תוצאה (מצב הדגמה) | מה היא מראה |
|---|---|---|
| `pytest` | 392 עברו | חוקים, אימות, תורים, בדיקות פרטיות, ממשק וקובצי workflow |
| recall של m02 על 8 תמונות מתויגות | 13/15 = 87% (תמונות אמיתיות 3/3, סינתטיות 10/12) | הצינור ומתאם מילות המפתח. 2 ההחמצות הושמטו מה-fixtures בכוונה |
| דיוק m04 על 22 פעולות מתויגות | 19/22 = 86% | הצינור והניקוד. 3 ההחמצות נכתבו ל-fixture בכוונה |

m04 לפי קטגוריה: ביטול המפגע 3/4, החלפה 2/4, בקרה הנדסית 4/4, בקרה מנהלית 4/4, ציוד מגן אישי 4/4, "אין מספיק מידע" 2/2.

</div>

```bash
uv run pytest
uv run python -m modules.m02_photo_hazards.eval
uv run python -m modules.m04_corrective_actions.eval
uv run python -m modules.m03_incident_intake.eval
uv run python -m modules.m05_toolbox_talk.eval
```

<div dir="rtl">

- תמונות m02, תיוג המפגעים הצפויים בהן ותוויות m04 אושרו על ידי ממונה בטיחות (2026-12-08).
- m02 מודד recall בלבד; ממצאים עודפים לא נענשים. במצב חי הוא ישתמש בשופט מודל מאותו ספק של המנתח, ויש בכך סיכון להטיית ציון עצמי.
- ל-m03 יש בדיקת חילוץ שדות קטנה על 7 דיווחי הדוגמה (תאריך, שעה ומקום מסומנים חסרים בדיוק כשהטקסט לא מציין אותם, ושום דבר לא הומצא). התוויות הן טיוטה שנקראה מהטקסטים ועוד לא נבדקה על ידי ממונה הבטיחות. ל-m05 יש בדיקת דליפת שמות ומבנה (בפרומפט ובפלט, N הרצות לחודש). שתיהן סקריפטים להרצה חיה; במצב דמו הן מראות רק שהצינור עובד.

## מגבלות

- **איכות המודל נמדדה פעם אחת, על מודל קטן אחד.** הרצה אחת של `gemini-3.5-flash-lite` (ראו הערכה): recall של m02 47%, ו-m05 לא הפיק שיחה תקינה. Claude ומודלי Gemini גדולים יותר לא נמדדו, והרצה אחת לא מראה שונות בין הרצות.
- **המסלול החי נבדק רק עם Gemini.** `.env.example` משאיר את שמות המודלים ריקים בכוונה; שמות משתנים מהר (`gemini-2.5-flash` כבר נסגר למשתמשים חדשים בדצמבר 2026). מסלול Claude האופציונלי ב-`common/llm.py` מגביל פלט ל-`max_tokens=8192` ומעולם לא רץ מול ה-API האמיתי; תשובה שנקטעה, אצל כל אחד מהספקים, מעלה עכשיו שגיאה ברורה.
- **מצב הדגמה עונה רק על הדוגמאות השמורות:** 8 תמונות ההערכה, 7 דיווחים לדוגמה, פעולות הדמו והשיחה של נובמבר 2026. פריטים שאושרו בזמן ההדגמה לא משנים את השיחה: בוחרים את החודש שלהם בלשונית m05 כדי לראות אותם בטבלת האירועים.
- **הודעות קוליות** נתמכות בקוד (faster-whisper) אבל מעולם לא הורצו על אודיו אמיתי.
- **בדיקות הפרטיות הן רשת ביטחון, לא אנונימיזציה.** m03 ו-m05 מחפשים שמות מרשימת העובדים, ו-m05 גם חלק מפורמטי יצירת הקשר. קבלנים, כינויים ושגיאות כתיב עוברים. במצב חי ב-m03 טקסט הדיווח המקורי מגיע לספק, וב-m04 הטקסט של כל פעולה מתקנת נשלח כפי שנכתב, בלי בדיקת שמות.
- **התמונות לא עוברות אנונימיזציה.** במצב חי ב-m02 התמונה, כולל אנשים שמופיעים בה, נשלחת לספק המודל; היא רק מוקטנת. מצלמים מפגעים, לא אנשים.
- **באישורים בהדגמה אין התחברות.** כל אחד יכול לבחור מי מדווח ומי מאשר. הממונה לא יכול להחזיר פריט למנהל, ואין התראות: דחייה היא סופית, והסיבה מוצגת רק כששולחים שוב את אותו דיווח או תמונה.
- **m01 מכסה** רעש, הדרכת בטיחות תקופתית, עבודה בגובה ומלגזה בלבד, לפי הדין בישראל. בלי כימיקלים או אבק: התדירות שלהם תלויה בתוצאות ניטור סביבתי.
- **הערכות קטנות:** 8 תמונות (5 מהן סינתטיות) ו-22 פעולות קצרות בעברית.
- **זה לא מוצר:** אין חשבונות משתמשים או תיעוד פעולות, אין חיבור למערכות אמיתיות, שום דבר לא נשלח, ולנקודת הקצה של n8n אין אימות (localhost בלבד).

כל README של מודול מפרט את המגבלות שלו.

## עלות ל-100 פעולות

**הערכות, לא מדידות.** לא בוצעה אף קריאה בתשלום.

| מודול (פעולה אחת) | טוקנים משוערים קלט / פלט | Gemini free tier, per 100 | Claude Haiku 5.5, per 100 | Claude Sonnet 5.5, per 100 |
|---|---|---|---|---|
| m01 דוח מועדי בדיקות והדרכות | אין מודל שפה | $0 | $0 | $0 |
| m02 תמונה אחת (כולל התמונה) | 1250 / 120 | $0 | $0.019 | $0.37 |
| m03 דיווח אחד | 760 / 230 | $0 | $0.019 | $0.38 |
| m04 בדיקה אחת של 25 פעולות הדמו (13 טקסטים ייחודיים, קריאה אחת) | 890 / 990 | $0 | $0.058 | $1.17 |
| m05 שיחה חודשית אחת (8 אירועים) | 940 / 1620 | $0 | $0.090 | $1.81 |

שיטה והנחות:
- המחירים הם מחירי מחירון למיליון טוקני קלט / פלט מתוך [SPEC.md](SPEC.md) סעיף 3, זהים לאלה שב-[`common/cost_log.py`](common/cost_log.py): Haiku 5.5 $0.10 / $0.50, Sonnet 5.5 $2 / $10. יש לבדוק מחירים עדכניים לפני שמסתמכים עליהם.
- הקלט הוא ה-prompt האמיתי שקוד המודול בונה, בתוספת הוראת המערכת וסכמת ה-JSON ש-`llm.py` מוסיף. הפלט הוא גודל ה-fixture של ההדגמה. ב-m02 וב-m03 זה ממוצע על 8 התמונות ו-7 הדוגמאות.
- טוקני טקסט מוערכים ב-4 תווים לטוקן ב-ASCII ו-2 בכתבים אחרים (עברית, ערבית, קירילית). לא הורץ tokenizer, והמספרים האמיתיים יכולים בקלות להיות שונים פי 2.
- תמונות m02 מוקטנות לצלע ארוכה של 1024 פיקסלים; טוקני התמונה מוערכים כרוחב x גובה / 750 (כ-950 בממוצע).
- לא נכללים: הניסיון החוזר, קריאת השופט בהערכת m02, טוקני חשיבה של המודל, והנחות batch או prompt caching (לא מומשו).
- ל-Gemini free tier יש מגבלות קצב, ו-Google רשאית להשתמש בנתונים לשיפור מוצריה: נתוני דמו בלבד.

## החלטות תכנון מרכזיות

| החלטה | למה | החלופה שלא נבחרה |
|---|---|---|
| מצב הדגמה עם fixtures שמורים כברירת מחדל | כל אחד יכול להריץ בלי מפתח ובלי עלות; הטסטים דטרמיניסטיים | הדגמה חיה בלבד: דורשת מפתח, עולה כסף ומשתנה בין הרצות |
| חוקי פייתון בכל מקום שיש בו חוק (תאריכים, איחורים, סינון חודש) | מדויק, ניתן לבדיקה ולהסבר | לבקש הכול ממודל השפה |
| "חסר, לעולם לא ניחוש" נאכף בקוד | הוראה ב-prompt לבדה אינה ערובה | לסמוך על המודל שיחזיר null |
| שני אנשים מאשרים לפני שמשהו נכנס לתור: המנהל הישיר ואחריו ממונה הבטיחות | השיפוט והאחריות נשארים אצל בני אדם, והכול עובר את אותן שתי תחנות | לכתוב את פלט המודל ישירות לרשימת המשימות; תהליך אישור נפרד לכל מודול |
| רק שורות במטריצת m01 שאומתו על ידי ממונה בטיחות, כל אחת עם מקור רשמי | תדירות רגולטורית שגויה גרועה מתדירות חסרה | תדירויות מזיכרון של מודל או מאתרים משניים |
| Gemini free tier כברירת מחדל, Claude אופציונלי | שימוש חי יכול להתחיל ב-$0 | Claude בלבד |
| שכבת LLM דקה אחת עם אימות Pydantic | מקום אחד לניסיון חוזר, לשגיאות וליומן העלויות | framework, או קריאות SDK בכל מודול |
| כל פעולות m04 בקריאה אחת | פחות קריאות | קריאה לכל פעולה |
| קובצי JSON-lines בין המודולים | מספיק להדגמה, קריא, בלי התקנות | מסד נתונים |
| הדגמת Streamlit לא תלויה ב-n8n | ההדגמה רצה עם פייתון בלבד | להפוך את n8n לחלק מהאפליקציה |
| הדגמת קול בטקסט בלבד | לא ניתן היה להפיק קטעי שמע באופן אמין במחשב הפיתוח | קטעי TTS סינתטיים |

## טכנולוגיות

Python 3.12, pandas, Pydantic, Streamlit, Pillow, ה-SDK של google-genai ושל anthropic, Faker (נתוני דמו), pytest, ruff, GitHub Actions (CI עם gitleaks, ושלושה workflows מתוזמנים), n8n (workflow אחד). תוספות אופציונליות: `audio` (faster-whisper), `gif` (Playwright, להקלטה מחדש של ה-GIF עם Microsoft Edge מותקן). הגרסאות המדויקות נעולות ב-[`pyproject.toml`](pyproject.toml).

## על נתוני הדמו

- מפעל בדוי ב-[`data/`](data/): 40 עובדים, 7 תפקידים, 93 חשיפות, 30 אירועים ו-25 פעולות מתקנות, שנוצרו על ידי [`scripts/generate_data.py`](scripts/generate_data.py) עם Faker `he_IL` ו-seed קבוע, מוקפאים לתאריך 2026-11-30. בלי מעסיק, אדם או אירוע אמיתיים.
- m02: 8 תמונות, 3 צילומים ברישיון חופשי מ-Wikimedia Commons ו-5 תמונות סינתטיות שנוצרו עם Google Gemini. יוצרים ורישיונות: [CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).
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

מצב חי (לא נבדק): מעתיקים את `.env.example` ל-`.env`, מגדירים `EHS_MODE=live`, מפתח ושם מודל. נתוני דמו בלבד. פירוט נוסף: [docs/setup.md](docs/setup.md).

## נבנה עם סוכנים

את הקוד כתבו סוכני Claude Code; ההיקף, אימות התוכן המקצועי ואישור כל גל נעשו על ידי ממונה בטיחות.

- **החלק של האדם:** החלטה על ההיקף, אימות מטריצת הדרישות של m01, אישור התמונות ותיוג המפגעים הצפויים בהן, אימות תוויות m04, ואישור שערי המעבר בין הגלים.
- **החלק של הסוכנים:** סשן מוביל חילק את העבודה לגלים; תת-סוכנים בונים (Sonnet או Haiku) כתבו טסטים וקוד, כל אחד ב-git worktree משלו; סוכן סקירה לקריאה בלבד כתב עמוד סקירה לכל מודול.

התהליך וטבלת המודלים ב-[ORCHESTRATION.md](ORCHESTRATION.md), יומן המשימות ב-[TASKS.md](TASKS.md).

## פרויקטים קשורים

- **SafetyRAG-HE:** פרויקט נפרד ומעמיק יותר (טרם פורסם).
- **SIF:** פרויקט מודל נפרד (טרם פורסם). m03 יכול לייצא אירועים כ-JSON בפורמט v1 של הערכה הזו, שיותאם כאשר SIF יגדיר את הקלט שלו.

## רישיון

הקוד: [MIT](LICENSE). התמונות בתיקייה `modules/m02_photo_hazards/eval_images/` אינן כלולות בו: לכל אחת התנאים המפורטים ב-[CREDITS.md](modules/m02_photo_hazards/eval_images/CREDITS.md).

## הבהרה

כלי עזר לממונה הבטיחות, לא תחליף להחלטה מקצועית, לביקורת רשמית או לתחקיר אירוע. נתוני דמו בלבד. אינו ייעוץ משפטי: יש לבדוק את התקנות העדכניות לפני שמסתמכים על תאריך כלשהו.

</div>
