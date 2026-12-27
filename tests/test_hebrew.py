import pytest

from common.hebrew import foreign_words


@pytest.mark.parametrize("value, words", [
    ("במعبر הייצור", ["במعبر"]),  # one word in two scripts, as in the live run of 2026-12-26
    ("ممر الإنتاج.", ["ممر", "الإنتاج"]),
    ("עובד נפל на складе", ["на", "складе"]),
    ("מכונת CNC בקו 2", []),
    ("", []),
])
def test_words_in_arabic_or_russian_letters_are_found(value, words):
    assert foreign_words([value]) == words


def test_a_repeated_word_is_listed_once():
    assert foreign_words(["ممر", "ממר ممر"]) == ["ممر"]
