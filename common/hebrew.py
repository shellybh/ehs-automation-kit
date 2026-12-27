"""Find words a model left in the letters of another alphabet in a form that should be in Hebrew."""
import re
from collections.abc import Iterable

# Cyrillic, and the Arabic letters, marks and digits with their presentation forms. Any other letter
# counts too, unless it is Hebrew, Latin (CNC) or Greek (unit signs such as μm).
FOREIGN = "\u0400-\u052f\u0610-\u061a\u0620-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufefc"
WORD = re.compile(rf"[\w{FOREIGN}]+")
EXPECTED = "A-Za-z\u00aa-\u03ff\u0590-\u05ff\ufb1d-\ufb4f"


def _foreign(char: str) -> bool:
    return bool(re.match(f"[{FOREIGN}]", char)
                or (char.isalpha() and not re.match(f"[{EXPECTED}]", char)))


def foreign_words(texts: Iterable[str | None]) -> list[str]:
    """Each word with at least one letter of another alphabet, once, in order of appearance."""
    return list(dict.fromkeys(w for text in texts for w in WORD.findall(text or "")
                              if any(map(_foreign, w))))


def untranslated(form) -> list[str]:
    """The same for an incident form (Incident or the model's draft): what the approvers read."""
    return foreign_words([form.location, form.description_he, *form.five_why])
