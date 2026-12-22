import json
import sys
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


def test_eval_skips_draft_labels_unless_asked(tmp_path, monkeypatch):
    s = Settings(mode="demo", log_path=tmp_path / "l")
    labels = json.loads((IMG_DIR / "labels.json").read_text(encoding="utf-8"))
    labels["img03.jpg"]["approved"] = False
    drafts = {"img03.jpg"}
    img_dir = tmp_path / "eval_images"
    img_dir.mkdir()
    (img_dir / "labels.json").write_text(json.dumps(labels), encoding="utf-8")
    for name in labels:
        (img_dir / name).write_bytes((IMG_DIR / name).read_bytes())
    monkeypatch.setattr(ev, "IMG_DIR", img_dir)
    approved_only = ev.run_eval(settings=s)
    assert {r.name for r in approved_only}.isdisjoint(drafts)
    with_drafts = ev.run_eval(settings=s, include_drafts=True)
    assert len(with_drafts) == len(labels)
    assert {r.name for r in with_drafts if r.draft} == drafts
    report = ev.format_report(with_drafts, "keyword", "demo")
    assert "draft" in report.lower() and "not approved" in report.lower()


def test_eval_demo_runs_on_all_images_without_key(tmp_path):
    s = Settings(mode="demo", log_path=tmp_path / "l")
    rows = ev.run_eval(settings=s)
    labels = json.loads((IMG_DIR / "labels.json").read_text(encoding="utf-8"))
    assert len(labels) == 8
    assert len(rows) == sum(1 for lab in labels.values() if lab["approved"]) == 8
    report = ev.format_report(rows, "keyword", "demo")
    assert "FIXTURES" in report and "real" in report and "synthetic" in report
    assert 0 < sum(r.matched for r in rows) <= sum(r.expected for r in rows)


def _row(name, matched, expected=2, error=None, synthetic=True):
    return ev.ImageResult(name, synthetic, expected, matched, 1, [], error=error)


def test_one_broken_image_is_a_visible_miss_not_a_crash(monkeypatch):
    from common import llm

    def boom(image, name, **kw):
        if name == "img02.jpg":
            raise llm.LLMError("cut off")
        return [], []

    monkeypatch.setattr(ev, "analyze_image", boom)
    monkeypatch.setattr(ev, "llm_match", lambda exp, f, name, s=None: [False] * len(exp))
    rows = ev.run_eval(settings=Settings(mode="live"), matcher="llm")
    bad = next(r for r in rows if r.name == "img02.jpg")
    assert bad.error == "cut off" and bad.matched == 0 and bad.missed == bad.expected_text
    assert len(rows) == 8
    assert "ERROR img02.jpg: cut off" in ev.format_runs([rows], "llm", "live")


def test_run_keeps_what_the_model_found_and_the_verdicts(monkeypatch):
    from common.schemas import Finding
    f = Finding(finding_id="x", image_ref="img01.jpg", hazard="debris by the machine",
                risk_level="low", suggested_action="clear", approved_by_officer=False)
    monkeypatch.setattr(ev, "analyze_image", lambda *a, **k: ([f], ["interlock status"]))
    monkeypatch.setattr(ev, "llm_match", lambda exp, fnd, name, s=None: [True] * len(exp))
    r = ev.run_eval(settings=Settings(mode="live"), matcher="llm")[0]
    assert r.found == ["debris by the machine"] and r.unclear == ["interlock status"]
    assert r.verdicts == [True] * r.expected


def test_several_runs_show_mean_range_and_hits_per_image():
    runs = [[_row("a", 0), _row("b", 2)], [_row("a", 2), _row("b", 2)]]
    out = ev.format_runs(runs, "llm", "live", header="HDR")
    assert out.startswith("HDR") and "Runs: 2" in out
    assert "mean 75% (range 50% to 100%, n=2)" in out
    assert "a: 0/2, 2/2" in out and "Run 1 in full:" in out


def test_a_single_run_says_it_shows_no_variation():
    out = ev.format_runs([[_row("a", 1)]], "keyword", "demo")
    assert "Runs:" not in out


def test_detail_file_has_every_run(tmp_path, monkeypatch):
    out = tmp_path / "d.json"
    monkeypatch.setattr(sys, "argv", ["eval", "--out", str(out), "--runs", "3"])
    monkeypatch.setattr(ev, "get_settings", lambda: Settings(mode="demo"))
    ev.main()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data["runs"]) == 1 and "mode=demo" in data["header"]  # demo repeats nothing
