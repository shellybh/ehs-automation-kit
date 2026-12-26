# m02 Photo hazards

## The problem
On a safety walk the officer takes photos, then has to write each hazard and a corrective action by hand. It is slow and easy to forget.

## What is automated
Photo to a draft list of findings (hazard, risk level, suggested action) using a vision LLM. The person who took the photo picks their name and sends the findings for approval. Each finding is its own item: the direct manager approves it or recommends rejecting it, then the safety officer decides and may correct the risk level; a critical finding is in front of the officer from the start (tab "Corrective actions"; `common/approvals.py`). Only officer-approved findings become m04 corrective actions (`approvals.approved_actions()`, `source="finding"`, `source_ref` = finding id). The model is told to put anything it cannot judge in an `unclear` list instead of guessing.

Pipeline: downscale (Pillow, longest side 1024 px by default, JPEG) -> `common/llm.py` (Gemini default, Claude optional) -> validated `Finding` objects -> manager approval -> officer approval -> queue. Bad JSON gets one retry (in `llm.py`), then a clear error.

## How to run
- Demo (no API key): `uv run python -m modules.m02_photo_hazards.eval` and `uv run python -m streamlit run app/streamlit_app.py` (tab "Photo hazards"). Demo reads `fixtures/m02_photo_hazards/*.json`: hand-written example responses, labelled as such, available only for the 8 eval images.
- Live: set `EHS_MODE=live`, a key and an image-capable model name in `.env`, then the same commands. Uploaded photos work only in live mode. Cost is logged by `common/cost_log.py` (`logs/llm_calls.jsonl`).
- Tests: `uv run pytest`

### Eval
`uv run python -m modules.m02_photo_hazards.eval` prints recall per image and overall, split real vs synthetic. Images whose labels are not approved yet (`approved: false`) are skipped; `--include-drafts` scores them too and marks them DRAFT. Recall = share of the expected hazards approved by a safety officer (`eval_images/labels.json`) covered by at least one finding. Matching:
- live mode: an LLM judge compares expected and found hazards (one extra text call per image);
- demo mode: a deterministic keyword matcher (synonym normalisation, then overlap of keywords on the finding's hazard text). It is crude and can over- or under-match; one finding may cover two labels.

Precision is not measured (extra findings are not penalised).

## Limitations
- In live mode the photo is sent to the model provider as it is, only downscaled. People in it are not blurred: photograph hazards, not people.
- Submitted findings and their downscaled photos are saved under `data/queue/` (not committed). Findings not yet sent for approval live in the browser session only.
- Only 8 images (2 real photos: one from Wikimedia Commons, one taken by the project owner; 6 synthetic Gemini images): a small eval, not a reliable accuracy estimate.
- Synthetic images are weaker evidence than field photos.
- Demo scores come from hand-written fixtures, not a model: they test the pipeline only.
- The demo recall (100%, 11/11) is a pipeline check, not model accuracy: the fixtures were written to match the labels.
- Live mode was measured once, on 2026-12-22 with `gemini-3.5-flash-lite`, 3 repeats ([`docs/evals/`](../../docs/evals/)). The LLM judge is the same model as the analyzer (self-grading bias); a judge from another model is not built yet.
- Risk levels are the model's draft judgement; the approvers decide, and only the safety officer can correct the level, which also sets the waiting limit before escalation.
- A new analysis of the same photo often words a hazard differently, and that makes a new item (in the saved live run of 2026-12-22, 19 of 24 findings in repeats 2 and 3; some of them were other hazards). The approval card then warns "This may be a duplicate" and lists the earlier findings. The photo is recognised by its exact content: the same picture saved again is not.
- A photo shows a moment, not the whole workplace; the model can miss hazards or see ones that are not there.
- The keyword matcher is approximate; the LLM judge is itself a model.

## Disclaimer
Demo data only. This is a support tool for the safety officer, not a substitute for a professional safety decision or an official inspection.
