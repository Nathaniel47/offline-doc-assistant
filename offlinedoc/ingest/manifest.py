"""The list of public documents: where each comes from and on what terms."""

import json
from pathlib import Path

from offlinedoc import config

REQUIRED = (
    "id",
    "title",
    "publisher",
    "url",
    "licence",
    "licence_url",
    "attribution",
    "bytes",
    "structure",
)


def path() -> Path:
    return config.data_dir() / "manifest.json"


def load(source: Path | None = None) -> list[dict]:
    documents = json.loads((source or path()).read_text(encoding="utf-8"))["documents"]
    for document in documents:
        missing = [key for key in REQUIRED if not document.get(key)]
        if missing:
            raise ValueError(f"{document.get('id', '?')}: missing {missing}")
    ids = [document["id"] for document in documents]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate document ids")
    return documents


def raw_path(document: dict) -> Path:
    return config.data_dir() / "raw" / f"{document['id']}.pdf"
