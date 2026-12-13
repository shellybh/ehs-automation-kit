"""Voice note -> text with faster-whisper, run locally (no API, no key).

faster-whisper is an optional extra (uv sync --extra audio): imported lazily, only when a real clip is
transcribed. The first real run downloads the model from the Hugging Face hub; tests and CI
never do (they inject a fake model_factory or use the text fixtures).
"""
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = "small"  # start small (SPEC §8); larger models are more accurate but slower
LANGUAGES = ("he", "ar", "ru")


class TranscriptionError(RuntimeError):
    pass


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str


def _default_factory(size: str):
    try:
        from faster_whisper import WhisperModel  # lazy: heavy, optional
    except ImportError as e:
        raise TranscriptionError(
            "faster-whisper is not installed. Run: uv sync --extra audio "
            "(optional; the demo and the tests do not need it)") from e
    return WhisperModel(size, device="cpu", compute_type="int8")


def transcribe_audio(path: str | Path, *, language: str | None = None, model_size: str = DEFAULT_MODEL,
                     model_factory=None) -> Transcript:
    """Transcribe one clip. language=None lets Whisper detect it (must end up he/ar/ru)."""
    p = Path(path)
    if not p.is_file():
        raise TranscriptionError(f"Audio file not found: {p.name}")
    if language is not None and language not in LANGUAGES:
        raise TranscriptionError(f"Unsupported language {language!r}; use one of {LANGUAGES}")
    model = (model_factory or _default_factory)(model_size)
    try:
        segments, info = model.transcribe(str(p), language=language)
        text = " ".join(s.text.strip() for s in segments).strip()
    except Exception as e:
        raise TranscriptionError(f"Transcription failed ({type(e).__name__})") from None
    if not text:
        raise TranscriptionError("No speech recognised in the clip")
    return Transcript(text=text, language=info.language)
