"""Find words a model left in Arabic or Russian letters in a form that should be in Hebrew."""
import re
from collections.abc import Iterable

# Cyrillic, and the Arabic letters, marks and digits with their presentation forms
FOREIGN = "\u0400-\u052f\u0610-\u061a\u0620-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufefc"
WORD = re.compile(rf"[\w{FOREIGN}]*[{FOREIGN}][\w{FOREIGN}]*")


def foreign_words(texts: Iterable[str | None]) -> list[str]:
    """Each word with at least one Arabic or Russian letter, once, in order of appearance."""
    return list(dict.fromkeys(w for text in texts for w in WORD.findall(text or "")))


def untranslated(form) -> list[str]:
    """The same for an incident form (Incident or the model's draft): what the approvers read."""
    return foreign_words([form.location, form.description_he, *form.five_why])
