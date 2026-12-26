# m04 Corrective-action quality checker

## The problem
Corrective actions are often the weakest kind ("talk to the worker", "send a message"), and the ones that matter go overdue unnoticed in a spreadsheet.

## What is automated
- **Hierarchy-of-controls check (LLM):** every action is classified as elimination, substitution, engineering, administrative or PPE, with a one-line reason and, where realistic, a stronger action from a higher level. This needs judgement on free text, so it uses an LLM. All actions go in one call (identical texts once). Only the action id and text are sent, not the owner field; employee names and contact details are removed from the text first (`common/privacy.py`). If the text is too vague, the model is told to say what is missing instead of guessing. Code rejects a "stronger" suggestion that is not on a higher level.
- **Overdue escalation (plain Python, no AI):** a date comparison needs no model. Open actions past their due date: 1-7 days to the action owner, 8-30 to the safety officer, 31 or more to plant management. These thresholds are an example policy, not a legal requirement; in a real plant they are agreed with management. They depend only on days overdue, not on hazard severity, so an overdue action on a life-threatening hazard climbs no faster. The report is a file; nothing is sent.
- **Waiting items (plain Python):** a report or finding still waiting for approval is escalated after 1 day if critical, 3 days if high or serious, 7 days otherwise, counted from submission to the report date. Waiting at the manager goes to the safety officer; waiting at the officer goes to plant management. Also an example policy.
- **Closing an action (plain Python):** the action's owner or the safety officer reports it done; only the officer closes it, after writing how it was verified, or sends it back with a reason. Until then it stays open. An overdue action that was reported done goes to the officer instead of its owner. Events are appended to `data/queue/action_events.jsonl` (who, when, note); nothing is rewritten.
- **Message to the person assigned (plain Python):** once the officer approves an action, the tab shows a draft message to the person assigned to do it, the action's owner (what to do, the due date, how to report it done) with a download button. It is built from the saved decision and leaves out the reporter's name and the incident description. **Nothing is sent**: a person sends it.
- **Approval screen:** the two-step approval of m02 and m03 items is drawn at the top of this tab (`app/approval_ui.py`). The owner field starts empty: the approver chooses who does the action, and the officer sees the manager's choice.

Inputs: `data/corrective_actions.csv` plus the corrective actions of officer-approved photo findings (m02) and incidents (m03), read from the officer's decisions in `data/queue/approval_decisions.jsonl` (missing file = none).

## How to run
- App (no API key): `uv run python -m streamlit run app/streamlit_app.py`, tab "Corrective actions".
- Escalation: `uv run python -m modules.m04_corrective_actions.escalation --today 2026-11-30` writes `reports/m04/<date>/escalation.md`. The GitHub Action `m04_escalation.yml` runs it weekly and uploads the file.
- Messages to the people assigned: `uv run python -m modules.m04_corrective_actions.owner_message` writes one file per approved action still to be done to `reports/m04/<date>/owner_messages/`.
- Eval: `uv run python -m modules.m04_corrective_actions.eval` prints accuracy per class, the misses and the total.
- Live: set `EHS_MODE=live`, a key and a model name in `.env`.
- Tests: `uv run pytest`

### Eval
`eval_set.json` has 22 hand-written actions: 20 labelled with a class (4 per class) and 2 too vague to classify. **The labels were verified by a safety officer on 2026-12-08.** The demo fixtures (`fixtures/m04_corrective_actions/`) are also hand-written, with 3 deliberate misses, so the demo figure (19/22) is a check of the pipeline and **not model accuracy**. Live results: main README, "Evaluation". The name removal changes none of the eval or demo texts (tested), so those scores still describe the prompt that is sent.

## Limitations
- Some actions sit between two levels (a ladder replaced by a scaffold, a convex mirror, a damaged cable replaced); another safety officer could label them differently.
- 22 short Hebrew sentences are a small eval. The quality of the stronger suggestions is not measured.
- The model sees only the action text, not the hazard or the site, so a suggestion may be impractical.
- Name removal is a safety net: contractors, nicknames and misspellings get through, and an everyday word that is also a name (מרום, שמש) is removed too, which can blur an action.
- Closing has no login: in the demo anyone can pick who is acting. An action the officer owns is reported, verified and closed by the same person.
- The app notifies nobody. The person assigned to a new action learns about it only when a person sends the draft, or in the tab. An action the officer sends back gets the same message, without the officer's reason.
- A closed action cannot be reopened in the app. An action reported done and waiting to be verified is escalated only once its due date has passed. No photo or document can be attached as evidence.
- Demo mode cannot classify actions that are not in the fixture (for example new m02 findings).
- The shared Claude adapter caps output at 2048 tokens, which may be too small for one call on this list; the call would then fail with an error. Not tested live.
- The scheduled Action sees only the committed demo data (the queue is not committed) and a frozen date.
- In demo mode the tab's report date is the frozen data date, so items submitted now show as waiting only after moving the report date forward.

## Disclaimer
Demo data only. This is a support tool for the safety officer, not a substitute for a professional safety decision.
