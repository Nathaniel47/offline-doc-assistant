"""Split the Constitution's page text into its preamble, articles, schedule sections and oaths.

Only the Constitution itself is kept. The copy also carries a cover page, an editor's note, contents
lists, the promulgation law and amendment endnotes; none of these reach the chunks.
"""

import re
from dataclasses import dataclass, field

BODY_START = "IN THE NAME OF THE ALMIGHTY GOD"
ENDNOTES_START = "* This document has been amended"
SIGNATURE_START = "Made this"

# Subheadings that the general rule misses: they wrap, end in a full stop or use lower-case words.
_IRREGULAR_SUBHEADINGS = (
    "Summoning, Dissolution",
    "Appointment, retirement and removal of",
    "Appointment, Retirement and Removal of",
    "Ownership of land by Non-Citizens",
)

_AMENDMENT_OPEN = re.compile(r"(?<![\w)])\d{1,2} ?\[")
_NUMBERED = re.compile(r"(\d{1,3})\. ?([“\"]?)([A-Z][^a-z]+)")
_CHAPTER = re.compile(r"CHAPTER [A-Z]+(-[A-Z]+)?")
_OATH = re.compile(r"THE [A-Z’' \-]*OATH[A-Z’' \-]*")
_MINOR_WORDS = {"a", "an", "and", "by", "etc", "for", "from", "in", "of", "on", "the", "to", "with"}


@dataclass
class Section:
    key: str
    heading: str
    chapter: str
    amended: bool = False
    quoted: bool = False  # reprinted inside quotation marks by the amendment
    lines: list[tuple[int, str]] = field(default_factory=list)  # (page number, text)


def _is_capitals(line: str) -> bool:
    return bool(re.search(r"[A-Z]{3}", line)) and not re.search(r"[a-z]", line)


def _is_subheading(line: str) -> bool:
    """A title-case line with no closing punctuation, such as "The Supreme Court"."""
    if line.endswith((".", ";", ":", "—", ",", "?", "!", "”", ")")) or not line[0].isupper():
        return False
    words = re.findall(r"[A-Za-z]+", line)
    return all(w[0].isupper() or w.lower() in _MINOR_WORDS for w in words)


def _unmark(line: str) -> tuple[str, bool]:
    """Remove the brackets and endnote numbers that mark amended text."""
    plain = _AMENDMENT_OPEN.sub("", line).replace("[", "").replace("]", "")
    return plain.strip(), plain != line


def _body_lines(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    lines = [(page, line) for page, text in pages for line in text.split("\n") if line]
    starts = [i for i, (_, line) in enumerate(lines) if line == BODY_START]
    if not starts:
        raise ValueError(f"could not find the start of the text: {BODY_START!r}")
    body = []
    for page, line in lines[starts[0] :]:
        if line.startswith((ENDNOTES_START, SIGNATURE_START)):
            break
        body.append((page, line))
    return body


def _drop_trailing_subheadings(section: Section) -> None:
    while section.lines and _is_subheading(section.lines[-1][1]):
        section.lines.pop()


def parse(pages: list[tuple[int, str]]) -> list[Section]:
    """Sections in document order. Article and schedule numbers must run on without gaps."""
    body = _body_lines(pages)
    found = [Section("preamble", "Preamble", "Preamble")]
    chapter, schedule = "Preamble", 0
    articles = schedule_sections = oaths = 0
    between_headings = False  # inside chapter, part or schedule title lines
    index = 0
    while index < len(body):
        page, raw = body[index]
        line, amended = _unmark(raw)
        index += 1
        numbered = _NUMBERED.fullmatch(line)
        expected = (schedule_sections if schedule else articles) + 1
        if _CHAPTER.fullmatch(line) or line in ("FIRST SCHEDULE", "SECOND SCHEDULE"):
            _drop_trailing_subheadings(found[-1])
            if line.endswith("SCHEDULE"):
                schedule = 1 if line.startswith("FIRST") else 2
            chapter, between_headings = line, True
        elif numbered and int(numbered.group(1)) == expected and schedule < 2:
            _drop_trailing_subheadings(found[-1])
            title, quote = numbered.group(3), numbered.group(2)
            # Long headings wrap onto a second line of capitals.
            while not title.rstrip().endswith(".") and _is_capitals(body[index][1]):
                title = f"{title.strip()} {body[index][1]}"
                index += 1
            title = title.strip().rstrip(".").strip()
            if schedule:
                schedule_sections = expected
                key, label = f"sch1-{expected:02d}", f"First Schedule, section {expected}"
            else:
                articles = expected
                key, label = f"art-{expected:03d}", f"Article {expected}"
            found.append(Section(key, f"{label}: {title}", chapter, amended))
            found[-1].quoted = bool(quote)
            between_headings = False
        elif line.startswith(_IRREGULAR_SUBHEADINGS):
            _drop_trailing_subheadings(found[-1])
            while not _NUMBERED.fullmatch(_unmark(body[index][1])[0]):
                index += 1
        elif schedule == 2 and _OATH.fullmatch(line):
            oaths += 1
            found.append(Section(f"sch2-oath-{oaths:02d}", f"Second Schedule: {line}", chapter))
            between_headings = False
        elif between_headings and (_is_capitals(line) or _is_subheading(line)):
            continue
        elif line:
            found[-1].lines.append((page, line))
            found[-1].amended |= amended
            between_headings = False
    for section in found:
        if section.quoted:
            page, last = section.lines[-1]
            section.lines[-1] = (page, last.replace("”.", "."))
    return [s for s in found if s.lines]


def correct_headings(sections: list[Section], corrections: dict[str, str]) -> None:
    """Replace titles that the copy gets wrong, keeping the "Article N" label."""
    by_key = {section.key: section for section in sections}
    unknown = set(corrections) - set(by_key)
    if unknown:
        raise ValueError(f"heading corrections for unknown sections: {sorted(unknown)}")
    for key, title in corrections.items():
        label = by_key[key].heading.split(": ", 1)[0]
        by_key[key].heading = f"{label}: {title}"


def check_counts(sections: list[Section], expected: dict[str, int]) -> None:
    got = {
        "articles": sum(s.key.startswith("art-") for s in sections),
        "schedule_sections": sum(s.key.startswith("sch1-") for s in sections),
        "oaths": sum(s.key.startswith("sch2-") for s in sections),
    }
    wrong = {k: f"found {got[k]}, expected {n}" for k, n in expected.items() if got[k] != n}
    if wrong:
        raise ValueError(f"document structure does not match the manifest: {wrong}")
