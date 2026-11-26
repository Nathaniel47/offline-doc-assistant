"""Extract, clean and chunk every downloaded document into data/interim/."""

import argparse

from offlinedoc import config, jsonl, meta
from offlinedoc.ingest import chunk, clean, extract, manifest


def process(doc_id: str, raw_pages: list[str], settings: config.Config) -> tuple[list, list]:
    """Return (page records, chunk records) for one document."""
    cleaned = clean.clean_pages(raw_pages)
    pages = [
        {"doc_id": doc_id, "page": n, "excluded": clean.page_problem(text), "text": text}
        for n, text in enumerate(cleaned, start=1)
    ]
    usable = [(p["page"], p["text"]) for p in pages if not p["excluded"]]
    chunks = chunk.chunk_document(
        doc_id, usable, settings.chunk_tokens, settings.chunk_overlap_tokens
    )
    return pages, [c.to_dict() for c in chunks]


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    config.load_env()
    settings = config.Config()
    all_pages, all_chunks, hashes = [], [], {}
    for document in manifest.load():
        path = manifest.raw_path(document)
        if not path.exists():
            print(f"missing {path}; run python -m offlinedoc.ingest.download")
            return 1
        digest = meta.sha256_file(path)
        if digest != document["sha256"]:
            print(f"{document['id']}: file does not match the manifest SHA-256")
            return 1
        hashes[document["id"]] = digest
        pages, chunks = process(document["id"], extract.extract_pages(path), settings)
        all_pages += pages
        all_chunks += chunks
        print(f"{document['id']}: {len(pages)} pages, {len(chunks)} chunks")
    interim = config.data_dir() / "interim"
    jsonl.write(interim / "pages.jsonl", all_pages)
    jsonl.write(interim / "chunks.jsonl", all_chunks)
    meta.update_run_meta(
        "ingest",
        chunk_tokens=settings.chunk_tokens,
        chunk_overlap_tokens=settings.chunk_overlap_tokens,
        documents=hashes,
        pages=len(all_pages),
        chunks=len(all_chunks),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
