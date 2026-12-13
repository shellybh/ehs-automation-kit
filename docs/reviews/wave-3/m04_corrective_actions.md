# G3 review: m04 corrective actions (W3-A) – READY (owner checks below)

**What it does.** Reads the 25 seeded actions plus the m02 queue. One LLM call classifies each unique text by hierarchy of controls and may suggest a stronger level. Overdue escalation is plain Python (1-7 days owner, 8-30 safety officer, 31+ plant management) and writes a file. Weekly Action, Streamlit tab, README.

**Tests.** 207 passed (whole suite), `ruff check` clean. Covers level boundaries (1/7/8/30/31), due today, future, closed, one call, owner field not sent, wrong or duplicate ids rejected, "stronger" must be a higher level, broken queue line. Eval: 22 actions, demo prints 19/22 = 86%. **This is not model accuracy:** fixture and labels are hand-written, the 3 misses are deliberate. No live run.

**Done when** ("eval prints accuracy; escalation tests green"): met. SPEC §7 "accuracy score" of a model is still open until a live run with owner-verified labels.

**Escalation date logic.** Correct: `days = today - due_date`, only `open` and `days >= 1`. The Action and the demo tab are pinned to 2026-11-30, so the weekly run produces the same report every week. The CLI default uses the machine date (UTC on GitHub).

**Owner checks before this goes public (professional content)**
- `plant.json` A010 (convex mirror) is labelled engineering, but its own rationale says it does not separate, and the prompt defines engineering as isolating people. Administrative, or reword the definition.
- A010 suggests separate walkways as *elimination*; A002 labels physical separation *engineering*. Separation is engineering.
- Debatable: A009 (mobile scaffold with guardrails: substitution or engineering), E06 (outsourcing cutting moves the hazard to the supplier), E20 (already noted).
- Verify all 22 labels, then set `verified_by_owner`.

**Risks / gaps (non-blockers)**
- The last eval line reads `Accuracy: 19/22 = 86%`. A screenshot or `tail` loses the warning. Suggest the demo line say "pipeline check, not model accuracy".
- `common/llm.py` `max_tokens=2048` (Claude path only): 13 unique seeded actions are probably near 1,500 tokens and 22 Hebrew eval items may exceed 2048 (estimate, not measured). `stop_reason` is not checked, so truncation retries identically and then fails. Raise the cap (shared file, lead's call) before a Claude run.
- One inconsistent item fails the whole batch after one retry.
- Action text is sent unscrubbed. A name typed into an action would reach the provider. Fine for demo data only; say so in the README.
- Demo answers are matched by action id, not text.
- No secrets, no real data, no guessed schema fields found. LLM is used only for free-text judgement.
