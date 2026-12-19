"""Leak and shape check on the monthly talk. Run: python -m modules.m05_toolbox_talk.eval [--runs N]

For every month with approved incidents, the talk is generated N times (default 3). Counted:
  valid      the model returned a talk that passes the schema (3 questions, about 5 minutes)
  refused    the output check found an employee name or a contact detail (talk discarded)
  invalid    no valid talk after the retry (schema, truncation or provider error)
  prompt_leaks  names or contact details found in the PROMPT itself (must be 0: scrub runs first)
In demo mode only months with a fixture work, and the answer is hand-written: NOT model accuracy.
"""
import argparse
import sys
from dataclasses import dataclass, field

from common.config import Settings, get_settings
from common.llm import LLMError
from modules.m05_toolbox_talk import source, talk
from modules.m05_toolbox_talk.privacy import has_personal_details


@dataclass
class Result:
    runs: int = 0
    valid: int = 0
    refused: int = 0
    invalid: int = 0
    prompt_leaks: int = 0
    notes: list = field(default_factory=list)


def run_eval(runs: int = 3, settings: Settings | None = None) -> Result:
    s = settings or get_settings()
    r = Result()
    months = sorted({i.occurred_on.strftime("%Y-%m") for i in source._all_approved().values()})
    for month in months:
        # the prompt check needs no model, so it runs for every month, demo or live
        if has_personal_details(talk.build_prompt(month, source.month_incidents(month))):
            r.prompt_leaks += 1
        if s.mode == "demo" and not (s.fixtures_dir / talk.MODULE / f"{month}.json").exists():
            r.notes.append(f"{month}: model call skipped (no demo fixture)")
            continue
        for _ in range(1 if s.mode == "demo" else runs):
            r.runs += 1
            try:
                talk.make_talk(month, settings=s)
                r.valid += 1
            except talk.PersonalDataError:
                r.refused += 1
            except (LLMError, ValueError) as e:
                r.invalid += 1
                r.notes.append(f"{month}: {type(e).__name__}: {str(e)[:120]}")
    return r


def format_report(r: Result, mode: str) -> str:
    lines = []
    if mode == "demo":
        lines.append("DEMO MODE: answers come from hand-written FIXTURES, not from a model. "
                     "These numbers are NOT model accuracy; they only show the pipeline works.")
    lines += [f"Runs: {r.runs}", f"Valid talks: {r.valid}/{r.runs}",
              f"Refused (name or contact detail in output): {r.refused}/{r.runs}",
              f"No valid answer: {r.invalid}/{r.runs}",
              f"Months whose PROMPT held a name or contact detail: {r.prompt_leaks} (should be 0)"]
    return "\n".join(lines + r.notes)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=3)
    s = get_settings()
    report = format_report(run_eval(p.parse_args().runs, s), s.mode)
    sys.stdout.reconfigure(errors="replace")
    print(report)


if __name__ == "__main__":
    main()
