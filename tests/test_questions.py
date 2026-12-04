import json

from offlinedoc.config import ROOT
from offlinedoc.ingest import report
from offlinedoc.questions import draft, filters, review, sample, split
from offlinedoc.textnorm import contains_phrase, normalise

TEXT = (
    "Employers must report a specified injury within 10 days of the accident. "
    "They must also keep a record of the report for at least 3 years. "
    "The fee threshold is 1,000 pounds."
)


def chunk(number=0, doc="d", section=0, text=TEXT, tokens=200):
    return {
        "chunk_id": f"{doc}:c{number:04d}",
        "doc_id": doc,
        "section_id": f"{doc}:s{section:03d}",
        "heading": "Reporting",
        "page_start": 1,
        "page_end": 1,
        "tokens": tokens,
        "text": text,
    }


def reply(**changes):
    body = {
        "type": "fact",
        "question": "How long does an employer have to report a specified injury?",
        "answer": "10 days",
        "key_facts": [["10 days", "ten days"]],
        "quote": "Employers must report a specified injury within 10 days of the accident.",
    }
    return body | changes


def row(body, kind="answerable", number=0):
    return {
        "prompt_id": f"{kind}:d:c{number:04d}",
        "chunk_id": "d:c0000",
        "kind": kind,
        "output": f"Sure!\n```json\n{json.dumps(body)}\n```",
        "model": "m",
        "revision": "r",
    }


def reasons(**changes):
    kept, rejected = draft.filter_drafts([row(reply(**changes))], [chunk()])
    return [] if kept else rejected[0]["reasons"]


def test_normalise_and_whole_word_match():
    assert normalise("\u201cA  1,000\u201d") == '"a 1000"'
    assert contains_phrase(TEXT, "1000 pounds")
    assert not contains_phrase("within 15 days", "5 days")
    assert not contains_phrase("a rate of 3.5 percent", "3")


def test_good_draft_is_kept():
    assert reasons() == []


def test_bad_drafts_are_rejected_with_a_reason():
    assert "quote is not in the source" in reasons(quote="Employers have 10 days to report it.")
    assert "key fact not in the quote" in reasons(key_facts=[["15 days"]])
    assert "question refers to the source text" in reasons(
        question="According to the passage, how long is allowed for reporting?"
    )
    for wording in ("article 19", "this clause"):
        assert "question names an article or clause" in reasons(
            question=f"What time limit does {wording} set for reporting an injury?"
        )
    assert "question gives away a key fact" in reasons(
        question="Must an employer report a specified injury within 10 days?"
    )
    assert "question copies the source wording" in reasons(
        question="Why is it that they must also keep a record of the report?"
    )
    assert "list item with fewer than two groups" in reasons(type="list")
    assert "key facts malformed" in reasons(key_facts=["10 days"])


def test_yes_no_does_not_need_yes_in_the_quote():
    assert (
        reasons(
            type="yes_no",
            question="Does an employer need to keep any record after reporting an injury?",
            key_facts=[["yes"]],
            quote="They must also keep a record of the report for at least 3 years.",
        )
        == []
    )


def test_quote_found_in_two_sections_is_rejected():
    kept, rejected = draft.filter_drafts([row(reply())], [chunk(), chunk(1, section=1)])
    assert not kept
    assert "quote appears in more than one section" in rejected[0]["reasons"]


def test_unreadable_reply_and_duplicates_are_rejected():
    bad = row(reply()) | {"output": "I cannot help {oops"}
    kept, rejected = draft.filter_drafts([row(reply()), row(reply(), number=1), bad], [chunk()])
    assert len(kept) == 1
    assert [r["reasons"] for r in rejected] == [["near-duplicate question"], ["no JSON object"]]


def test_unanswerable_items_carry_no_answer():
    body = {"type": "unanswerable", "question": "What is the fine for reporting an injury late?"}
    kept, _ = draft.filter_drafts([row(body, "unanswerable")], [chunk()])
    assert kept[0]["reference_answer"] is None and kept[0]["evidence"] is None


def test_review_saves_each_decision_and_resumes(tmp_path):
    drafts = [filters_item(i) for i in range(3)]
    target = tmp_path / "reviewed.jsonl"
    answers = iter(["a", "q"])
    review.review(drafts, [chunk()], target, 42, ask=lambda _: next(answers), tell=lambda _: None)
    assert len(target.read_text("utf-8").splitlines()) == 1
    answers = iter(["e", "A better question about injury reports?", "", "not json", "", "r", "a"])
    notes = []
    review.review(drafts, [chunk()], target, 42, ask=lambda _: next(answers), tell=notes.append)
    saved = [json.loads(line) for line in target.read_text("utf-8").splitlines()]
    assert [s["decision"] for s in saved] == ["accept", "reject", "accept"]
    assert saved[1]["edited"] and saved[1]["key_facts"] == [["10 days", "ten days"]]
    assert any("Not valid JSON" in note for note in notes)


def filters_item(number):
    return draft.to_item(row(reply(), number=number), chunk())


def test_closest_chunks_ranks_by_shared_words():
    chunks = [chunk(0, text="Ladders must be inspected."), chunk(1, text=TEXT)]
    assert review.closest_chunks("When must an injury be reported by employers?", chunks, 1) == [
        chunks[1]
    ]


def many_chunks():
    return [
        chunk(i, doc, i // 2) for doc, count in (("big", 400), ("small", 10)) for i in range(count)
    ]


def test_sampling_is_repeatable_and_limits_the_long_document():
    chosen = sample.pick(many_chunks(), 60, seed=42)
    assert chosen == sample.pick(many_chunks(), 60, seed=42)
    assert chosen != sample.pick(many_chunks(), 60, seed=7)
    small = sum(c["doc_id"] == "small" for c in chosen)
    assert len(chosen) == 60 and 5 <= small <= 10


def test_sampling_never_asks_for_more_than_exists():
    assert sample.quotas({"a": 3, "b": 50}, 100) == {"a": 3, "b": 50}


def test_section_split_is_repeatable_and_near_its_share():
    chunks = many_chunks()
    sections = split.split_sections(chunks, seed=42)
    assert sections == split.split_sections(chunks, seed=42)
    for doc in ("big", "small"):
        mine = [sections[c["section_id"]] for c in chunks if c["doc_id"] == doc]
        assert 0.15 <= mine.count("dev") / len(mine) <= 0.35


def test_question_selection_keeps_splits_apart_and_reports_shortfalls():
    sections = {f"s{i}": "dev" if i % 4 == 0 else "test" for i in range(400)}
    accepted = [
        {"id": f"q{i:03d}", "section_id": f"s{i}", "type": "unanswerable" if i % 5 == 0 else "fact"}
        for i in range(400)
    ]
    items, short = split.select(accepted, sections, seed=42)
    assert all(sections[i["section_id"]] == i["split"] for i in items)
    assert sum(i["split"] == "test" for i in items) == 180
    assert sum(i["type"] == "unanswerable" for i in items if i["split"] == "test") <= 36
    assert short == {}
    assert split.select(accepted[:100], sections, seed=42)[1]["dev unanswerable"] == 7
    assert items == split.select(list(reversed(accepted)), sections, seed=42)[0]


def test_prompts_cover_both_kinds_and_quote_the_chunk():
    rows = draft.build_prompts([chunk()], {"d": "A guide"}, seed=42)
    assert [r["kind"] for r in rows] == ["answerable", "unanswerable"]
    assert all(TEXT in r["prompt"] and "A guide" in r["prompt"] for r in rows)
    assert all('under the heading "Reporting"' in r["prompt"] for r in rows)


def test_report_renders_without_questions():
    pages = [
        {"doc_id": "d", "page": 1, "excluded": None, "text": TEXT},
        {"doc_id": "d", "page": 2, "excluded": "too little text", "text": ""},
    ]
    text = report.build([{"id": "d"}], pages, [chunk()], {"d:s000": "test"}, None, 42)
    assert "| d | 2 | 1 | 1 | 1 | 200 | 200 |" in text
    assert "Not built yet" in text


def test_notebook_code_cells_compile():
    path = ROOT / "notebooks" / "draft_questions.ipynb"
    for cell in json.loads(path.read_text("utf-8"))["cells"]:
        if cell["cell_type"] == "code":
            lines = "".join(cell["source"]).splitlines()
            code = "\n".join(x for x in lines if not x.startswith(("%", "!")))
            compile(code, "cell", "exec")


def test_filter_rejects_unknown_type():
    assert filters.problems({"type": "essay", "question": "x"}, []) == ["unknown type"]


def test_faulty_sections_are_never_drafted_from():
    chunks = [chunk(0), chunk(1, section=1)]
    rows = draft.build_prompts(chunks, {"d": "A guide"}, seed=42, skip=frozenset({"d:s001"}))
    assert {r["chunk_id"] for r in rows} == {"d:c0000"}


def test_drafting_settings_are_recorded_per_distinct_run():
    row = {"model": "m", "revision": "r", "settings": {"quantization": "a"}}
    other = row | {"settings": {"quantization": "b"}}
    runs = draft.drafting_runs([row, row, other])
    assert [(r["settings"]["quantization"], r["rows"]) for r in runs] == [("a", 2), ("b", 1)]


def test_round_two_prompts_cover_only_lost_eligible_chunks():
    chunks = [chunk(0), chunk(1, section=1), chunk(2, section=2, tokens=10), chunk(3, section=3)]
    lost = frozenset({"d:c0000", "d:c0002", "d:c0003"})
    rows = draft.build_round2(chunks, {"d": "A guide"}, lost, skip=frozenset({"d:s003"}))
    assert [r["prompt_id"] for r in rows] == ["answerable-r2:d:c0000"]
    assert TEXT in rows[0]["prompt"] and '{"type": "none"}' in rows[0]["prompt"]


def test_round_three_prompt_limits_key_facts_to_the_answer():
    rows = draft.build_round2(
        [chunk(0)],
        {"d": "A guide"},
        frozenset({"d:c0000"}),
        prefix="answerable-r3",
        template=draft.ANSWERABLE_V3,
    )
    assert rows[0]["prompt_id"] == "answerable-r3:d:c0000"
    assert "must NOT appear in the question" in rows[0]["prompt"]
    assert "must NOT appear" not in draft.ANSWERABLE_V2


def test_round_four_prompt_picks_the_answer_span_before_the_question():
    rows = draft.build_round2(
        [chunk(0)],
        {"d": "A guide"},
        frozenset({"d:c0000"}),
        prefix=draft.ROUND4_PREFIX,
        template=draft.ANSWERABLE_V4,
    )
    prompt = rows[0]["prompt"]
    assert rows[0]["prompt_id"] == "answerable-r4:d:c0000"
    assert "must NOT contain the answer span" in prompt
    assert prompt.index('"key_facts"') < prompt.index('- "question"')
    assert "must NOT contain the answer span" not in draft.ANSWERABLE_V3
