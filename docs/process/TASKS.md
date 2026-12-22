# TASKS – EHS Automation Kit

Rules for every task: demo data only, never real data or keys · show the diff before every commit · never push without human approval · stay in your own worktree. Orchestration rules: [ORCHESTRATION.md](ORCHESTRATION.md). Module specs: [SPEC.md](../../SPEC.md).

Status values: `todo` · `in progress` · `review` · `done`. Gate rows need human approval.

## Wave 0 – shared layer (one agent, sequential)
| ID | Task | Agent | Model | Parallel | Worktree | Done when | Status |
|---|---|---|---|---|---|---|---|
| W0-1 | Repo skeleton per SPEC §5, `pyproject.toml` with pinned deps (Python 3.12), `.env.example` (names only) | shared-builder | sonnet | no | main | `pip install -e .[dev]` works in a fresh venv | done |
| W0-2 | `data/`: fictional plant (≈40 employees, 7 roles (R7 added 2026-12-07), exposures, 30 incidents, 25 corrective actions) generated with Faker `he_IL`, seeded | shared-builder | sonnet | no | main | data files committed; generator script reproducible; no real names | done |
| W0-3 | `common/`: config, data loaders, `schemas.py` (SPEC §6), `llm.py` (gemini + claude adapters, demo/live modes, one retry), `cost_log.py` | shared-builder | sonnet | no | main | pytest green; demo mode runs with no key; schemas match SPEC §6 | done |
| W0-4 | `app/streamlit_app.py` shell with a tab registry and a placeholder tab | shared-builder | sonnet | no | main | `streamlit run app/streamlit_app.py` opens with no key | done |
| W0-5 | `.github/workflows/ci.yml`: gitleaks, pytest, README sections check | shared-builder | sonnet | no | main | CI config valid (`act` not required; lint YAML) | done |
| G0 | **Gate:** review-gate summary of the shared layer → approval | review-gate | sonnet | — | — | approved | done |

## Prep – before wave 1 (approval gate)
| ID | Task | Agent | Model | Parallel | Worktree | Done when | Status |
|---|---|---|---|---|---|---|---|
| P-1 | Draft `docs/m01_matrix_draft.md`: noise, periodic safety training, work at height, forklift; frequency + link to an official source per row; `verified` column empty | module-builder-light | haiku | yes (with P-2) | prep/m01-matrix | every row has a source link | done |
| P-2 | Find ~10 free-licence workplace-hazard images (no identifiable people or company names), `CREDITS.md` with licence + URL each | module-builder-light | haiku | yes (with P-1) | prep/m02-images | 10 candidates with licence documented | done |
| GP | **Gate:** a safety officer verifies each matrix row, approves each image and labels expected hazards | human | — | — | — | `verified` filled; `labels.json` filled | done |

## Wave 1 – m01 + m02 (parallel)
| ID | Task | Agent | Model | Parallel | Worktree | Done when | Status |
|---|---|---|---|---|---|---|---|
| W1-A | m01 compliance dates: Pandas rules on verified rows only, exceptions list, weekly manager email as a file, scheduled GitHub Action, Streamlit tab, README (incl. "why no AI" and "why no chemicals/dust") | module-builder-light | haiku | yes | wave1/m01 | tests cover due / overdue / leap-year / missing-date; Action writes the report | done |
| W1-B | m02 photo hazards: downscale, vision call via `common/llm.py`, findings → m04 queue after officer approval, fixtures, eval on the labelled images, Streamlit tab, README | module-builder | sonnet | yes | wave1/m02 | eval script prints recall per image; demo works with no key | done |
| G1 | **Gate:** review-gate one-pager per module → approval → merge → model check | review-gate | sonnet | — | — | approved | done |

## Wave 2 – m03 (alone)
| ID | Task | Agent | Model | Parallel | Worktree | Done when | Status |
|---|---|---|---|---|---|---|---|
| W2-0 | Approve installing n8n-mcp (see ORCHESTRATION.md) | human | — | — | — | yes / no recorded | done (yes, 2026-12-07; stage 1 installed, n8n-mcp@2.106.0, telemetry off, local scope) |
| W2 | m03 incident intake: faster-whisper transcription, structured JSON form, missing fields flagged (never guessed), 5 Why draft, routing, SIF export, no audio clips (text-only demo, SPEC decision 5), n8n workflow JSON, Streamlit tab, README | module-builder | sonnet | no | wave2/m03 | tests on text fixtures in 3 languages; missing-field test; workflow JSON imports into n8n | done (n8n 2.49.9 CLI import + webhook run checked 2026-12-08, demo mode) |
| G2 | **Gate:** review-gate one-pager + approval → merge → model check | review-gate | sonnet | — | — | approved | done (approved 2026-12-07; model check done: builders and review on Sonnet, tests on Haiku) |

## Wave 3 – m04 + m05 (parallel)
| ID | Task | Agent | Model | Parallel | Worktree | Done when | Status |
|---|---|---|---|---|---|---|---|
| W3-A | m04 corrective actions: hierarchy-of-controls classification (all actions in one call), stronger suggestion, overdue escalation in plain Python + scheduled Action, eval set ~20 labelled actions, Streamlit tab, README | module-builder | sonnet | yes | wave3/m04 | eval prints accuracy; escalation tests green | done (labels verified by a safety officer 2026-12-08; no live model run) |
| W3-B | m05 toolbox talk: reads m03 incidents of the month, removes personal details before the prompt, short talk + 3 questions (5 minutes at build; 150-500 words since 2026-12-20), monthly Action, Streamlit tab, README | module-builder-light | haiku | yes | wave3/m05 | test proves no employee name in prompt or output | done (output check limits in README) |
| G3 | **Gate:** review-gate one-pager per module → approval → merge → model check | review-gate | sonnet | — | — | approved | done (approved 2026-12-08; model check done: m04 builder, m03 fix and review on Sonnet 5.5, m05 builder on Haiku 5.5) |

## Wave 4 – README (alone)
| ID | Task | Agent | Model | Parallel | Worktree | Done when | Status |
|---|---|---|---|---|---|---|---|
| W4 | Top README: diagram, GIF per tab, sections Demo / How it works / Evaluation / Limitations, "Built with agents", cost-per-100-operations table, disclaimer, links to SafetyRAG-HE and SIF | module-builder | sonnet | no | wave4/readme | CI README check green; GIFs render | done |
| G4 | **Gate:** approval → merge → push (with approval) | review-gate | sonnet | — | — | approved | done (approved 2026-12-13; merged and pushed; model check done: builders and review on Sonnet 5.5) |

## Any time
| Task | Agent | Model |
|---|---|---|
| Run tests, return failures only | test-runner | haiku |
| Code search | Explore | haiku |
| Haiku task failed the same test twice | rerun with module-builder | sonnet |
