import json

import pytest

from offlinedoc.config import Config
from offlinedoc.ingest import articles, chunk, clean, download, manifest, pipeline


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


SAMPLE = """Cover page
1. Contents entry
IN THE NAME OF THE ALMIGHTY GOD
We the People adopt this.
CHAPTER ONE
THE FIRST THING
1. SUPREMACY OF THE RULES.
(1) The rules are supreme and any other rule is void under clause
(2) of this article.
General
2. A VERY LONG HEADING THAT WRAPS ONTO THE
NEXT LINE.
(1) A person has a right.
Appointment, retirement and removal of Justices
of Superior Courts.
1[3. \u201cDUAL RULE.
(1) A person may hold two, or 2[three] of them\u201d.]
CHAPTER TWO
THE SECOND THING
The Last Group
4. LAST ARTICLE.
This is the last article.
FIRST SCHEDULE
TRANSITIONAL PROVISIONS
PART I
1. FIRST OFFICER.
The first officer continues.
SECOND SCHEDULE
FORMS OF OATH
THE OFFICIAL OATH
I will serve.
Made this 8th day of May.
A SIGNATURE
* This document has been amended.
1 As amended."""
EXPECTED = {"articles": 4, "schedule_sections": 1, "oaths": 1}


def _sample():
    return articles.parse([(1, SAMPLE)])


def test_articles_are_split_by_number_and_front_and_back_matter_dropped():
    sections = _sample()
    keys = ["preamble", "art-001", "art-002", "art-003", "art-004", "sch1-01", "sch2-oath-01"]
    assert [s.key for s in sections] == keys
    text = " ".join(line for s in sections for _, line in s.lines)
    for gone in ("Cover", "Contents", "CHAPTER", "General", "Justices", "Last Group", "amended"):
        assert gone not in text
    assert sections[-1].lines == [(1, "I will serve.")]
    assert sections[2].heading == "Article 2: A VERY LONG HEADING THAT WRAPS ONTO THE NEXT LINE"
    assert sections[4].chapter == "CHAPTER TWO"


def test_a_wrapped_clause_number_is_not_a_new_article():
    assert _sample()[1].lines[-1] == (1, "(2) of this article.")


def test_amendment_marks_are_removed_and_recorded():
    amended = _sample()[3]
    assert amended.heading == "Article 3: DUAL RULE"
    assert amended.lines == [(1, "(1) A person may hold two, or three of them.")]
    assert [s.key for s in _sample() if s.amended] == ["art-003"]


def test_structure_check_catches_a_missing_article():
    articles.check_counts(_sample(), EXPECTED)
    broken = articles.parse([(1, SAMPLE.replace("4. LAST ARTICLE.", "LAST ARTICLE"))])
    with pytest.raises(ValueError, match="articles"):
        articles.check_counts(broken, EXPECTED)


def _section(key, lines, page=1):
    return articles.Section(key, key, "c", lines=[(page, line) for line in lines])


def test_chunks_stay_inside_sections_and_keep_pages():
    first = [f"Rule {i} says that workers must be told about risk {i}." for i in range(30)]
    second = [f"Duty {i} means a record is kept for item {i}." for i in range(30)]
    parts = [_section("first", first), _section("second", second, page=2)]
    chunks = chunk.chunk_document("d", parts, target=100, overlap=30)
    assert len(chunks) > 2
    assert {c.section_id for c in chunks} == {"d:first", "d:second"}
    for c in chunks:
        assert c.tokens <= 110
        assert c.page_start == c.page_end == (1 if c.heading == "first" else 2)
        assert ("Duty" in c.text) == (c.heading == "second")
    text = " ".join(c.text for c in chunks)
    assert all(f"risk {i}." in text and f"item {i}." in text for i in range(30))


def test_long_articles_break_between_clauses():
    lines = [f"({i}) the officer shall keep register number {i} open to all;" for i in range(1, 30)]
    chunks = chunk.chunk_document("d", [_section("a", lines)], target=80, overlap=20)
    assert len(chunks) > 2
    assert all(c.text.startswith("(") and c.text.endswith(";") for c in chunks)


def test_neighbouring_chunks_overlap():
    body = [f"Sentence number {i} is here for the test." for i in range(40)]
    chunks = chunk.chunk_document("d", [_section("a", body)], target=80, overlap=25)
    last_sentence = chunks[0].text.split(". ")[-1]
    assert last_sentence in chunks[1].text


def test_one_very_long_sentence_is_still_cut():
    parts = [_section("a", ["word " * 900])]
    chunks = chunk.chunk_document("d", parts, target=200, overlap=20)
    assert len(chunks) >= 4
    assert max(c.tokens for c in chunks) <= 220


def test_pipeline_marks_unused_pages_and_is_repeatable():
    pages = ["Cover", SAMPLE]
    records, chunks = pipeline.process("d", pages, Config(), EXPECTED)
    assert [r["excluded"] for r in records] == ["outside the Constitution text", None]
    assert chunks == pipeline.process("d", pages, Config(), EXPECTED)[1]


def test_heading_corrections_keep_the_label_and_reject_unknown_sections():
    sections = _sample()
    articles.correct_headings(sections, {"art-004": "THE RIGHT TITLE"})
    assert sections[4].heading == "Article 4: THE RIGHT TITLE"
    with pytest.raises(ValueError, match="unknown"):
        articles.correct_headings(sections, {"art-900": "X"})
