import json
from pathlib import Path

from common.config import Settings
from common.schemas import Finding
from modules.m02_photo_hazards import eval as ev

IMG_DIR = Path(__file__).resolve().parents[1] / "modules" / "m02_photo_hazards" / "eval_images"


def _f(h):
    return Finding(finding_id="x", image_ref="i", hazard=h, risk_level="low", suggested_action="a")


def test_keyword_matcher_hits_and_misses():
    exp = ["no eye protection while grinding", "forklift and pedestrians without separation"]
    got = [_f("Worker grinding without safety glasses"), _f("Housekeeping: cartons stacked")]
    assert ev.keyword_match(exp, got) == [True, False]


def test_keyword_matcher_synonyms():
    exp = ["mobile phone use while driving a forklift", "no high-visibility vest near forklift traffic"]
    got = [_f("Driver is texting on a cell phone"), _f("Worker without hi-vis vest")]
    assert ev.keyword_match(exp, got) == [True, True]


def test_recall_summary_split(tmp_path):
    rows = [ev.ImageResult("a", False, 2, 1, 3), ev.ImageResult("b", True, 2, 2, 2),
            ev.ImageResult("c", True, 2, 0, 0)]
    s = ev.summarize(rows)
    assert s["overall"] == (3, 6) and s["real"] == (1, 2) and s["synthetic"] == (2, 4)


def test_eval_demo_runs_on_all_images_without_key(tmp_path):
    s = Settings(mode="demo", log_path=tmp_path / "l")
    rows = ev.run_eval(settings=s)
    labels = json.loads((IMG_DIR / "labels.json").read_text(encoding="utf-8"))
    assert len(rows) == len(labels) == 8
    report = ev.format_report(rows, "keyword", "demo")
    assert "FIXTURES" in report and "real" in report and "synthetic" in report
    assert 0 < sum(r.matched for r in rows) <= sum(r.expected for r in rows)
