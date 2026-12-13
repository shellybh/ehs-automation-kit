"""Incident files under data/queue/ (JSON lines).

m03_incidents.jsonl  approved incidents, read by m05
m03_pending.jsonl    submitted in the app or through the endpoint, waiting for approval
m03_rejected.jsonl   ids the approver rejected
m03_reporters.jsonl  who reported each pending incident (kept out of the incident record, so it
                     never reaches a prompt or the SIF export)
All are append-only: the endpoint and the app are separate processes, so nothing is rewritten.
Pending = in the pending file and neither approved nor rejected.
"""
import json
import threading
from pathlib import Path

from common.config import get_settings
from common.schemas import Incident

_LOCK = threading.Lock()  # the endpoint is threaded


def default_store_path() -> Path:
    return get_settings(load_env=False).data_dir / "queue" / "m03_incidents.jsonl"


def _existing_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["incident_id"] for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()}


def submit(incident: Incident, path: Path | None = None) -> bool:
    """Append one approved incident. Returns False (writes nothing) if its incident_id is already
    stored or was rejected."""
    path = path or default_store_path()
    with _LOCK:
        if incident.incident_id in _existing_ids(path) or is_rejected(incident.incident_id, path):
            return False
        _append(path, incident.model_dump_json())
    return True


def pending_path(path: Path | None = None) -> Path:
    return (path or default_store_path()).with_name("m03_pending.jsonl")


def _rejected_path(path: Path | None = None) -> Path:
    return (path or default_store_path()).with_name("m03_rejected.jsonl")


def is_rejected(incident_id: str, path: Path | None = None) -> bool:
    return incident_id in _existing_ids(_rejected_path(path))


def _append(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _reporters_path(path: Path | None = None) -> Path:
    return (path or default_store_path()).with_name("m03_reporters.jsonl")


def reporter_of(incident_id: str, path: Path | None = None) -> str | None:
    file = _reporters_path(path)
    if not file.exists():
        return None
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.strip() and (row := json.loads(line))["incident_id"] == incident_id:
            return row["employee_id"]
    return None


def add_pending(incident: Incident, path: Path | None = None,
                reporter_id: str | None = None) -> str:
    """Queue for approval. Returns "queued", "already_pending", "already_approved"
    or "already_rejected"; only "queued" writes."""
    with _LOCK:
        iid = incident.incident_id
        if iid in _existing_ids(path or default_store_path()):
            return "already_approved"
        if iid in _existing_ids(_rejected_path(path)):
            return "already_rejected"
        if iid in _existing_ids(pending_path(path)):
            return "already_pending"
        if reporter_id:  # written first, so a pending incident always has its reporter
            _append(_reporters_path(path),
                    json.dumps({"incident_id": iid, "employee_id": reporter_id}))
        _append(pending_path(path), incident.model_dump_json())
    return "queued"


def list_pending(path: Path | None = None) -> list[Incident]:
    queue = pending_path(path)
    if not queue.exists():
        return []
    decided = _existing_ids(path or default_store_path()) | _existing_ids(_rejected_path(path))
    rows = [Incident.model_validate_json(line)
            for line in queue.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [i for i in rows if i.incident_id not in decided]


def list_approved(path: Path | None = None) -> list[Incident]:
    path = path or default_store_path()
    if not path.exists():
        return []
    return [Incident.model_validate_json(line)
            for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def approve(incident_id: str, path: Path | None = None) -> bool:
    """Move a pending incident to the approved store. False if it is not pending."""
    match = [i for i in list_pending(path) if i.incident_id == incident_id]
    return bool(match) and submit(match[0], path)


def reject(incident_id: str, path: Path | None = None) -> bool:
    """Mark a pending incident as rejected. False if it is not pending."""
    if incident_id not in {i.incident_id for i in list_pending(path)}:
        return False
    with _LOCK:
        _append(_rejected_path(path), json.dumps({"incident_id": incident_id}))
    return True
