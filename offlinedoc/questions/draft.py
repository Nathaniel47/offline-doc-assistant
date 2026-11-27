"""Write prompts for the drafting model, and turn its replies into question items.

python -m offlinedoc.questions.draft prompts   # then run notebooks/draft_questions.ipynb
python -m offlinedoc.questions.draft filter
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prompts", "filter"])
    args = parser.parse_args(argv)
    config.load_env()
    interim = config.data_dir() / "interim"
    chunks = jsonl.read(interim / "chunks.jsonl")
    if args.action == "prompts":
        from offlinedoc.ingest import manifest

        documents = manifest.load()
        titles = {d["id"]: d["title"] for d in documents}
        skip = frozenset(f"{d['id']}:{key}" for d in documents for key in d.get("no_drafting", {}))
        unknown = skip - {c["section_id"] for c in chunks}
        if unknown:
            print(f"no_drafting names unknown sections: {sorted(unknown)}")
            return 1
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
