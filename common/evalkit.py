"""Shared bits for the module evals: a header that says what was measured, a mean with its range
over several runs, and a JSON file with everything the model said (so a miss can be audited)."""
import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

from common.config import ROOT, Settings


def _commit() -> str:
    try:
        run = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True,  # noqa: E731
                                        timeout=10).stdout.strip()
        return run("rev-parse", "--short", "HEAD") + ("+uncommitted" if run("status", "--porcelain") else "")
    except Exception:
        return "unknown"


def header(s: Settings, runs: int, today: date | None = None) -> str:
    model = {"gemini": s.gemini_model, "claude": s.claude_model}.get(s.provider, "?")
    return (f"Eval run: mode={s.mode} provider={s.provider} model={model if s.mode == 'live' else 'n/a'} "
            f"runs={runs} date={today or date.today()} commit={_commit()}")


def pct(num: int, den: int) -> str:
    return f"{100 * num / den:.0f}%" if den else "n/a"


def spread(values: list[float], as_pct: bool = True) -> str:
    """'mean 47% (range 40-53%, n=3)'. One run says so: a single run cannot show variation."""
    if not values:
        return "n/a"
    f = (lambda v: f"{100 * v:.0f}%") if as_pct else (lambda v: f"{v:g}")
    mean = sum(values) / len(values)
    if len(values) == 1:
        return f"{f(mean)} (1 run: no variation shown)"
    return f"mean {f(mean)} (range {f(min(values))} to {f(max(values))}, n={len(values)})"


def utf8_stdout() -> None:
    """Write the report as UTF-8: a Windows console with a Hebrew code page (cp1255) would
    otherwise save Hebrew in a file that GitHub and editors show as garbage."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def add_run_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--runs", type=int, default=1, help="repeat the whole eval N times (live mode)")
    ap.add_argument("--out", help="also write everything the model returned to this JSON file")


def effective_runs(s: Settings, runs: int) -> int:
    """Demo answers never change, so repeating them shows nothing."""
    return runs if s.mode == "live" else 1


def save_details(path: str | None, payload: dict) -> None:
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str),
                              encoding="utf-8")
