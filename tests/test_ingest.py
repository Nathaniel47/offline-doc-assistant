import json

import pytest

from offlinedoc.config import Config
from offlinedoc.ingest import chunk, clean, download, manifest, pipeline

PROSE = "Employers must assess the risk to workers and then act on what they find. " * 6


def test_shipped_manifest_is_complete():
    documents = manifest.load(manifest.config.ROOT / "data" / "manifest.json")
    assert [d["id"] for d in documents] == ["gh-constitution"]
    assert all(d["url"].startswith("https://") for d in documents)


def test_manifest_rejects_missing_licence(tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"documents": [{"id": "x"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="licence"):
        manifest.load(path)


def _manifest(tmp_path, monkeypatch):
    monkeypatch.setenv("OFFLINEDOC_DATA_DIR", str(tmp_path))
    document = {key: "x" for key in manifest.REQUIRED} | {"id": "doc", "bytes": 8, "sha256": None}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"documents": [document]}), encoding="utf-8")
    return path


def test_download_pins_the_hash_and_skips_next_time(tmp_path, monkeypatch):
    path = _manifest(tmp_path, monkeypatch)
    assert download.run(path, get=lambda url: b"%PDF one") == ["doc"]
    assert len(manifest.load(path)[0]["sha256"]) == 64
    assert download.run(path, get=lambda url: pytest.fail("fetched again")) == []


def test_download_refuses_a_changed_file(tmp_path, monkeypatch):
    path = _manifest(tmp_path, monkeypatch)
    download.run(path, get=lambda url: b"%PDF one")
    (tmp_path / "raw" / "doc.pdf").unlink()
    with pytest.raises(ValueError, match="differs"):
        download.run(path, get=lambda url: b"%PDF two")
    assert not list((tmp_path / "raw").iterdir())


def test_download_refuses_a_web_page(tmp_path, monkeypatch):
    path = _manifest(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="not return a PDF"):
        download.run(path, get=lambda url: b"<html>")


def test_without_yes_nothing_is_fetched(monkeypatch, capsys):
    monkeypatch.setattr(download, "run", lambda *a, **k: pytest.fail("downloaded"))
    monkeypatch.setattr(download.config, "load_env", lambda: None)
    monkeypatch.delenv("OFFLINEDOC_DATA_DIR", raising=False)
    assert download.main([]) == 0
    assert "Nothing downloaded" in capsys.readouterr().out


def test_running_headers_and_page_numbers_are_removed():
    topics = ["ladders", "roofs", "kettles", "screens", "boxes"]
    pages = [
        f"Health and Safety Executive\nText about {t}.\nPage {n} of 5"
        for n, t in enumerate(topics, 1)
    ]
    assert clean.clean_pages(pages) == [f"Text about {t}." for t in topics]


def test_hyphenation_uses_the_document_vocabulary():
    words = {"assessment", "self-employed"}
    assert clean.join_hyphenated("assess-\nment", words) == "assessment"
    assert clean.join_hyphenated("self-\nemployed", words) == "self-employed"


def test_ligatures_are_folded():
    assert clean.normalise("o\ufb03ce   chair") == "office chair"


@pytest.mark.parametrize(
    "text, problem",
    [
        (PROSE, None),
        ("Short page", "too little text"),
        ("Rates " + "1,200 35% $40 " * 30, "mostly numbers (table)"),
        ("Chapter ........ 4 " * 20, "contents or index page"),
    ],
)
def test_page_problem(text, problem):
    assert clean.page_problem(text) == problem


def test_headings():
    assert chunk.is_heading("What employers must do", "It is the law.")
    assert not chunk.is_heading("What employers must do", "and this is")
    assert not chunk.is_heading("You should check the ladder before use.", "")


def test_chunks_stay_inside_sections_and_keep_pages():
    first = "\n".join(f"Rule {i} says that workers must be told about risk {i}." for i in range(30))
    second = "\n".join(f"Duty {i} means a record is kept for item {i}." for i in range(30))
    pages = [(1, f"First topic\n{first}"), (2, f"Second topic\n{second}")]
    chunks = chunk.chunk_document("d", pages, target=100, overlap=30)
    assert len(chunks) > 2
    assert {c.heading for c in chunks} == {"First topic", "Second topic"}
    for c in chunks:
        assert c.tokens <= 110
        assert c.page_start == c.page_end == (1 if c.heading == "First topic" else 2)
        assert ("Duty" in c.text) == (c.heading == "Second topic")
    text = " ".join(c.text for c in chunks)
    assert all(f"risk {i}." in text and f"item {i}." in text for i in range(30))


def test_neighbouring_chunks_overlap():
    body = "\n".join(f"Sentence number {i} is here for the test." for i in range(40))
    chunks = chunk.chunk_document("d", [(1, body)], target=80, overlap=25)
    last_sentence = chunks[0].text.split(". ")[-1]
    assert last_sentence in chunks[1].text


def test_one_very_long_sentence_is_still_cut():
    chunks = chunk.chunk_document("d", [(1, "word " * 900)], target=200, overlap=20)
    assert len(chunks) >= 4
    assert max(c.tokens for c in chunks) <= 220


def test_pipeline_skips_unusable_pages_and_is_repeatable():
    pages = [f"Topic\n{PROSE}", "Cover"]
    records, chunks = pipeline.process("d", pages, Config())
    assert [r["excluded"] for r in records] == [None, "too little text"]
    assert chunks == pipeline.process("d", pages, Config())[1]
