import json
from datetime import date

from common.schemas import CorrectiveAction, Finding
from modules.m02_photo_hazards.action_queue import default_due_date, enqueue_approved


def _f(i, approved):
    return Finding(finding_id=f"img01-0{i}", image_ref="img01.jpg", hazard=f"h{i}", risk_level="high",
                   suggested_action=f"do {i}", approved_by_officer=approved)


def test_only_approved_reach_queue(tmp_path):
    q = tmp_path / "q" / "m04.jsonl"
    n = enqueue_approved([_f(1, True), _f(2, False), _f(3, True)], "Dana", date(2026, 12, 1), q)
    rows = [json.loads(line) for line in q.read_text(encoding="utf-8").splitlines()]
    assert n == 2 and [r["source_ref"] for r in rows] == ["img01-01", "img01-03"]
    ca = CorrectiveAction(**rows[0])
    assert ca.source == "finding" and ca.owner == "Dana" and ca.status == "open"


def test_nothing_approved_writes_nothing(tmp_path):
    q = tmp_path / "m04.jsonl"
    assert enqueue_approved([_f(1, False)], "Dana", date(2026, 12, 1), q) == 0
    assert not q.exists()


def test_resend_is_idempotent(tmp_path):
    q = tmp_path / "m04.jsonl"
    fs = [_f(1, True)]
    enqueue_approved(fs, "Dana", date(2026, 12, 1), q)
    assert enqueue_approved(fs, "Dana", date(2026, 12, 1), q) == 0
    assert len(q.read_text().splitlines()) == 1


def test_default_due_date_by_risk():
    d = date(2026, 1, 1)
    assert default_due_date("critical", d) < default_due_date("low", d)


def test_same_file_name_different_images_both_queued(tmp_path):
    import io
    import json as _json

    from PIL import Image

    from common.config import Settings
    from modules.m02_photo_hazards.analyze import analyze_image

    d = tmp_path / "fx" / "m02_photo_hazards"
    d.mkdir(parents=True)
    (d / "photo.json").write_text(_json.dumps({"hazards": [
        {"hazard": "h", "risk_level": "low", "suggested_action": "a"}], "unclear": []}))
    s = Settings(mode="demo", provider="gemini", gemini_model="g", gemini_key="k",
                 fixtures_dir=tmp_path / "fx", log_path=tmp_path / "log.jsonl")

    def img(color):
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), color).save(buf, "PNG")
        return buf.getvalue()

    q = tmp_path / "q.jsonl"
    total = 0
    for color in [(1, 1, 1), (200, 0, 0)]:
        fs, _ = analyze_image(img(color), "photo.jpg", settings=s)
        for f in fs:
            f.approved_by_officer = True
        total += enqueue_approved(fs, "Dana", date(2026, 12, 1), q)
    assert total == 2 and len(q.read_text().splitlines()) == 2
    fs, _ = analyze_image(img((1, 1, 1)), "photo.jpg", settings=s)  # same image again: dedup
    fs[0].approved_by_officer = True
    assert enqueue_approved(fs, "Dana", date(2026, 12, 1), q) == 0
