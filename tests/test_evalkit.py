import json
from datetime import date

from common import evalkit
from common.config import Settings


def test_spread_one_run_says_no_variation():
    assert "1 run" in evalkit.spread([0.47])


def test_spread_shows_mean_and_range():
    assert evalkit.spread([0.4, 0.5, 0.6]) == "mean 50% (range 40% to 60%, n=3)"
    assert evalkit.spread([2, 4], as_pct=False) == "mean 3 (range 2 to 4, n=2)"


def test_pct_handles_zero():
    assert evalkit.pct(1, 0) == "n/a" and evalkit.pct(1, 4) == "25%"


def test_header_names_model_runs_date_and_commit():
    s = Settings(mode="live", provider="gemini", gemini_model="g-x")
    h = evalkit.header(s, 3, today=date(2026, 12, 20))
    assert "model=g-x" in h and "runs=3" in h and "date=2026-12-20" in h and "commit=" in h


def test_demo_header_has_no_model_and_demo_is_one_run():
    s = Settings(mode="demo")
    assert "model=n/a" in evalkit.header(s, 1)
    assert evalkit.effective_runs(s, 5) == 1
    assert evalkit.effective_runs(Settings(mode="live"), 5) == 5


def test_save_details_writes_utf8_json_and_skips_without_path(tmp_path):
    evalkit.save_details(None, {"a": 1})
    p = tmp_path / "sub" / "d.json"
    evalkit.save_details(str(p), {"he": "שלום"})
    assert json.loads(p.read_text(encoding="utf-8")) == {"he": "שלום"}
