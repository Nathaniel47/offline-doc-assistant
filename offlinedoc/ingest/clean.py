"""Tidy extracted page text and flag pages that are not usable prose."""

import re
import unicodedata
from collections import Counter

EDGE_LINES = 3
MIN_REPEAT_PAGES = 3
REPEAT_SHARE = 0.4
MIN_PROSE_WORDS = 40
MAX_NUMERIC_SHARE = 0.35

_PAGE_COUNTER = re.compile(r"\bpage\s+\d+(\s+of\s+\d+)?\b", re.IGNORECASE)
_DOT_LEADER = re.compile(r"(\.\s?){5,}")


def normalise(text: str) -> str:
    """Fold ligatures and odd spaces, and drop control characters."""
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    text = "".join(c for c in text if c == "\n" or c == "\t" or unicodedata.category(c) != "Cc")
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))


def _edge_key(line: str) -> str:
    return re.sub(r"\d+", "#", line.lower())


def remove_running_lines(pages: list[str]) -> list[str]:
    """Drop headers and footers: lines near a page edge that recur on many pages."""
    split = [[line for line in page.split("\n") if line] for page in pages]
    seen: Counter[str] = Counter()
    for lines in split:
        seen.update({_edge_key(x) for x in lines[:EDGE_LINES] + lines[-EDGE_LINES:]})
    threshold = max(MIN_REPEAT_PAGES, int(REPEAT_SHARE * len(pages)))
    repeated = {key for key, count in seen.items() if count >= threshold}
    cleaned = []
    for lines in split:
        keep = []
        for index, line in enumerate(lines):
            at_edge = index < EDGE_LINES or index >= len(lines) - EDGE_LINES
            if at_edge and _edge_key(line) in repeated:
                continue
            if _PAGE_COUNTER.fullmatch(line):
                continue
            keep.append(line)
        cleaned.append("\n".join(keep))
    return cleaned


def vocabulary(pages: list[str]) -> set[str]:
    return set(re.findall(r"[a-z]+(?:-[a-z]+)*", "\n".join(pages).lower()))


def join_hyphenated(text: str, words: set[str]) -> str:
    """Rejoin a word split across lines, keeping the hyphen unless the joined word is known."""

    def repair(match: re.Match) -> str:
        head, tail = match.group(1), match.group(2)
        return head + tail if (head + tail).lower() in words else f"{head}-{tail}"

    return re.sub(r"([A-Za-z]+)-\n([a-z]+)", repair, text)


def clean_pages(pages: list[str]) -> list[str]:
    pages = remove_running_lines([normalise(page) for page in pages])
    words = vocabulary(pages)
    return [join_hyphenated(page, words) for page in pages]


def page_problem(text: str) -> str | None:
    """Why a page should be left out, or None if it looks like prose."""
    tokens = text.split()
    if len(tokens) < MIN_PROSE_WORDS:
        return "too little text"
    if len(_DOT_LEADER.findall(text)) >= 5:
        return "contents or index page"
    numeric = sum(1 for token in tokens if re.fullmatch(r"[$£]?[\d.,]+%?[)\].,;:]?", token))
    if numeric / len(tokens) > MAX_NUMERIC_SHARE:
        return "mostly numbers (table)"
    return None
