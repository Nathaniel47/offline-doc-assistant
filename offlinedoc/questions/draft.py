"""Write prompts for the drafting model, and turn its replies into question items.

python -m offlinedoc.questions.draft prompts   # then run notebooks/draft_questions.ipynb
python -m offlinedoc.questions.draft filter
python -m offlinedoc.questions.draft prompts2  # redraft answerable chunks that round 1 lost
python -m offlinedoc.questions.draft prompts3  # and those that rounds 1 and 2 lost
python -m offlinedoc.questions.draft prompts4  # and those that rounds 1 to 3 lost
"""

import argparse
import json
from collections import Counter

from offlinedoc import config, jsonl, meta
from offlinedoc.questions import filters, sample

ANSWERABLE_DRAFTS = 320
UNANSWERABLE_DRAFTS = 90

_RULES = """- The question must make sense on its own to someone who has not seen the passage.
  Name the subject. Never write "the passage", "this text", "the document" or "above".
- Do not mention article, clause or section numbers in the question.
- Do not copy a whole sentence from the passage into the question.
- Reply with one JSON object and nothing else."""

ANSWERABLE = (
    """Write one question that a member of the public might ask, answered by the passage below.

Passage (from "{title}", under the heading "{heading}"):
\"\"\"{text}\"\"\"

Rules:
- The passage must give exactly one correct answer.
"""
    + _RULES
    + """

JSON fields:
- "type": "fact" (one number, name, date or short phrase), "list" (2 to 4 items) or "yes_no"
- "question"
- "answer": short, one sentence at most
- "key_facts": a list of groups. A correct answer must contain one wording from EVERY group.
  Each group is a list of acceptable short wordings, each copied from the passage.
  For "yes_no", the first group is ["yes"] or ["no"].
- "quote": the sentence or two from the passage, copied exactly, that proves the answer"""
)

UNANSWERABLE = (
    """Write one question on the same topic as the passage below that the passage does NOT answer.
It should sound like something the document might cover, but the answer must not be in it.

Passage (from "{title}", under the heading "{heading}"):
\"\"\"{text}\"\"\"

Rules:
- Ask for a specific fact, not an opinion.
"""
    + _RULES
    + """

JSON fields:
- "type": "unanswerable"
- "question\""""
)

ROUND2_PREFIX = "answerable-r2"

# Written after reading round-1 failures: generic "what is the subject of the passage" questions,
# quotes that were paraphrased, and key facts that were not in the quote.
ANSWERABLE_V2 = (
    """Write one question that a member of the public might ask, answered by the passage below.

Passage (from "{title}", under the heading "{heading}"):
\"\"\"{text}\"\"\"

Steps:
1. Pick ONE sentence in the passage that states a specific fact: a number, time limit, name,
   body, power, duty or right. Copy it exactly as "quote".
2. Write a question that this sentence answers, then the short answer.
3. List key_facts: short wordings copied from the quote.

Rules:
- The passage must give exactly one correct answer.
- The question must name the specific subject, such as the office, body or person concerned.
  Never ask what "the subject" is or what the passage is about.
"""
    + _RULES
    + """
- "quote" is one or two sentences, under 60 words, copied character for character. Do not
  shorten it or use "...".
- Every wording in "key_facts" must appear in the quote.
- If the passage has no such sentence, reply {{"type": "none"}}.

JSON fields, in this order:
- "type": "fact" (one number, name, date or short phrase), "list" (2 to 4 items) or "yes_no"
- "quote"
- "question"
- "answer": short, one sentence at most
- "key_facts": a list of groups. A correct answer must contain one wording from EVERY group.
  Each group is a list of acceptable short wordings. For "yes_no", the first group is
  ["yes"] or ["no"].

Example, from a different document. Passage: "A harbour pilot must hold a licence. The Board
shall renew a licence every 2 years on payment of the fee." Reply:
{{"type": "fact", "quote": "The Board shall renew a licence every 2 years on payment of the fee.",
"question": "How often must the Harbour Board renew a pilot's licence?",
"answer": "Every 2 years.", "key_facts": [["every 2 years"]]}}"""
)

ROUND3_PREFIX = "answerable-r3"

# Round 2 left 232 drafts whose key facts repeated words from the question; the model listed
# every phrase of the quote. Round 3 says key facts are the answer's wording only.
ANSWERABLE_V3 = ANSWERABLE_V2.replace(
    "3. List key_facts: short wordings copied from the quote.",
    "3. List key_facts: ONLY the wording that answers the question, copied from the quote.\n"
    "   Never include words that appear in your question.",
).replace(
    '- Every wording in "key_facts" must appear in the quote.',
    '- Every wording in "key_facts" must appear in the quote and must NOT appear in the question.\n'
    "  For a question about a number, name or date, the key fact is just that number, name or"
    " date.",
)
assert ANSWERABLE_V3 != ANSWERABLE_V2

ROUND4_PREFIX = "answerable-r4"

# Round 3 still lost 243 of 290 chunks, mostly because the question restated the quote and so
# contained its own key facts. Round 4 picks the answer span first and writes the question after.
ANSWERABLE_V4 = (
    """Write one question that a member of the public might ask, answered by the passage below.

Passage (from "{title}", under the heading "{heading}"):
\"\"\"{text}\"\"\"

Steps:
1. Pick ONE sentence in the passage that states a specific fact. Copy it exactly as "quote".
2. Choose the answer: a short span of that sentence, such as a number, time limit, name, body,
   power or duty. This span is the only key_facts group.
3. Write a question whose answer is that span. Build it from a question word and the topic.
   The question must NOT contain the answer span, and must not copy 4 or more words in a row
   from the quote.

Rules:
- The passage must give exactly one correct answer.
- The question must name the specific subject, such as the office, body or person concerned.
  Never ask what "the subject" is or what the passage is about.
"""
    + _RULES
    + """
- "quote" is one or two sentences, under 60 words, copied character for character. Do not
  shorten it or use "...".
- The key_facts wording must appear in the quote and must NOT appear in the question.
- If the passage has no such sentence, reply {{"type": "none"}}.

JSON fields, in this order:
- "type": "fact" (one number, name, date or short phrase), "list" (2 to 4 items) or "yes_no"
- "quote"
- "answer": short, one sentence at most
- "key_facts": a list of groups. A correct answer must contain one wording from EVERY group.
  Each group is a list of acceptable short wordings. For "yes_no", the first group is
  ["yes"] or ["no"].
- "question"

Example, from a different document. Passage: "A harbour pilot must hold a licence. The Board
shall renew a licence every 2 years on payment of the fee." Reply:
{{"type": "fact", "quote": "The Board shall renew a licence every 2 years on payment of the fee.",
"answer": "Every 2 years.", "key_facts": [["every 2 years"]],
"question": "How often must the Harbour Board renew a pilot's licence?"}}"""
)


def build_prompts(
    chunks: list[dict], titles: dict[str, str], seed: int, skip: frozenset[str] = frozenset()
) -> list[dict]:
    """`skip` holds section ids with faulty source text; they stay searchable but unasked."""
    chunks = [c for c in chunks if c["section_id"] not in skip]
    rows = []
    for kind, template, total, offset in (
        ("answerable", ANSWERABLE, ANSWERABLE_DRAFTS, 0),
        ("unanswerable", UNANSWERABLE, UNANSWERABLE_DRAFTS, 1),
    ):
        for chunk in sample.pick(chunks, total, seed + offset):
            rows.append(
                {
                    "prompt_id": f"{kind}:{chunk['chunk_id']}",
                    "chunk_id": chunk["chunk_id"],
                    "kind": kind,
                    "prompt": template.format(
                        title=titles[chunk["doc_id"]],
                        heading=chunk["heading"],
                        text=chunk["text"],
                    ),
                }
            )
    return rows


def build_round2(
    chunks: list[dict],
    titles: dict[str, str],
    lost: frozenset[str],
    skip: frozenset[str] = frozenset(),
    prefix: str = ROUND2_PREFIX,
    template: str | None = None,
) -> list[dict]:
    """Prompts for every eligible chunk in `lost` (chunks with no kept answerable question)."""
    template = template or ANSWERABLE_V2
    return [
        {
            "prompt_id": f"{prefix}:{c['chunk_id']}",
            "chunk_id": c["chunk_id"],
            "kind": "answerable",
            "prompt": template.format(
                title=titles[c["doc_id"]], heading=c["heading"], text=c["text"]
            ),
        }
        for c in sorted(chunks, key=lambda c: c["chunk_id"])
        if c["chunk_id"] in lost
        and c["section_id"] not in skip
        and c["tokens"] >= sample.MIN_TOKENS
    ]


def parse_reply(text: str) -> dict | None:
    """The first JSON object in a reply, ignoring any chatter or code fences around it."""
    decoder = json.JSONDecoder()
    start = text.find("{")
    while start != -1:
        try:
            value, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
            continue
        return value if isinstance(value, dict) else None
    return None


def to_item(row: dict, chunk: dict) -> dict | None:
    reply = parse_reply(row["output"])
    if reply is None:
        return None
    answerable = row["kind"] == "answerable"
    quote = reply.get("quote") if answerable else None
    return {
        "id": row["prompt_id"],
        "type": reply.get("type") if answerable else "unanswerable",
        "question": reply.get("question"),
        "reference_answer": reply.get("answer") if answerable else None,
        "key_facts": reply.get("key_facts") if answerable else [],
        "evidence": {
            "doc_id": chunk["doc_id"],
            "heading": chunk["heading"],
            "page": chunk["page_start"],
            "quote": quote,
        }
        if answerable
        else None,
        "chunk_id": chunk["chunk_id"],
        "section_id": chunk["section_id"],
        "drafted_by": {key: row.get(key) for key in ("model", "revision", "settings")},
    }


def filter_drafts(rows: list[dict], chunks: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (kept items, rejects with reasons)."""
    by_id = {c["chunk_id"]: c for c in chunks}
    kept, rejected = [], []
    for row in rows:
        item = to_item(row, by_id[row["chunk_id"]])
        reasons = ["no JSON object"] if item is None else filters.problems(item, chunks)
        if not reasons and filters.is_near_duplicate(item, kept):
            reasons = ["near-duplicate question"]
        if reasons:
            rejected.append({"id": row["prompt_id"], "reasons": reasons, "item": item})
        else:
            kept.append(item)
    return kept, rejected


def drafting_runs(rows: list[dict]) -> list[dict]:
    """Each distinct model and settings behind the drafts, with its row count."""
    counts = Counter(
        json.dumps({k: row.get(k) for k in ("model", "revision", "settings")}, sort_keys=True)
        for row in rows
    )
    return [json.loads(key) | {"rows": count} for key, count in sorted(counts.items())]


def _write_round2(interim, chunks, titles, skip) -> int:
    """Add round-2 prompts to prompts.jsonl. Round-1 rows and their ids are left as they were."""
    first = [
        r
        for r in jsonl.read(interim / "prompts.jsonl")
        if not r["prompt_id"].startswith(ROUND2_PREFIX)
    ]
    drafts = [
        r
        for r in jsonl.read(interim / "drafts_raw.jsonl")
        if not r["prompt_id"].startswith(ROUND2_PREFIX)
    ]
    kept, _ = filter_drafts(drafts, chunks)
    won = {k["chunk_id"] for k in kept if k["type"] != "unanswerable"}
    lost = frozenset(c["chunk_id"] for c in chunks) - won
    extra = build_round2(chunks, titles, lost, skip)
    jsonl.write(interim / "prompts.jsonl", first + extra)
    # Same file name in its own folder, for a runtime that has no round-1 drafts to resume from.
    jsonl.write(interim / "round2" / "prompts.jsonl", extra)
    print(f"{len(first)} round-1 prompts kept, {len(extra)} round-2 prompts added")
    return 0


def _write_later_round(interim, chunks, titles, skip, prefix, template, folder) -> int:
    """Add prompts for chunks that the earlier rounds left without a kept answerable question."""
    earlier = [
        r for r in jsonl.read(interim / "prompts.jsonl") if not r["prompt_id"].startswith(prefix)
    ]
    drafts = [
        r for r in jsonl.read(interim / "drafts_raw.jsonl") if not r["prompt_id"].startswith(prefix)
    ]
    kept, _ = filter_drafts(drafts, chunks)
    won = {k["chunk_id"] for k in kept if k["type"] != "unanswerable"}
    lost = frozenset(c["chunk_id"] for c in chunks) - won
    extra = build_round2(chunks, titles, lost, skip, prefix, template)
    jsonl.write(interim / "prompts.jsonl", earlier + extra)
    jsonl.write(interim / folder / "prompts.jsonl", extra)
    print(f"{len(earlier)} earlier prompts kept, {len(extra)} {folder} prompts added")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prompts", "prompts2", "prompts3", "prompts4", "filter"])
    args = parser.parse_args(argv)
    config.load_env()
    interim = config.data_dir() / "interim"
    chunks = jsonl.read(interim / "chunks.jsonl")
    if args.action in ("prompts", "prompts2", "prompts3", "prompts4"):
        from offlinedoc.ingest import manifest

        documents = manifest.load()
        titles = {d["id"]: d["title"] for d in documents}
        skip = frozenset(f"{d['id']}:{key}" for d in documents for key in d.get("no_drafting", {}))
        unknown = skip - {c["section_id"] for c in chunks}
        if unknown:
            print(f"no_drafting names unknown sections: {sorted(unknown)}")
            return 1
        if args.action == "prompts2":
            return _write_round2(interim, chunks, titles, skip)
        if args.action == "prompts3":
            return _write_later_round(
                interim, chunks, titles, skip, ROUND3_PREFIX, ANSWERABLE_V3, "round3"
            )
        if args.action == "prompts4":
            return _write_later_round(
                interim, chunks, titles, skip, ROUND4_PREFIX, ANSWERABLE_V4, "round4"
            )
        rows = build_prompts(chunks, titles, config.Config().seed, skip)
        jsonl.write(interim / "prompts.jsonl", rows)
        print(f"{len(rows)} prompts: {dict(Counter(r['kind'] for r in rows))}")
        return 0
    drafts = jsonl.read(interim / "drafts_raw.jsonl")
    kept, rejected = filter_drafts(drafts, chunks)
    folder = config.data_dir() / "questions"
    jsonl.write(folder / "drafts.jsonl", kept)
    jsonl.write(interim / "rejected.jsonl", rejected)
    reasons = Counter(reason for r in rejected for reason in r["reasons"])
    meta.update_run_meta(
        "question_filter",
        kept=len(kept),
        rejected=len(rejected),
        reasons=dict(reasons),
        drafting=drafting_runs(drafts),
    )
    print(f"kept {len(kept)}, rejected {len(rejected)}: {dict(reasons)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
