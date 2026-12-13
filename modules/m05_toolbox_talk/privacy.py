"""Personal details: two rules, deliberately different.

scrub() is the INPUT rule, applied to incident text before it goes into a prompt. It is aggressive:
every word of every employee name is removed, with Hebrew prefix letters (alone or combined, such
as מאלעד, שאלעד, כשאלעד) and with geresh or apostrophe spellings (תורג׳מן). A word that is also an
everyday word (מרום, שמש) is removed too. Over-removing a word from the prompt is acceptable.

has_personal_details() is the OUTPUT rule, applied to the model's answer on raw strings. It uses
m03's name rule (names_in), so ordinary words do not refuse a clean talk, plus the contact formats.

Both also catch phone numbers, ID numbers and e-mail addresses.
"""
import re
from functools import lru_cache

from common.data import load_employees
from modules.m03_incident_intake.extract import names_in

REDACTED = "[הוסר]"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 050-1234567, 050-123-4567, 050 1234567, 03-123-4567, +972501234567
PHONE = re.compile(r"(?<!\d)(?:\+972[\s-]?|0)\d{1,2}[\s-]?\d{3}[\s-]?\d{4}(?!\d)")
ID_NUMBER = re.compile(r"(?<!\d)\d{9}(?!\d)")  # Israeli ID number: 9 digits
WORD = re.compile(r"[\w׳״'’`\"]+")  # letters, digits, geresh, gershayim, apostrophes
MARKS = str.maketrans("", "", "׳״'’`\"")  # dropped before comparing, so תורג׳מן = תורגמן
PREFIX_LETTERS = "והבכלמש"  # one-letter Hebrew prefixes: and, the, in, as, to, from, that
MAX_PREFIX = 3  # up to three prefix letters in a row, e.g. וכש


@lru_cache(maxsize=1)
def _name_words() -> frozenset[str]:
    """Every word of every employee name (full names are never needed: their words are enough)."""
    return frozenset(w.translate(MARKS) for e in load_employees()
                     for w in re.split(r"[\s-]+", e.name) if w)


def _is_name_word(token: str) -> bool:
    word = token.translate(MARKS)
    for k in range(MAX_PREFIX + 1):
        if k and (k >= len(word) or word[k - 1] not in PREFIX_LETTERS):
            break  # a prefix must be all prefix letters, and the rest of the word must remain
        if word[k:] in _name_words():
            return True
    return False


def scrub(text: str) -> str:
    """INPUT rule, before the prompt: contact details, then every employee name word."""
    for pattern in (EMAIL, PHONE, ID_NUMBER):
        text = pattern.sub(REDACTED, text)
    return WORD.sub(lambda m: REDACTED if _is_name_word(m.group()) else m.group(), text)


def has_personal_details(text: str) -> bool:
    """OUTPUT rule, on a raw string: m03's name rule (whole words, Hebrew prefix ו/ל) or a
    contact detail. Ordinary words such as מרום pass unless a full name appears."""
    return bool(names_in(text)) or any(p.search(text) for p in (EMAIL, PHONE, ID_NUMBER))
