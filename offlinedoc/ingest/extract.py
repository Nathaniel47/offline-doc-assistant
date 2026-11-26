"""Pull the text of each page out of a PDF."""

from pathlib import Path

from pypdf import PdfReader


def extract_pages(path: Path) -> list[str]:
    return [page.extract_text() or "" for page in PdfReader(path).pages]
