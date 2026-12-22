# ORCHESTRATION – how the kit is built with agents

The kit is built by Claude Code agents. A lead session splits the work into waves; builder subagents write tests and code, each in its own git worktree; a read-only review agent reports on every wave; a person approves at three gates. Each task runs on the cheapest model that passes its tests, and escalates after two failures.

## Roles
- **Lead:** the Claude Code session in this repo, on `opusplan` (Opus while planning, Sonnet while executing). It splits work, launches subagents, merges after human approval. It writes no module code itself.
- **Subagents only.** No agent teams (an experimental feature). Agent definitions live in `.claude/agents/`.
- **Human reviewer** enters at 3 gates only: decisions, module approval, commit/push.

## Rules
1. **One git worktree per module**: `Agent` with `isolation: "worktree"`, or `git worktree add .worktrees/<module> -b wave<N>/<module>`. An agent never edits outside its worktree.
2. **At most 3 agents in parallel.** Every extra agent adds questions and reviews that need handling at the same time, and raises token cost.
3. **Contracts first.** `common/schemas.py` is fixed in wave 0. A module that needs a change stops and asks the lead.
4. **Safety:** demo data only, never real data or keys · show the diff before every commit · never push without human approval · never print a secret.
5. **Escalation rule:** an agent on **Haiku that fails the same test twice** stops and reports. The lead reruns the task with the matching Sonnet agent (`module-builder`). An agent on Sonnet stuck on a design decision **stops and asks the human reviewer**, and never moves to Opus on its own.
6. **Python from the repo venv** (`.venv/`, setup in `docs/setup.md`). Agents run python, pytest, ruff and streamlit through `.venv/Scripts/python -m ...` in the main checkout, or the same venv by relative path from a worktree (`../../.venv/...` from `.worktrees/<module>`, `../../../.venv/...` from `.claude/worktrees/<name>`); the worktree's own code is imported. Never the global `python`, never `pip install` outside the venv.

## Wave loop
1. Lead launches the wave's agents (TASKS.md).
2. Each agent: tests first, code, `pytest`, short report (files, tests, open questions).
3. **Review gate** (`review-gate`, sonnet, read-only): writes `docs/process/reviews/wave-<N>/<module>.md`, **one page per module**: what was built, how it is tested, risks/gaps, and **3 key design decisions to verify** (concrete, tied to the code).
4. The human reviewer reads the one-pagers → approves or asks for fixes.
5. Lead shows the diff → approval → merge to `main` → remove the worktree.
6. Model check: the lead reads the session's subagent transcripts and confirms each agent ran on the model in the table below. Note it in TASKS.md.

## Waves
| Wave | Work | Parallel |
|---|---|---|
| 0 | Shared layer: skeleton, `data/`, `common/`, Streamlit shell, CI | one agent |
| Prep | m01 matrix draft + image search → human verification | 2 |
| 1 | m01 compliance dates + m02 photo hazards | 2 |
| 2 | m03 incident intake (incl. the only n8n flow) | 1 |
| 3 | m04 corrective actions (reads m02) + m05 toolbox talk (reads m03) | 2 |
| 4 | Top README | 1 |

## Model table
Policy: the cheapest model that passes the agent's tests. Sonnet is the default; Opus only for planning (the lead's plan mode).

### Build (Claude Code)
| Agent / session | Used for | Model | Effort |
|---|---|---|---|
| Decision session, lead | planning, orchestration | opusplan | medium |
| `shared-builder` | wave 0 | sonnet | medium |
| `module-builder` | m02, m03, m04, README; escalation target | sonnet | medium |
| `module-builder-light` | m01, m05, prep search | haiku | low |
| `review-gate` | gate after each wave | sonnet | medium |
| `test-runner` | pytest, failures only | haiku | low |
| `Explore` (overrides built-in) | code search | haiku | low |
| Any agent without a `model:` field | — | sonnet (`CLAUDE_CODE_SUBAGENT_MODEL`) | — |

m01 and m05 on Haiku are the only gamble in the table. If their tests fail twice, the escalation rule moves them to Sonnet.

### Runtime (the kit's own code)
Decision 3: **Gemini free tier is the default** for live mode. Claude is optional. Demo mode (fixtures) costs nothing and is the public default.
| Module | LLM does | Default (live) | Optional Claude path | Extra saving |
|---|---|---|---|---|
| m01 compliance dates | nothing | no LLM | no LLM | Python only: dates must be exact and repeatable |
| m02 photo hazards | find hazards in an image | Gemini free (image-capable model) | Haiku 5.5, Sonnet 5.5 only if Haiku misses clear hazards in the 10 test images | downscale images before sending |
| m03 incident intake | free text → form, severity, 5 Why | Gemini free | Haiku 5.5 | local faster-whisper (no API); schema-validated JSON |
| m04 corrective actions | hierarchy-of-controls class + stronger action | Gemini free | Haiku 5.5, compared with Sonnet 5.5 on the eval set | all actions in one call; prompt caching on the Claude path |
| m05 toolbox talk | write a short talk (about 2 minutes) + 3 questions | Gemini free | Haiku 5.5 via Batch API (50% off) | monthly, not urgent |

Runtime rules: demo mode with no API · a cost log per call and a "cost per 100 operations" table in the README · a monthly spend cap in the Claude Console before the first paid call · free-tier Gemini only with demo data.

## Checking it holds
- `.claude/settings.json` sets `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`, so no agent silently inherits Opus.
- The SessionStart hook prints `.claude/model-table.txt` at every session start.
- After each wave, the lead checks the model in the subagent transcripts (`~/.claude/projects/<project>/<session>/subagents/*.jsonl`, field `model`). `/usage` shows how much each agent used, not which model it ran on. There are user reports of subagents running on the session model when settings combine, so this check is not optional.

## n8n-mcp (wave 2 only; install needs approval)
- What: `czlonkowski/n8n-mcp`, MIT licence, lets the agent build and validate the n8n workflow itself.
- Stage 1, docs and validation only, no n8n API key:
  `claude mcp add n8n-mcp --scope local -e MCP_MODE=stdio -e LOG_LEVEL=error -e DISABLE_CONSOLE_OUTPUT=true -- npx n8n-mcp@<pinned version>`
  (`--scope local` keeps it out of the repo.)
- Turn off telemetry first: `npx n8n-mcp telemetry disable` (it collects tool usage and sanitized workflow structures by default).
- Stage 2, when local n8n runs (`npx n8n@<pinned 2.x>` on `http://localhost:5678`): add `N8N_API_URL` and `N8N_API_KEY`. The key goes in the environment only, never in the repo.
- Pin both versions; read the repo before installing.
