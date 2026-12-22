"""Recall eval on the labelled images. Run: python -m modules.m02_photo_hazards.eval

Recall = expected hazards (owner-approved labels.json) that at least one model finding covers.
Labels with approved=false are drafts: skipped unless --include-drafts, and then marked in the report.
Matcher: 'llm' (LLM judge, default in live mode) or 'keyword' (deterministic, default in demo mode).
In demo mode the findings come from hand-written fixtures, so the score is NOT a model result.
"""
import argparse
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pydantic import BaseModel

from common import evalkit, llm
from common.config import Settings, get_settings
from common.schemas import Finding
from modules.m02_photo_hazards.analyze import analyze_image
from modules.m02_photo_hazards.imaging import DEFAULT_MAX_SIDE

IMG_DIR = Path(__file__).parent / "eval_images"

# --- deterministic matcher -------------------------------------------------------------------
_PHRASES = [
    (r"eye protection|safety glasses|goggles|glasses|eyewear|face shield", " eyeprotection "),
    (r"high[- ]?visibility|hi[- ]?vis|reflective|vest", " hivis "),
    (r"seat ?belt", " seatbelt "),
    (r"mobile|cell ?phone|smartphone|texting|phone", " phone "),
    (r"fork ?lift|lift truck|pallet truck", " forklift "),
    (r"extinguisher", " extinguisher "),
    (r"pothole|crack(?:ed|s)?|damaged floor", " pothole "),
    (r"oil|grease|spill(?:ed)?", " oil "),
    (r"puddle|leak(?:ing|s)?|water", " water "),
    (r"cable|cord|wire", " cable "),
    (r"exposed conductor|bare (?:wire|copper)|exposed copper|exposed wire", " exposedwire "),
    (r"tape|taped", " tape "),
    (r"cabinet|panel|switchboard", " cabinet "),
    (r"door ?way|door|egress|exit|escape route", " egress "),
    (r"pedestrian|worker|person|people", " pedestrian "),
]
_STOP = {"a", "an", "the", "of", "on", "in", "to", "and", "or", "no", "not", "without", "with", "while",
         "near", "next", "is", "are", "at", "for", "use", "using", "from", "onto", "by", "be", "poor",
         "condition", "risk", "hazard", "trip", "slip", "fall"}
# One shared token of these is enough; otherwise two shared content tokens are needed.
_DISTINCTIVE = {"eyeprotection", "hivis", "seatbelt", "phone", "extinguisher", "pothole", "oil",
                "exposedwire", "tape", "cabinet", "egress", "housekeeping", "separation", "water"}


def _tokens(text: str) -> set[str]:
    t = text.lower()
    for pat, rep in _PHRASES:
        t = re.sub(pat, rep, t)
    out = set()
    for w in re.findall(r"[a-z]+", t):
        if w in _STOP or len(w) < 3:
            continue
        w = re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 5 else w
        out.add(w)
    return out


def keyword_match(expected: list[str], findings: list[Finding]) -> list[bool]:
    """For each expected hazard: does some finding's hazard text share enough keywords?
    (Crude on purpose: synonym normalisation + keyword overlap; one finding may cover two labels.)"""
    found = [_tokens(f.hazard) for f in findings]
    result = []
    for exp in expected:
        et = _tokens(exp)
        result.append(any(len(et & ft) >= 2 or bool(et & ft & _DISTINCTIVE) for ft in found))
    return result


# --- LLM judge (live mode) -------------------------------------------------------------------
class Judgement(BaseModel):
    covered: list[bool]  # one entry per expected hazard, same order


def llm_match(expected: list[str], findings: list[Finding], name: str,
              settings: Settings | None = None) -> list[bool]:
    prompt = ("You grade a hazard-detection result. For each EXPECTED hazard, say true if at least one "
              "FOUND hazard describes the same hazard (same underlying problem, wording may differ), "
              "else false. Return 'covered' with exactly one boolean per expected hazard, in order.\n"
              f"EXPECTED: {json.dumps(expected)}\nFOUND: {json.dumps([f.hazard for f in findings])}")
    covered = llm.generate("m02_photo_hazards", f"judge_{name}", Judgement, prompt,
                           settings=settings).covered
    if len(covered) != len(expected):
        raise llm.LLMError(f"judge returned {len(covered)} verdicts for {len(expected)} hazards")
    return covered


# --- eval ------------------------------------------------------------------------------------
@dataclass
class ImageResult:
    name: str
    synthetic: bool
    expected: int
    matched: int
    n_findings: int
    missed: list[str] = field(default_factory=list)
    found: list[str] = field(default_factory=list)  # what the model reported, for auditing a miss
    expected_text: list[str] = field(default_factory=list)
    verdicts: list[bool] = field(default_factory=list)  # judge or keyword verdict per expected hazard
    unclear: list[str] = field(default_factory=list)
    error: str | None = None  # no answer for this image: counted as a miss, and shown
    draft: bool = False  # label not approved yet (only with include_drafts)


def run_eval(settings: Settings | None = None, matcher: str | None = None,
             max_side: int = DEFAULT_MAX_SIDE, include_drafts: bool = False) -> list[ImageResult]:
    s = settings or get_settings()
    matcher = matcher or ("llm" if s.mode == "live" else "keyword")
    labels = json.loads((IMG_DIR / "labels.json").read_text(encoding="utf-8"))
    rows = []
    for name, lab in sorted(labels.items()):
        draft = not lab.get("approved")
        if draft and not include_drafts:
            continue
        exp = lab["expected_hazards"]
        try:
            findings, unclear = analyze_image((IMG_DIR / name).read_bytes(), name,
                                              max_side=max_side, settings=s)
            hit = (llm_match(exp, findings, Path(name).stem, s) if matcher == "llm"
                   else keyword_match(exp, findings))
        except llm.LLMError as e:  # one broken image must not hide the other seven
            rows.append(ImageResult(name, lab["synthetic"], len(exp), 0, 0, list(exp),
                                    expected_text=list(exp), verdicts=[False] * len(exp),
                                    error=str(e)[:300], draft=draft))
            continue
        rows.append(ImageResult(name, lab["synthetic"], len(exp), sum(hit), len(findings),
                                [e for e, h in zip(exp, hit, strict=True) if not h],
                                found=[f.hazard for f in findings], expected_text=list(exp),
                                verdicts=list(hit), unclear=unclear, draft=draft))
    return rows


def summarize(rows: list[ImageResult]) -> dict[str, tuple[int, int]]:
    def agg(rs):
        return (sum(r.matched for r in rs), sum(r.expected for r in rs))
    return {"overall": agg(rows), "real": agg([r for r in rows if not r.synthetic]),
            "synthetic": agg([r for r in rows if r.synthetic])}


def _pct(m: int, e: int) -> str:
    return f"{m}/{e} = {100 * m / e:.0f}%" if e else "n/a"


def format_report(rows: list[ImageResult], matcher: str, mode: str) -> str:
    lines = []
    if mode == "demo":
        lines.append("DEMO MODE: findings come from hand-written FIXTURES, not from a model. "
                     "This score shows the pipeline works, not how good any model is.")
    lines.append(f"Matcher: {matcher}")
    for r in rows:
        kind = ("synthetic" if r.synthetic else "real") + (", DRAFT label" if r.draft else "")
        lines.append(f"{r.name} ({kind}): recall {_pct(r.matched, r.expected)}, "
                     f"{r.n_findings} findings" + (f", missed: {'; '.join(r.missed)}" if r.missed else ""))
    s = summarize(rows)
    lines.append(f"Recall real:      {_pct(*s['real'])}")
    lines.append(f"Recall synthetic: {_pct(*s['synthetic'])}")
    lines.append(f"Recall overall:   {_pct(*s['overall'])}")
    lines.append("Small eval (8 images); synthetic images are weaker evidence than field photos.")
    if any(r.draft for r in rows):
        lines.append("DRAFT labels are included: not approved by a safety officer yet.")
    return "\n".join(lines)


def format_runs(runs: list[list[ImageResult]], matcher: str, mode: str, header: str = "") -> str:
    """One run: the usual report. Several: mean and range, a per-image hit count, then run 1 in full."""
    first = format_report(runs[0], matcher, mode)
    errors = [f"ERROR {r.name}: {r.error}" for rows in runs for r in rows if r.error]
    if len(runs) == 1:
        return "\n".join(x for x in [header, first, *errors] if x)
    sums = [summarize(rows) for rows in runs]
    lines = [header, f"Runs: {len(runs)}"] if header else [f"Runs: {len(runs)}"]
    for key, label in (("overall", "overall"), ("real", "real photos"), ("synthetic", "synthetic")):
        vals = [m / e for m, e in (x[key] for x in sums) if e]
        lines.append(f"Recall {label}: {evalkit.spread(vals)}")
    lines.append("Hits per image across runs (expected hazards found):")
    for i, r in enumerate(runs[0]):
        hits = ", ".join(f"{rows[i].matched}/{rows[i].expected}" for rows in runs)
        lines.append(f"  {r.name}: {hits}")
    lines += ["", "Run 1 in full:", first, *errors]
    return "\n".join(lines)


def main() -> None:
    evalkit.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--matcher", choices=["keyword", "llm"], help="default: llm in live, keyword in demo")
    ap.add_argument("--max-side", type=int, default=DEFAULT_MAX_SIDE)
    ap.add_argument("--include-drafts", action="store_true",
                    help="also score images whose labels are not approved yet (marked DRAFT)")
    evalkit.add_run_args(ap)
    a = ap.parse_args()
    s = get_settings()
    matcher = a.matcher or ("llm" if s.mode == "live" else "keyword")
    if s.mode == "demo" and matcher == "llm":
        raise SystemExit("The llm matcher needs EHS_MODE=live (no judge fixtures exist).")
    n = evalkit.effective_runs(s, a.runs)
    runs = [run_eval(s, matcher, a.max_side, a.include_drafts) for _ in range(n)]
    print(format_runs(runs, matcher, s.mode, evalkit.header(s, n)))
    evalkit.save_details(a.out, {"header": evalkit.header(s, n), "matcher": matcher,
                                 "runs": [[asdict(r) for r in rows] for rows in runs]})


if __name__ == "__main__":
    main()
