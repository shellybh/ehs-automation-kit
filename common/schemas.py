"""Data contracts (SPEC §6). Changing a field needs the lead's approval."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

RiskLevel = Literal["low", "medium", "high", "critical"]
ReportType = Literal["accident", "near_miss", "hazard"]
Severity = Literal["minor", "serious", "critical"]  # what happened to someone: accidents only
ControlClass = Literal["elimination", "substitution", "engineering", "administrative", "ppe"]


class Role(BaseModel):
    role_id: str
    name: str  # English
    name_he: str


class Employee(BaseModel):
    employee_id: str
    name: str
    role_id: str
    manager_id: str | None = None
    hire_date: date


class Exposure(BaseModel):
    """An employee is exposed to a hazard kind; last_done = last periodic check/training."""
    employee_id: str
    kind: Literal["noise", "work_at_height", "forklift", "general"]
    last_done: date | None = None


class Requirement(BaseModel):
    requirement_id: str
    exposure_kind: str
    name: str
    kind: Literal["medical_check", "training"]
    frequency_months: int
    source_url: str
    verified: bool = False  # only rows the owner verified may be used (decision 4b)


class ComplianceItem(BaseModel):
    employee_id: str
    requirement_id: str
    last_done: date | None
    next_due: date | None
    status: Literal["ok", "due_soon", "overdue", "never_done"]


class Finding(BaseModel):
    finding_id: str
    image_ref: str
    hazard: str
    risk_level: RiskLevel
    suggested_action: str


class CorrectiveAction(BaseModel):
    action_id: str
    text: str
    owner: str
    due_date: date
    source: Literal["incident", "finding", "manual"]
    source_ref: str | None = None
    status: Literal["open", "closed"] = "open"
    # filled by m04
    control_class: ControlClass | None = None
    stronger_suggestion: str | None = None
    classification_rationale: str | None = None


class Incident(BaseModel):
    incident_id: str
    occurred_on: date  # event date: required, never filled from reported_on
    reported_on: date  # date the form was filled
    language: Literal["he", "ar", "ru"]
    description_he: str  # structured Hebrew form
    location: str | None = None
    report_type: ReportType
    severity: Severity | None = None  # an accident: what happened
    risk_level: RiskLevel | None = None  # a near miss or a hazard: what could happen
    category: str
    missing_fields: list[str] = Field(default_factory=list)  # flagged, never guessed
    five_why: list[str] = Field(default_factory=list)  # draft
    routed_to: str  # role name

    @model_validator(mode="after")
    def _level_fits_the_type(self) -> "Incident":
        is_accident = self.report_type == "accident"
        if (self.severity is None) == is_accident or (self.risk_level is None) != is_accident:
            raise ValueError("an accident has a severity; a near miss or a hazard has a risk_level")
        return self

    @property
    def level(self) -> str:
        return self.severity or self.risk_level
