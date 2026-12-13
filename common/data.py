"""Loaders for the fictional plant in data/ (made by scripts/generate_data.py)."""
import csv
import json

from common.config import get_settings
from common.schemas import CorrectiveAction, Employee, Exposure, Incident, Role


def _csv(name: str, model):
    path = get_settings(load_env=False).data_dir / name
    with path.open(encoding="utf-8", newline="") as f:
        # empty CSV cells become None so optional fields validate
        return [model(**{k: (v or None) for k, v in row.items()}) for row in csv.DictReader(f)]


def load_roles() -> list[Role]:
    return _csv("roles.csv", Role)


def load_employees() -> list[Employee]:
    return _csv("employees.csv", Employee)


def load_exposures() -> list[Exposure]:
    return _csv("exposures.csv", Exposure)


def load_corrective_actions() -> list[CorrectiveAction]:
    return _csv("corrective_actions.csv", CorrectiveAction)


def load_incidents() -> list[Incident]:
    path = get_settings(load_env=False).data_dir / "incidents.json"
    return [Incident(**row) for row in json.loads(path.read_text(encoding="utf-8"))]
