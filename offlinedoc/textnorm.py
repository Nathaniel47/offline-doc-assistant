"""Light text normalisation for checking quotes. The answer scorer (Step 4) goes further."""

import re
import unicodedata

_QUOTES = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}
)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).lower()
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalise(text))


def contains_phrase(haystack: str, phrase: str) -> bool:
    """Whole-word containment, so "5" is not found inside "15"."""
    needle = normalise(phrase)
    if not needle:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9]|\.\d)"
    return re.search(pattern, normalise(haystack)) is not None
