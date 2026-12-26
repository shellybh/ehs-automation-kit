"""Photo -> list of Finding via the shared LLM layer (common/llm.py)."""
import hashlib
from pathlib import Path

from pydantic import BaseModel, Field

from common import llm
from common.config import Settings
from common.schemas import Finding, RiskLevel
from modules.m02_photo_hazards.imaging import DEFAULT_MAX_SIDE, downscale

MODULE = "m02_photo_hazards"

SYSTEM = ("You assist an occupational safety officer reviewing a photo from a safety walk. "
          "Report only hazards you can actually see. Never invent details that are not visible.")


class HazardItem(BaseModel):
    hazard: str
    risk_level: RiskLevel
    suggested_action: str


class HazardReport(BaseModel):
    hazards: list[HazardItem]
    unclear: list[str] = Field(default_factory=list)  # things you could not assess; never guess


def build_prompt() -> str:
    return ("List the safety hazards visible in this workplace photo. For each give: hazard "
            "(short, specific), risk_level (low, medium, high or critical) and suggested_action "
            "(one concrete corrective action). If something cannot be judged from the photo "
            "(blurry, cropped, hidden), do not guess: put it in the 'unclear' list. If you see no "
            "hazard, return an empty 'hazards' list.")


def _short(hazard: str) -> str:
    return hashlib.sha256(hazard.strip().casefold().encode("utf-8")).hexdigest()[:6]


def analyze_image(image: bytes, image_ref: str, *, max_side: int = DEFAULT_MAX_SIDE,
                  settings: Settings | None = None) -> tuple[list[Finding], list[str]]:
    """Downscale, ask the model, return (draft findings, unclear notes).

    Demo mode reads fixtures/m02_photo_hazards/<image stem>.json (hand-written, not model output).
    Raises llm.LLMError on bad output (after llm.py's one retry) or unreadable images.
    """
    try:
        small = downscale(image, max_side=max_side)
    except ValueError as e:
        raise llm.LLMError(str(e)) from e
    stem = Path(image_ref).stem
    digest = hashlib.sha256(image).hexdigest()[:8]
    report = llm.generate(MODULE, stem, HazardReport, build_prompt(), system=SYSTEM,
                          image=small, settings=settings)
    # No file name in the id: the id reaches the m04 prompt, and a file name can hold a person's name.
    # The hazard text is part of it: a new analysis of the same photo can find other hazards. Its place
    # in the answer is not, so the same hazards in another order are the same findings.
    findings: dict[str, Finding] = {}
    for h in report.hazards:
        finding_id = f"photo-{digest}-{_short(h.hazard)}"
        findings.setdefault(finding_id, Finding(finding_id=finding_id, image_ref=image_ref, hazard=h.hazard,
                                                risk_level=h.risk_level, suggested_action=h.suggested_action))
    return list(findings.values()), report.unclear
