"""Personal details: two rules, deliberately different.

scrub() (common/privacy.py) is the INPUT rule, applied to incident text before it goes into a
prompt. It is aggressive: over-removing a word from the prompt is acceptable.

has_personal_details() is the OUTPUT rule, applied to the model's answer on raw strings. It uses
m03's name rule (names_in), so ordinary words do not refuse a clean talk, plus the contact formats.
"""
from common.privacy import EMAIL, ID_NUMBER, PHONE, REDACTED, scrub
from modules.m03_incident_intake.extract import names_in

__all__ = ["REDACTED", "has_personal_details", "scrub"]


def has_personal_details(text: str) -> bool:
    """OUTPUT rule, on a raw string: m03's name rule (whole words, Hebrew prefix ו/ל) or a
    contact detail. Ordinary words such as מרום pass unless a full name appears."""
    return bool(names_in(text)) or any(p.search(text) for p in (EMAIL, PHONE, ID_NUMBER))
