import json
import sys
from datetime import date

import pytest

from common.schemas import Incident
from modules.m03_incident_intake import sif_export, transcribe


def inc(**kw):
    base = dict(incident_id="M03-abc", occurred_on=date(2026, 12, 3),
                reported_on=date(2026, 12, 4), language="he",
                description_he="תיאור", location=None, report_type="accident",
                severity="minor", category="cut",
                missing_fields=["location"], five_why=["a", "b"], routed_to="Safety Coordinator")
    return Incident(**{**base, **kw})


def test_sif_record_roundtrips_to_incident_and_flags_review():
    rec = sif_export.to_sif(inc())
    assert Incident(**{k: v for k, v in rec.items() if k in Incident.model_fields}) == inc()
    assert rec["needs_review"] is True
    assert sif_export.to_sif(inc(missing_fields=[]))["needs_review"] is False


def test_export_file_has_envelope_utf8_and_dates_as_iso(tmp_path):
    p = sif_export.export_sif([inc(), inc(incident_id="M03-2")], tmp_path / "out" / "sif.json")
    raw = p.read_text(encoding="utf-8")
    assert "תיאור" in raw  # not escaped
    doc = json.loads(raw)
    assert doc["schema"] == "ehs-kit.incident.v2" and doc["count"] == 2
    assert doc["incidents"][0]["occurred_on"] == "2026-12-03"
    assert doc["incidents"][0]["location"] is None  # missing stays null, never filled


def test_export_has_no_employee_fields(tmp_path):
    rec = sif_export.to_sif(inc())
    assert not {"employee_id", "name", "employee"} & set(rec)


def test_importing_transcribe_does_not_import_faster_whisper():
    assert "faster_whisper" not in sys.modules


def test_transcribe_uses_injected_model_and_never_downloads(tmp_path):
    calls = {}

    class FakeModel:
        def transcribe(self, path, language=None, **kw):
            calls["language"] = language
            seg = type("S", (), {"text": " שלום "})
            return iter([seg(), seg()]), type("I", (), {"language": "he"})()

    def factory(size):
        calls["size"] = size
        return FakeModel()

    clip = tmp_path / "a.wav"
    clip.write_bytes(b"RIFF")
    r = transcribe.transcribe_audio(clip, model_factory=factory)
    assert r.text == "שלום שלום" and r.language == "he"
    assert calls["size"] == "small" and calls["language"] is None


def test_missing_audio_file_is_clear_error(tmp_path):
    with pytest.raises(transcribe.TranscriptionError, match="not found"):
        transcribe.transcribe_audio(tmp_path / "nope.wav", model_factory=lambda s: None)


def test_missing_faster_whisper_gives_install_hint(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)  # import raises ImportError
    clip = tmp_path / "a.wav"
    clip.write_bytes(b"RIFF")
    with pytest.raises(transcribe.TranscriptionError, match="uv sync --extra audio"):
        transcribe.transcribe_audio(clip)


def test_unsupported_language_rejected(tmp_path):
    clip = tmp_path / "a.wav"
    clip.write_bytes(b"RIFF")
    with pytest.raises(transcribe.TranscriptionError, match="language"):
        transcribe.transcribe_audio(clip, language="fr", model_factory=lambda s: None)
