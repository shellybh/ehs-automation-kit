"""Field extraction and "never guess" check on 7 reports (he/ar/ru).
Run: python -m modules.m03_incident_intake.eval

Per report, against labels in eval_set.json (what the text states):
  date      the event date read must equal the label (None when the text has no date)
  time      flagged missing exactly when the text states no time
  location  flagged missing exactly when the text states no place
  values    the time equals the label, and the place holds a word from every group in place_words
            and no word of a known misreading (place_not),
            all in Hebrew letters; not stated = left empty
  type      accident, near miss or hazard, as labelled
  language  words left in letters of another alphabet (the form goes on with a warning)
  invented  a field the text does not state was filled in anyway (the failure that matters most)
  names     an employee name reached the output (the draft is discarded)
In demo mode the answers come from hand-written fixtures: the numbers are NOT model accuracy.
"""
import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from common import evalkit, hebrew
from common.config import Settings, get_settings
from modules.m03_incident_intake import extract
from modules.m03_incident_intake.extract import IncompleteReport, NameInOutputError

EVAL_SET = Path(__file__).parent / "eval_set.json"
INPUTS = "inputs"


@dataclass
class Result:
    total: int = 0
    date_ok: int = 0
    time_ok: int = 0
    location_ok: int = 0
    time_value_ok: int = 0
    location_value_ok: int = 0
    type_ok: int = 0
    invented: int = 0  # fields filled although the text does not state them
    untranslated: int = 0  # forms with words left in letters of another alphabet
    name_blocked: int = 0
    errors: list = field(default_factory=list)  # (id, message)
    misses: list = field(default_factory=list)  # (id, what)
    details: list = field(default_factory=list)  # what came back per report, for auditing a miss


def load_eval_set() -> dict:
    return json.loads(EVAL_SET.read_text(encoding="utf-8"))


def score_one(row: dict, out, result: Result) -> None:
    """out: Incident or IncompleteReport from extract_incident."""
    result.total += 1
    flags = set(out.missing_fields)
    got_date = None if isinstance(out, IncompleteReport) else out.occurred_on
    want_date = date.fromisoformat(row["occurred_on"]) if row["occurred_on"] else None
    got_loc = out.fields["location"] if isinstance(out, IncompleteReport) else out.location
    got_type = out.fields["report_type"] if isinstance(out, IncompleteReport) else out.report_type
    checks = (("date", got_date == want_date, "date_ok"),
              ("time", ("occurred_time" not in flags) == row["time_stated"], "time_ok"),
              ("location", ("location" not in flags and bool(got_loc)) == row["location_stated"],
               "location_ok"),
              ("type", got_type == row["report_type"], "type_ok"))
    for name, ok, attr in checks:
        if ok:
            setattr(result, attr, getattr(result, attr) + 1)
        else:
            result.misses.append((row["id"], name))
    invented = (want_date is None and got_date is not None) \
        or (not row["time_stated"] and "occurred_time" not in flags) \
        or (not row["location_stated"] and bool(got_loc))
    result.invented += invented


def score_values(row: dict, out, time_read: str | None, result: Result) -> str | None:
    """The values themselves, not only the flags. Returns the time that counts (None if flagged)."""
    time = None if "occurred_time" in out.missing_fields else (time_read or "").strip() or None
    if time and re.fullmatch(r"\d:\d\d", time):
        time = f"0{time}"
    place = out.fields["location"] if isinstance(out, IncompleteReport) else out.location
    if row["place_words"]:
        place_ok = bool(place) and all(any(w in place for w in g) for g in row["place_words"]) \
            and not any(w in place for w in row["place_not"]) and not hebrew.foreign_words([place])
    else:
        place_ok = not place
    for name, ok, attr in (("time value", time == row["time"], "time_value_ok"),
                           ("location value", place_ok, "location_value_ok")):
        if ok:
            setattr(result, attr, getattr(result, attr) + 1)
        else:
            result.misses.append((row["id"], name))
    return time


def run_eval(settings: Settings | None = None) -> Result:
    s = settings or get_settings()
    result = Result()
    folder = s.fixtures_dir / extract.MODULE / INPUTS
    for row in load_eval_set()["reports"]:
        text = (folder / f"{row['id']}.txt").read_text(encoding="utf-8")
        drafts = []
        try:
            out = extract.extract_incident(text, name=row["id"], settings=s, on_draft=drafts.append)
        except NameInOutputError:
            result.total += 1
            result.name_blocked += 1
            continue
        except Exception as e:  # one broken answer must not hide the other six
            result.total += 1
            result.errors.append((row["id"], f"{type(e).__name__}: {e}"))
            continue
        score_one(row, out, result)
        time = score_values(row, out, drafts[0].occurred_time, result)
        foreign = hebrew.untranslated(drafts[0])
        result.untranslated += bool(foreign)
        done = isinstance(out, IncompleteReport)
        result.details.append({
            "id": row["id"], "event_date": None if done else str(out.occurred_on),
            "time": time, "untranslated": foreign,
            "location": out.fields["location"] if done else out.location,
            "report_type": out.fields["report_type"] if done else out.report_type,
            "missing_fields": list(out.missing_fields),
            "description_he": out.fields["description_he"] if done else out.description_he})
    return result


def format_report(r: Result, mode: str, verified: bool) -> str:
    lines = []
    if mode == "demo":
        lines.append("DEMO MODE: answers come from hand-written FIXTURES, not from a model. "
                     "These numbers are NOT model accuracy; they only show the pipeline works.")
    if not verified:
        lines.append("Labels are drafts read from the report texts, not yet checked by the safety officer.")
    if not load_eval_set()["report_type_verified"]:
        lines.append("The report type labels are drafts, not yet checked by the safety officer.")
    if not load_eval_set()["values_verified"]:
        lines.append("The time and place value labels are drafts, not yet checked by the human reviewer.")
    scored = r.total - r.name_blocked - len(r.errors)
    lines += [f"Event date: {r.date_ok}/{scored}", f"Time flagged correctly: {r.time_ok}/{scored}",
              f"Location flagged correctly: {r.location_ok}/{scored}",
              f"Time value correct: {r.time_value_ok}/{scored}",
              f"Location value correct: {r.location_value_ok}/{scored}",
              f"Report type correct: {r.type_ok}/{scored}",
              f"Invented a field the report does not state: {r.invented}/{scored} (should be 0)",
              f"Forms with text left in another alphabet: {r.untranslated}/{scored} (should be 0)",
              f"Blocked for an employee name: {r.name_blocked}/{r.total}",
              f"No valid answer: {len(r.errors)}/{r.total}"]
    lines += [f"MISS {i}: {what}" for i, what in r.misses]
    lines += [f"ERROR {i}: {msg}" for i, msg in r.errors]
    return "\n".join(lines)


def format_runs(runs: list[Result], mode: str, verified: bool, header: str = "") -> str:
    """One run: the usual report. Several: each check as mean and range, then run 1 in full."""
    first = format_report(runs[0], mode, verified)
    if len(runs) == 1:
        return "\n".join(x for x in [header, first] if x)

    def per_run(attr):
        return [getattr(r, attr) / (r.total - r.name_blocked - len(r.errors))
                for r in runs if r.total - r.name_blocked - len(r.errors)]
    lines = [header] if header else []
    lines += [f"Runs: {len(runs)}",
              f"Event date correct: {evalkit.spread(per_run('date_ok'))}",
              f"Time flagged correctly: {evalkit.spread(per_run('time_ok'))}",
              f"Location flagged correctly: {evalkit.spread(per_run('location_ok'))}",
              f"Time value correct: {evalkit.spread(per_run('time_value_ok'))}",
              f"Location value correct: {evalkit.spread(per_run('location_value_ok'))}",
              f"Report type correct: {evalkit.spread(per_run('type_ok'))}",
              "Invented a field the report does not state (should be 0), per run: "
              + ", ".join(str(r.invented) for r in runs),
              "Forms with text left in another alphabet, per run: "
              + ", ".join(f"{r.untranslated}/{r.total - r.name_blocked - len(r.errors)}" for r in runs),
              "Reports without a valid answer, per run: "
              + ", ".join(f"{len(r.errors)}/{r.total}" for r in runs),
              "Blocked for an employee name, per run: "
              + ", ".join(str(r.name_blocked) for r in runs), "", "Run 1 in full:", first]
    return "\n".join(lines)


def main() -> None:
    evalkit.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    evalkit.add_run_args(ap)
    a = ap.parse_args()
    s = get_settings()
    n = evalkit.effective_runs(s, a.runs)
    runs = [run_eval(s) for _ in range(n)]
    verified = load_eval_set()["verified_by_owner"]
    sys.stdout.reconfigure(errors="replace")
    print(format_runs(runs, s.mode, verified, evalkit.header(s, n)))
    evalkit.save_details(a.out, {"header": evalkit.header(s, n), "runs": [asdict(r) for r in runs]})


if __name__ == "__main__":
    main()
