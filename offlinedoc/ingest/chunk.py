"""Cut each section of the document into chunks of about the target size.

Token counts here are estimates from word and punctuation counts. Step 4 checks them against the
embedder's own tokenizer.
"""

import re
from dataclasses import asdict, dataclass

from offlinedoc.ingest.articles import Section

# "(1)", "(a)", "(ii)" or a quoted definition, at the start of a line
_CLAUSE = re.compile(r"\((\d{1,2}|[a-z]{1,4})\) |“")
_CLAUSE_BEFORE = (";", ":", "—", ".", " or", " and")


def estimate_tokens(text: str) -> int:
    return round(len(re.findall(r"\w+|[^\w\s]", text)) * 1.1)


def _blocks(section: Section) -> list[list[tuple[int, str]]]:
    """Runs of lines that begin at a clause, so chunks can break between clauses.

    A wrapped line can also begin with "(2)", so the line before has to end like a clause.
    """
    blocks: list[list[tuple[int, str]]] = []
    previous = ""
    for page, line in section.lines:
        if not blocks or (_CLAUSE.match(line) and previous.endswith(_CLAUSE_BEFORE)):
            blocks.append([])
        blocks[-1].append((page, line))
        previous = line
    return blocks


def _sentences(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Sentences with the page each one starts on."""
    text, marks = "", []
    for page, line in lines:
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
    chapter: str
    amended: bool
    page_start: int
    page_end: int
    tokens: int
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


def chunk_document(doc_id: str, parts: list[Section], target: int, overlap: int) -> list[Chunk]:
    """A chunk never crosses a section, so each cites one article and splits cannot leak."""
    chunks: list[Chunk] = []
    for section in parts:
        units = [
            unit
            for block in _blocks(section)
            for sentence in _sentences(block)
            for unit in _split_long(*sentence, target)
        ]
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
                    f"{doc_id}:{section.key}",
                    section.heading,
                    section.chapter,
                    section.amended,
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
