from datetime import date

import pytest
from pydantic import ValidationError

from common.schemas import ComplianceItem, CorrectiveAction, Finding, Incident, Requirement


def test_requirement_defaults_to_unverified():
    r = Requirement(requirement_id="Q1", exposure_kind="noise", name="Audiogram",
                    kind="medical_check", frequency_months=12, source_url="https://example.org")
    assert r.verified is False


def test_finding_defaults_to_unapproved():
    f = Finding(finding_id="F1", image_ref="img.jpg", hazard="x", risk_level="high",
                suggested_action="fix")
    assert f.approved_by_officer is False


def test_finding_rejects_bad_risk_level():
    with pytest.raises(ValidationError):
        Finding(finding_id="F1", image_ref="i", hazard="x", risk_level="huge",
                suggested_action="fix")


def test_corrective_action_source_and_classification_fields():
    a = CorrectiveAction(action_id="A1", text="t", owner="o", due_date=date(2026, 1, 1),
                         source="incident")
    assert a.control_class is None and a.stronger_suggestion is None
    with pytest.raises(ValidationError):
        CorrectiveAction(action_id="A1", text="t", owner="o", due_date=date(2026, 1, 1),
                         source="rumour")


def test_incident_missing_fields_and_five_why():
    i = Incident(incident_id="I1", occurred_on=date(2026, 1, 1), reported_on=date(2026, 1, 2),
                 language="he",
                 description_he="תיאור", severity="minor", category="slip",
                 missing_fields=["location"], five_why=["why1"], routed_to="Line Supervisor")
    assert i.missing_fields == ["location"]
    assert i.location is None


@pytest.mark.parametrize("missing", ["occurred_on", "reported_on"])
def test_incident_needs_both_dates(missing):
    kw = dict(incident_id="I1", occurred_on=date(2026, 1, 1), reported_on=date(2026, 1, 2),
              language="he", description_he="x", severity="minor", category="slip",
              routed_to="Line Supervisor")
    del kw[missing]
    with pytest.raises(ValidationError):
        Incident(**kw)


def test_compliance_item_status():
    with pytest.raises(ValidationError):
        ComplianceItem(employee_id="E1", requirement_id="Q1", last_done=None,
                       next_due=None, status="maybe")
