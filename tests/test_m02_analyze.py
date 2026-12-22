import io
import json

import pytest
from PIL import Image

from common import action_queue, approvals, clock, llm
from common.action_queue import load_queue
from common.config import Settings
from modules.m02_photo_hazards.analyze import analyze_image, build_prompt
from modules.m04_corrective_actions import classify

GOOD = {"hazards": [
    {"hazard": "oil on floor", "risk_level": "medium", "suggested_action": "clean and fix leak"},
    {"hazard": "no vest", "risk_level": "high", "suggested_action": "enforce hi-vis"}], "unclear": []}


def _img(size=(2000, 1000)):
    buf = io.BytesIO()
    Image.new("RGB", size, (9, 9, 9)).save(buf, "PNG")
    return buf.getvalue()


def _settings(tmp_path, mode="demo"):
    return Settings(mode=mode, provider="gemini", gemini_model="g", gemini_key="k",
                    fixtures_dir=tmp_path / "fx", log_path=tmp_path / "log.jsonl")


def test_demo_fixture_to_findings(tmp_path):
    d = tmp_path / "fx" / "m02_photo_hazards"
    d.mkdir(parents=True)
    (d / "imgX.json").write_text(json.dumps(GOOD))
    findings, unclear = analyze_image(_img(), "imgX.jpg", settings=_settings(tmp_path))
    assert [f.finding_id[:6] for f in findings] == ["photo-", "photo-"]
    assert findings[0].finding_id.endswith("-01") and findings[1].finding_id.endswith("-02")
    assert all(f.image_ref == "imgX.jpg" for f in findings)
    assert findings[1].risk_level == "high" and unclear == []


def test_file_name_never_reaches_the_classify_prompt(tmp_path):
    """The id travels with the corrective action into the m04 prompt: no file name in it."""
    d = tmp_path / "fx" / "m02_photo_hazards"
    d.mkdir(parents=True)
    (d / "dana cohen.json").write_text(json.dumps(GOOD))
    findings, _ = analyze_image(_img(), "dana cohen.jpg", settings=_settings(tmp_path))
    approvals.submit_finding(findings[0], None)
    item_id = f"F-{findings[0].finding_id}"
    approvals.approve(item_id, "officer", "clean the floor", approvals.OFFICER, clock.today())
    prompt = classify.build_prompt(classify.unique_by_text(load_queue(action_queue.default_queue_path())))
    assert item_id in prompt and "cohen" not in prompt


def test_demo_without_fixture_is_clear_error(tmp_path):
    with pytest.raises(llm.LLMError, match="fixture"):
        analyze_image(_img(), "zzz.jpg", settings=_settings(tmp_path))


def test_live_sends_downscaled_jpeg_and_retries_bad_json(tmp_path, monkeypatch):
    sent, replies = [], ["not json", json.dumps(GOOD)]

    def fake(s, prompt, system, image, schema=None):
        sent.append(image)
        return replies.pop(0), 5, 5
    monkeypatch.setattr(llm, "_call_gemini", fake)
    findings, _ = analyze_image(_img(), "a.jpg", max_side=512, settings=_settings(tmp_path, "live"))
    assert len(findings) == 2 and len(sent) == 2  # one retry
    assert Image.open(io.BytesIO(sent[0])).size == (512, 256)
    assert (tmp_path / "log.jsonl").exists()  # cost logged


def test_live_two_bad_answers_raise(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "_call_gemini", lambda *a: ("{bad", 1, 1))
    with pytest.raises(llm.LLMError):
        analyze_image(_img(), "a.jpg", settings=_settings(tmp_path, "live"))


def test_prompt_asks_to_flag_not_guess():
    assert "unclear" in build_prompt().lower()


def test_llm_adapters_sniff_jpeg_vs_png():
    from common.llm import _mime
    assert _mime(b"\xff\xd8\xff\xe0abc") == "image/jpeg"
    assert _mime(b"\x89PNG") == "image/png"
