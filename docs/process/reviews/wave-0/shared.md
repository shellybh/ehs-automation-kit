# Wave 0 review: shared layer (G0)

Verdict: READY (minor notes below). pytest: 33 passed, 0 failed (6s). ruff clean. Changes are uncommitted on branch wave0/shared.

## What was built
- W0-1: skeleton per SPEC §5, `pyproject.toml` with exact pins (Python 3.12), `.env.example` (names only, empty values). `.gitignore` ignores `.env*`.
- W0-2: `scripts/generate_data.py` (Faker he_IL, fixed SEED) -> `data/`: 40 employees, 6 roles, 93 exposures, 30 incidents, 25 corrective actions. Counts match the task.
- W0-3: `common/` config, data loaders, `schemas.py`, `llm.py`, `cost_log.py`.
- W0-4: `app/streamlit_app.py` + `app/registry.py` (tab registry; a module adds `modules/<id>/ui.py` with TITLE and render()).
- W0-5: `.github/workflows/ci.yml` (gitleaks, ruff, README check, pytest) and `scripts/check_readme_sections.py`.

## Testing
8 test files: skeleton, config, data, schemas, llm, cost_log, app, ci (YAML lint). No eval score (none required in wave 0). LLM paths are tested without network.

## "Done when"
- W0-1 met (editable install works in the existing venv; fresh-venv install not re-run by me).
- W0-2 met: generator seeded, no real names (Faker only; grep found no company suffixes). Reproducibility of byte-identical output is covered by tests/test_data.py.
- W0-3 met: pytest green, demo mode needs no key, schemas match SPEC §6 (see choices below).
- W0-4 partly verified: tests/test_app.py passes; I did not launch `streamlit run`. Owner should open it once.
- W0-5 met: YAML linted by test; `act` not required.

## Risks / gaps
- Secrets: none found in tree; keys are `repr=False` in Settings; SDK exceptions are re-raised as `LLMError(type name)` so request details are not echoed. Good.
- LLM defaults: default mode is `demo`. Live mode fails loudly if the key is missing, the model name is still `PLACEHOLDER-...`, or mode/provider is unknown. No silent fallback to demo in live mode. Good.
- Fixtures: `fixtures/` is empty, so demo mode for any LLM module raises "fixture not found" until wave 1 adds them. Expected, but "demo runs with no key" holds only once fixtures exist.
- Pinned versions are very new (e.g. pandas 3.1.1, google-genai 3.6.1); a fresh CI install is the real test and has not run yet.
- README check passes trivially (no module READMEs yet). Gemini adapter hardcodes image/png mime type; m02 must pass PNG after downscaling.
- Faker names are fictional but may coincide with real people by chance; acceptable.
- Schema drift from SPEC §6: `Requirement`, `ComplianceItem`, `Finding`, `Incident` match. See additions below.

## Four schema choices
1. Exposure.last_done on the exposure: KEEP. Simplest for m01; a completions file would be the upgrade if history is needed.
2. Exposure.kind = noise / work_at_height / forklift / general: KEEP. It matches the four P-1 matrix topics; widening later needs lead approval.
3. Extra fields (manager_id, Incident.language/location/occurred_on, CorrectiveAction.source_ref/status): KEEP, and record them in SPEC §6. All are needed (weekly mail per manager, 3-language m03, monthly m05 filter, overdue escalation).
4. Incidents carry no employee name: CHANGE (small). Keep the shared data name-free, but m05's test must inject names itself, and add an optional field only if m03 truly needs one. Otherwise KEEP.
