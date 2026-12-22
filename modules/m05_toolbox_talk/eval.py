"""Leak and shape check on the monthly talk.
Run: python -m modules.m05_toolbox_talk.eval [--calls N] [--runs N] [--out file.json]

For every month with approved events, the talk is generated --calls times (default 2); --runs
repeats the whole eval and shows mean and range. Counted:
  valid      the model returned a talk that passes the schema (3 questions, 150 to 500 words)
  refused    the output check found an employee name or a contact detail (talk discarded)
  invalid    no valid talk after the retry (schema, truncation or provider error)
  prompt_leaks  names or contact details found in the PROMPT itself (must be 0: scrub runs first)
In demo mode only months with a fixture work, and the answer is hand-written: NOT model accuracy.
"""
import argparse
import sys
from dataclasses import asdict, dataclass, field

from common import evalkit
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
    details: list = field(default_factory=list)  # one entry per call: month, outcome, full message, words


def run_eval(runs: int = 3, settings: Settings | None = None) -> Result:
    s = settings or get_settings()
    r = Result()
    months = sorted({e.on.strftime("%Y-%m") for e in source._all_events()})
    for month in months:
        # the prompt check needs no model, so it runs for every month, demo or live
        if has_personal_details(talk.build_prompt(month, source.month_events(month))):
            r.prompt_leaks += 1
        if s.mode == "demo" and not (s.fixtures_dir / talk.MODULE / f"{month}.json").exists():
            r.notes.append(f"{month}: model call skipped (no demo fixture)")
            continue
        for _ in range(1 if s.mode == "demo" else runs):
            r.runs += 1
            try:
                made = talk.make_talk(month, settings=s)
                r.valid += 1
                words = (sum(len(t.split()) for t in made.talk_strings())
                         if hasattr(made, "talk_strings") else None)
                r.details.append({"month": month, "outcome": "valid", "words": words})
            except talk.PersonalDataError as e:
                r.refused += 1
                r.details.append({"month": month, "outcome": "refused", "message": str(e)})
            except (LLMError, ValueError) as e:
                r.invalid += 1
                r.notes.append(f"{month}: {type(e).__name__}: {str(e)[:400]}")
                r.details.append({"month": month, "outcome": "invalid", "message": str(e)})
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


def format_runs(runs: list[Result], mode: str, header: str = "") -> str:
    first = format_report(runs[0], mode)
    if len(runs) == 1:
        return "\n".join(x for x in [header, first] if x)
    lines = [header] if header else []
    ok = [r.valid / r.runs for r in runs if r.runs]
    lines += [f"Eval repeats: {len(runs)}", f"Valid talks: {evalkit.spread(ok)}",
              "Valid per repeat: " + ", ".join(f"{r.valid}/{r.runs}" for r in runs),
              "Refused per repeat: " + ", ".join(str(r.refused) for r in runs),
              "Prompt leaks per repeat (should be 0): " + ", ".join(str(r.prompt_leaks) for r in runs),
              "", "Repeat 1 in full:", first]
    return "\n".join(lines)


def main() -> None:
    evalkit.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--calls", type=int, default=2, help="talks generated per month in one repeat")
    evalkit.add_run_args(ap)
    a = ap.parse_args()
    s = get_settings()
    n = evalkit.effective_runs(s, a.runs)
    runs = [run_eval(a.calls, s) for _ in range(n)]
    sys.stdout.reconfigure(errors="replace")
    print(format_runs(runs, s.mode, evalkit.header(s, n)))
    evalkit.save_details(a.out, {"header": evalkit.header(s, n), "runs": [asdict(r) for r in runs]})


if __name__ == "__main__":
    main()
