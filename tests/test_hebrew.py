import pytest

from common.hebrew import foreign_words


@pytest.mark.parametrize("value, words", [
    ("במعبر הייצור", ["במعبر"]),  # one word in two scripts, as in the live run of 2026-12-26
    ("ممر الإنتاج.", ["ممر", "الإنتاج"]),
    ("עובד נפל на складе", ["на", "складе"]),
    ("סדנת ה\u056dזקה", ["ה\u056dזקה"]),  # an Armenian letter, as in the live run of 2026-12-27
    ("מכונת CNC בקו 2", []),
    ("משטח של 2 מ² ליד café, 50 μm", []),  # Latin letters, digits and unit signs are fine
    ("", []),
])
def test_words_with_letters_of_another_alphabet_are_found(value, words):
    assert foreign_words([value]) == words


def test_a_repeated_word_is_listed_once():
    assert foreign_words(["ممر", "ממר ممر"]) == ["ممر"]
