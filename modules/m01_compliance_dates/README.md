# m01 Checks and training due · מועדי בדיקות והדרכות

## The problem

In a plant, some periodic checks and trainings are required by law for some workers: a hearing test and noise training for workers exposed to harmful noise, safety training for everyone, work-at-height training and its refresher, and forklift operator training. Someone has to know, for each worker, which check or training is due, which is overdue, and which dates are missing. Today this is a spreadsheet that the safety officer updates by hand, and a reminder that someone has to send to each manager.

## What is automated

- **Requirements** come only from the verified matrix (`docs/m01_matrix_draft.md`). `requirements.csv` holds the five rows with an integer frequency. Each row keeps its official source URL.
- **Rules** (`rules.py`, pandas): employee x exposure kind -> requirement -> due date = last done + frequency in calendar months. Status: `overdue`, `due_soon` (within 30 days) or `ok`.
- **Exceptions**: a missing date, an unknown role, an unknown employee, or a date after the report date. A missing date is never guessed; it goes to the exceptions list.
- **Weekly manager e-mail**: one Markdown file per manager (`manager_<id>.md`) with the team's overdue items, items due soon and exceptions. Nothing is sent.
- **Scheduled GitHub Action** (`.github/workflows/m01_weekly.yml`): runs the report every Monday and on demand, and uploads the files as an artifact. No secrets.
- **Streamlit tab** ("Checks and training due · מועדי בדיקות והדרכות", managers page): the due and overdue table, the exceptions, and a preview of one manager's e-mail. No API key.

Rules of the calculation:

- `add_months` keeps the day, clipped to the month end: Jan 31 + 1 month = Feb 28 (Feb 29 in a leap year); Feb 29, 2024 + 12 months = Feb 28, 2025.
- Due within 30 days means the due date is from the report date to 30 days after it. Due today is "due soon", not overdue.
- The report date is a parameter. The rules never read the system clock.

## How to run

Inside the project venv (see [docs/setup.md](../../docs/setup.md)):

```bash
uv sync --extra dev
uv run python -m modules.m01_compliance_dates.report --today 2026-11-30 --out reports/m01
# writes reports/m01/2026-11-30/manager_E001.md and manager_E002.md

uv run python -m streamlit run app/streamlit_app.py        # managers page, tab "Checks and training due"
uv run pytest tests/test_m01_requirements.py tests/test_m01_rules.py tests/test_m01_report.py tests/test_m01_ui.py tests/test_m01_workflow.py
```

Without `--today`, the report uses the real date. The demo data is built for 2026-11-30, so later dates will show more overdue items.

## Forklift rule: diesel vs electric

The forklift rule is about the role's exposure, not about the forklift itself:

- **Diesel Forklift Driver** (R2): exposed to forklift and to harmful noise. Gets the forklift training (FLK-01) and the noise hearing test and noise training (NOI-01, NOI-02), every 12 months.
- **Warehouse Worker (electric forklift)** (R4): exposed to forklift only. An electric forklift is quiet, so no hearing test and no noise training. Gets the forklift training (FLK-01).

The role names in `data/roles.csv` make this split explicit. The exposure rows in `data/exposures.csv` follow the same split. Tests check both.

## No periodic requirement (by design)

Two rows of the matrix say "none", and m01 creates no due date for them:

- **WAH-02, medical fitness for work at height:** the regulations require no periodic medical exam. The employer may not employ a worker in a dangerous physical or mental state, and the worker must report such a state. That is a duty of the moment, not a due date.
- **FLK-02, medical check for a forklift operator:** no forklift-specific periodic exam. A driving licence is a Ministry of Transport matter, outside m01. The hearing test for diesel drivers comes from the noise rule (NOI-01), not from FLK-02.

## Why no AI

The due dates are legal dates. Each one is a fixed rule: a regulation says "at least once a year", so the date is last done + 12 months. A language model could get a date wrong, or invent one when a field is missing. For a safety officer who must show an inspector how a date was reached, a Python rule is the right tool: it is deterministic, it gives the same answer every time, and every line can be read and tested. The only input the rules need is the dates in the data. This module makes no model call, costs nothing to run, and needs no API key.

## Why no chemicals or dust

The matrix does not include chemicals or dust. Those exposures do not have a fixed periodic frequency. The frequency depends on the results of environmental monitoring (measured concentrations against limits) and on further conditions of the process. A fixed "every 12 months" for chemicals would be a wrong professional statement, and a wrong regulatory frequency hurts the plant in an inspection. So the kit leaves these out, and says so, rather than guess. A real plant would add them from its monitoring results.

## Limitations

- Only the five integer rows of the matrix are used. Initial examinations before starting work, training for foreign construction workers, and the forklift driving licence are out of scope.
- A worker counts as exposed by job role (the role's exposure list in the data), not by measurement per worker. This is a design decision taken at gate GP.
- Chemicals and dust are not covered (see above).
- The data is fictional. The report is a file, not an e-mail. Nothing is sent.

## Disclaimer

Support tool for the safety officer, not a substitute for a professional decision. The requirement matrix is a demo. A safety officer verified it for Israel on 2026-11-30 against the official texts (Nevo consolidated regulations). It is not legal advice; check the current regulations before you rely on any date.
