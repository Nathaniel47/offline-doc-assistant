"""Review drafted questions one at a time. Progress is saved after every decision.

python -m offlinedoc.questions.review
"""

import argparse
import json
import random
from collections.abc import Callable
from pathlib import Path

from offlinedoc import config, jsonl
from offlinedoc.textnorm import words

NEIGHBOURS = 3
EDITABLE = ("question", "reference_answer", "key_facts", "type")
_STOP = set(
    "a an and are at be by do does for from how i if in is it my of on or should "
    "the to under what when which who with must can".split()
)


def closest_chunks(question: str, chunks: list[dict], count: int = NEIGHBOURS) -> list[dict]:
    """Chunks sharing the most content words, to help check that nothing answers a question."""
    wanted = set(words(question)) - _STOP
    return sorted(chunks, key=lambda c: (-len(wanted & set(words(c["text"]))), c["chunk_id"]))[
        :count
    ]


def show(item: dict, chunks: list[dict]) -> str:
    lines = [f"[{item['type']}] {item['question']}"]
    if item["type"] == "unanswerable":
        lines.append("Reject if any of these, or anything else you know of, answers it:")
        for chunk in closest_chunks(item["question"], chunks):
            lines.append(f"\n--- {chunk['chunk_id']} p.{chunk['page_start']}\n{chunk['text']}")
    else:
        source = next(c for c in chunks if c["chunk_id"] == item["chunk_id"])
        lines += [
            f"Answer:    {item['reference_answer']}",
            f"Key facts: {json.dumps(item['key_facts'], ensure_ascii=False)}",
            f"Quote:     {item['evidence']['quote']}",
            f"\n--- {source['chunk_id']} p.{source['page_start']}\n{source['text']}",
        ]
    return "\n".join(lines)


def edit(item: dict, ask: Callable[[str], str], tell: Callable[[str], None]) -> dict:
    updated = dict(item)
    for field in EDITABLE:
        reply = ask(f"{field} (Enter keeps it): ").strip()
        if not reply:
            continue
        if field == "key_facts":
            try:
                updated[field] = json.loads(reply)
            except json.JSONDecodeError:
                tell('Not valid JSON, kept as before. Example: [["10 days", "ten days"]]')
        else:
            updated[field] = reply
    return updated


def review(
    drafts: list[dict],
    chunks: list[dict],
    target: Path,
    seed: int,
    ask: Callable[[str], str] = input,
    tell: Callable[[str], None] = print,
) -> None:
    """Show unreviewed drafts in a shuffled order, so a partial review still covers everything."""
    done = jsonl.read(target) if target.exists() else []
    seen = {row["id"] for row in done}
    order = list(drafts)
    random.Random(seed).shuffle(order)
    for item in (i for i in order if i["id"] not in seen):
        accepted = sum(row["decision"] == "accept" for row in done)
        tell(f"\n=== {len(done) + 1}/{len(drafts)}, {accepted} accepted ===")
        while True:
            tell(show(item, chunks))
            choice = ask("[a]ccept  [r]eject  [e]dit  [q]uit: ").strip().lower()
            if choice == "e":
                item = {**edit(item, ask, tell), "edited": True}
            elif choice in ("a", "r", "q"):
                break
        if choice == "q":
            return
        done.append({**item, "decision": "accept" if choice == "a" else "reject"})
        jsonl.write(target, done)


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    config.load_env()
    folder = config.data_dir() / "questions"
    review(
        jsonl.read(folder / "drafts.jsonl"),
        jsonl.read(config.data_dir() / "interim" / "chunks.jsonl"),
        folder / "reviewed.jsonl",
        config.Config().seed,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
