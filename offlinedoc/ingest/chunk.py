"""Split cleaned pages into sections and then into chunks of about the target size.

Token counts here are estimates from word and punctuation counts. Step 4 checks them against the
embedder's own tokenizer.
"""

import re
from dataclasses import asdict, dataclass

MAX_HEADING_WORDS = 10
MIN_SECTION_TOKENS = 120


def estimate_tokens(text: str) -> int:
    return round(len(re.findall(r"\w+|[^\w\s]", text)) * 1.1)


def is_heading(line: str, previous: str) -> bool:
    """A short capitalised line, without closing punctuation, that starts a new thought."""
    words = line.split()
    if not words or len(words) > MAX_HEADING_WORDS or len(line) > 80:
        return False
    if not line[0].isupper() or line[-1] in ".,;:-)" or not re.search(r"[A-Za-z]{3}", line):
        return False
    if sum(c.isdigit() for c in line) > len(line) * 0.2:
        return False
    return previous == "" or previous[-1] in ".?!:"


@dataclass
class Section:
    heading: str
    lines: list[tuple[int, str]]  # (page number, text)

    @property
    def tokens(self) -> int:
        return estimate_tokens(" ".join(text for _, text in self.lines))


def sections(pages: list[tuple[int, str]]) -> list[Section]:
    """Group lines under headings. Very short sections are merged into the one before."""
    found: list[Section] = [Section("", [])]
    previous = ""
    for number, text in pages:
        for line in text.split("\n"):
            if not line:
                continue
            if is_heading(line, previous):
                found.append(Section(line, []))
            else:
                found[-1].lines.append((number, line))
            previous = line
    merged: list[Section] = []
    for section in found:
        if not section.lines:
            continue
        if merged and section.tokens < MIN_SECTION_TOKENS:
            first_page = section.lines[0][0]
            title = [(first_page, section.heading)] if section.heading else []
            merged[-1].lines.extend(title + section.lines)
        else:
            merged.append(section)
    return merged


def _sentences(section: Section) -> list[tuple[int, str]]:
    """Sentences with the page each one starts on."""
    text, marks = "", []
    for page, line in section.lines:
        marks.append((len(text), page))
        text += line + " "
    result = []
    for match in re.finditer(r"\S.*?(?:[.?!](?=\s+[A-Z0-9£$•\"'(])|$)", text.strip()):
        page = [p for start, p in marks if start <= match.start()][-1]
        result.append((page, match.group().strip()))
    return result


def _split_long(page: int, sentence: str, limit: int) -> list[tuple[int, str]]:
    if estimate_tokens(sentence) <= limit:
        return [(page, sentence)]
    words = sentence.split()
    middle = len(words) // 2
    if not middle:
        return [(page, sentence)]
    return _split_long(page, " ".join(words[:middle]), limit) + _split_long(
        page, " ".join(words[middle:]), limit
    )


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    section_id: str
    heading: str
    page_start: int
    page_end: int
    tokens: int
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


def chunk_document(
    doc_id: str, pages: list[tuple[int, str]], target: int, overlap: int
) -> list[Chunk]:
    """Chunk page by page text. A chunk never crosses a section, so a split never leaks."""
    chunks: list[Chunk] = []
    for section_index, section in enumerate(sections(pages)):
        section_id = f"{doc_id}:s{section_index:03d}"
        units = [u for s in _sentences(section) for u in _split_long(*s, target)]
        start = 0
        while start < len(units):
            end, size = start, 0
            while end < len(units):
                cost = estimate_tokens(units[end][1])
                if end > start and size + cost > target:
                    break
                size, end = size + cost, end + 1
            text = " ".join(sentence for _, sentence in units[start:end])
            chunks.append(
                Chunk(
                    f"{doc_id}:c{len(chunks):04d}",
                    doc_id,
                    section_id,
                    section.heading,
                    units[start][0],
                    units[end - 1][0],
                    estimate_tokens(text),
                    text,
                )
            )
            if end >= len(units):
                break
            back, carried = end, 0
            while back - 1 > start:
                carried += estimate_tokens(units[back - 1][1])
                if carried > overlap:
                    break
                back -= 1
            start = back
    return chunks
