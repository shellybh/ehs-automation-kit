"""Accuracy on the labelled actions. Run: python -m modules.m04_corrective_actions.eval

Labels are in eval_set.json; the report warns while verified_by_owner is false. In demo mode the
predictions come from a hand-written fixture, so the number is NOT model accuracy.
"""
import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from common import evalkit, llm
from common.config import Settings, get_settings
from common.schemas import CorrectiveAction
from modules.m04_corrective_actions.classify import LEVELS, classify

EVAL_SET = Path(__file__).parent / "eval_set.json"
UNCLEAR = "not enough information"


@dataclass
class Result:
    correct: int
    total: int
    by_label: dict = field(default_factory=dict)  # label -> (correct, total)
    misses: list = field(default_factory=list)  # (id, text, expected, predicted)
    predictions: dict = field(default_factory=dict)  # id -> class the model gave, for auditing
    error: str | None = None  # no valid answer: every action counts as wrong, and this is shown


def load_eval_set() -> dict:
    return json.loads(EVAL_SET.read_text(encoding="utf-8"))


def score(rows: list[dict], predicted: dict[str, str | None]) -> Result:
    result = Result(0, len(rows))
    for r in rows:
        got = predicted[r["id"]]
        hit = got == r["label"]
        result.correct += hit
        c, t = result.by_label.get(r["label"], (0, 0))
        result.by_label[r["label"]] = (c + hit, t + 1)
        if not hit:
            result.misses.append((r["id"], r["text"], r["label"], got))
    result.predictions = dict(predicted)
    return result


def run_eval(settings: Settings | None = None) -> Result:
    rows = load_eval_set()["actions"]
    actions = [CorrectiveAction(action_id=r["id"], text=r["text"], owner="eval",
                                due_date=date(2026, 12, 31), source="manual") for r in rows]
    try:
        out = classify(actions, name="eval", settings=settings or get_settings())
    except llm.LLMError as e:  # a failed call is a result too: shown, not a crash
        return Result(0, len(rows), misses=[(r["id"], r["text"], r["label"], None) for r in rows],
                      error=str(e)[:400])
    return score(rows, {a.action_id: a.control_class for a in out})


def format_report(result: Result, mode: str, verified: bool) -> str:
    lines = []
    if mode == "demo":
        lines.append("DEMO MODE: predictions come from a hand-written FIXTURE, not from a model. "
                     "This number is NOT model accuracy; it only shows the pipeline works.")
    if not verified:
        lines.append("Labels are hand-written drafts, not yet verified by the safety officer.")
    for label in [*LEVELS, None]:
        if label in result.by_label:
            c, t = result.by_label[label]
            lines.append(f"{label or UNCLEAR}: {c}/{t}")
    for i, text, expected, got in result.misses:
        lines.append(f"MISS {i}: expected {expected or UNCLEAR}, got {got or UNCLEAR}: {text}")
    pct = f"{100 * result.correct / result.total:.0f}%" if result.total else "n/a"
    lines.append(f"Accuracy: {result.correct}/{result.total} = {pct}")
    return "\n".join(lines)


def format_runs(runs: list[Result], mode: str, verified: bool, header: str = "") -> str:
    first = format_report(runs[0], mode, verified)
    errors = [f"ERROR run {i}: {r.error}" for i, r in enumerate(runs, 1) if r.error]
    if len(runs) == 1:
        return "\n".join(x for x in [header, first, *errors] if x)
    lines = [header] if header else []
    lines += [f"Runs: {len(runs)}",
              f"Accuracy: {evalkit.spread([r.correct / r.total for r in runs if r.total])}",
              "Correct per run: " + ", ".join(f"{r.correct}/{r.total}" for r in runs)]
    for label in [*LEVELS, None]:
        vals = [r.by_label[label][0] / r.by_label[label][1] for r in runs if label in r.by_label]
        if vals:
            lines.append(f"{label or UNCLEAR}: {evalkit.spread(vals)}")
    lines += ["", "Run 1 in full:", first, *errors]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    evalkit.add_run_args(ap)
    a = ap.parse_args()
    s = get_settings()
    n = evalkit.effective_runs(s, a.runs)
    runs = [run_eval(s) for _ in range(n)]
    # Hebrew on a Windows console with a legacy code page must not crash the eval
    sys.stdout.reconfigure(errors="replace")
    print(format_runs(runs, s.mode, load_eval_set()["verified_by_owner"], evalkit.header(s, n)))
    evalkit.save_details(a.out, {"header": evalkit.header(s, n), "runs": [asdict(r) for r in runs]})


if __name__ == "__main__":
    main()
