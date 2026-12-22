"""SessionStart hook: show the model table at the start of every Claude Code session.

Standard library only, so it runs on Windows, Linux and macOS through `uv run --no-project`.
"""
import json
import os
from pathlib import Path

root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
table = (root / ".claude" / "model-table.txt").read_text(encoding="utf-8")
print(json.dumps({"systemMessage": table,
                  "hookSpecificOutput": {"hookEventName": "SessionStart",
                                         "additionalContext": table}}))
