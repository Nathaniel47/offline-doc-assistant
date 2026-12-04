"""Automatic checks on a drafted question. A person still reviews everything that passes."""

import re
from functools import cache

from offlinedoc.textnorm import contains_phrase, normalise, words

TYPES = ("fact", "list", "yes_no", "unanswerable")
DUPLICATE_OVERLAP = 0.8
MAX_COPIED_WORDS = 8

_REFERS_TO_SOURCE = re.compile(
    r"\b(passage|the text|this text|the document|this document|the excerpt|mentioned above|"
    r"according to the (above|extract))\b",
    re.IGNORECASE,
)

# A question that names a provision by number tests string matching, not understanding.
_NAMES_A_PROVISION = re.compile(
    r"\b(article|clause|section|paragraph|chapter)s?\s*\(?\d|"
    r"\bthis (article|clause|section|paragraph|chapter|schedule)\b",
    re.IGNORECASE,
)


def _valid_groups(groups) -> bool:
    return (
        isinstance(groups, list)
        and bool(groups)
        and all(
            isinstance(g, list) and g and all(isinstance(v, str) and v.strip() for v in g)
            for g in groups
        )
    )


def _copies_source(question: str, source: str) -> bool:
    tokens, text = words(question), f" {' '.join(words(source))} "
    return any(
        f" {' '.join(tokens[i : i + MAX_COPIED_WORDS])} " in text
        for i in range(len(tokens) - MAX_COPIED_WORDS + 1)
    )


@cache
def _normalised(text: str) -> str:
    return normalise(text)


def problems(item: dict, chunks: list[dict]) -> list[str]:
    """Reasons to drop a draft; empty means it goes to human review."""
    question = item.get("question")
    if item.get("type") not in TYPES:
        return ["unknown type"]
    if not isinstance(question, str) or not 4 <= len(words(question)) <= 45:
        return ["question missing, too short or too long"]
    found = []
    if _REFERS_TO_SOURCE.search(question):
        found.append("question refers to the source text")
    if _NAMES_A_PROVISION.search(question):
        found.append("question names an article or clause")
    chunk = next(c for c in chunks if c["chunk_id"] == item["chunk_id"])
    if item["type"] == "unanswerable":
        return found
    if _copies_source(question, chunk["text"]):
        found.append("question copies the source wording")
    answer = item.get("reference_answer")
    if not isinstance(answer, str) or not answer.strip():
        found.append("no answer")
    quote = (item.get("evidence") or {}).get("quote")
    if not isinstance(quote, str) or len(words(quote)) < 4:
        return [*found, "no evidence quote"]
    if normalise(quote) not in _normalised(chunk["text"]):
        found.append("quote is not in the source")
    needle = normalise(quote)
    sections = {c["section_id"] for c in chunks if needle in _normalised(c["text"])}
    if len(sections) > 1:
        found.append("quote appears in more than one section")
    groups = item.get("key_facts")
    if not _valid_groups(groups):
        return [*found, "key facts malformed"]
    if item["type"] == "yes_no":
        if [normalise(v) for v in groups[0]] not in (["yes"], ["no"]):
            found.append("yes/no item without a yes or no first group")
        groups = groups[1:]
    elif item["type"] == "list" and len(groups) < 2:
        found.append("list item with fewer than two groups")
    if any(not any(contains_phrase(quote, v) for v in group) for group in groups):
        found.append("key fact not in the quote")
    if any(contains_phrase(question, v) for group in groups for v in group):
        found.append("question gives away a key fact")
    return found


def is_near_duplicate(item: dict, others: list[dict]) -> bool:
    mine = set(words(item["question"]))
    for other in others:
        theirs = set(words(other["question"]))
        if mine and len(mine & theirs) / len(mine | theirs) >= DUPLICATE_OVERLAP:
            return True
    return False
