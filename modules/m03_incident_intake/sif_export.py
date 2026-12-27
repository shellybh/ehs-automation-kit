"""Export incidents as JSON for the separate SIF project. Format: see the module README."""
import json
from pathlib import Path

from common.hebrew import untranslated
from common.schemas import Incident

SCHEMA_ID = "ehs-kit.incident.v2"


def to_sif(incident: Incident) -> dict:
    rec = incident.model_dump(mode="json")  # dates as ISO strings, missing values stay null
    rec["needs_review"] = bool(incident.missing_fields or untranslated(incident))
    return rec


def export_sif(incidents: list[Incident], path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema": SCHEMA_ID, "count": len(incidents), "incidents": [to_sif(i) for i in incidents]}
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p
