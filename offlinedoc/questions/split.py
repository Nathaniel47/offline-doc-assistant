"""Split document sections into dev and test, then fill the question set from accepted items.

python -m offlinedoc.questions.split sections   # after ingest
python -m offlinedoc.questions.split questions  # after review
"""

import argparse
import json
import random
from collections import Counter, defaultdict

from offlinedoc import config, jsonl, meta

DEV_SHARE = 0.25
SIZES = {"dev": 60, "test": 180}
UNANSWERABLE_SHARE = 0.2


def split_sections(chunks: list[dict], seed: int, dev_share: float = DEV_SHARE) -> dict[str, str]:
    """Assign whole sections, document by document, until dev holds its share of the chunks."""
    sizes: dict[str, Counter] = defaultdict(Counter)
    for chunk in chunks:
        sizes[chunk["doc_id"]][chunk["section_id"]] += 1
    rng = random.Random(seed)
    result = {}
    for doc in sorted(sizes):
        order = sorted(sizes[doc])
        rng.shuffle(order)
        goal, used = dev_share * sum(sizes[doc].values()), 0
        for section in order:
            size = sizes[doc][section]
            # Take the section only if that leaves dev closer to its goal.
            take = abs(used + size - goal) < abs(used - goal)
            result[section] = "dev" if take else "test"
            used += size if take else 0
    return dict(sorted(result.items()))


def select(accepted: list[dict], sections: dict[str, str], seed: int) -> tuple[list[dict], dict]:
    """Return the question set and how many items each split and kind is still short of."""
    rng = random.Random(seed)
    chosen, short = [], {}
    for split, size in SIZES.items():
        unanswerable = round(size * UNANSWERABLE_SHARE)
        for kind, wanted in (("answerable", size - unanswerable), ("unanswerable", unanswerable)):
            pool = sorted(
                (
                    i
                    for i in accepted
                    if sections[i["section_id"]] == split
                    and (i["type"] == "unanswerable") == (kind == "unanswerable")
                ),
                key=lambda i: i["id"],
            )
            rng.shuffle(pool)
            chosen += [{**item, "split": split} for item in pool[:wanted]]
            if len(pool) < wanted:
                short[f"{split} {kind}"] = wanted - len(pool)
    return sorted(chosen, key=lambda i: i["id"]), short


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["sections", "questions"])
    args = parser.parse_args(argv)
    config.load_env()
    seed = config.Config().seed
    splits_path = config.data_dir() / "splits.json"
    chunks = jsonl.read(config.data_dir() / "interim" / "chunks.jsonl")
    if args.action == "sections":
        sections = split_sections(chunks, seed)
        splits_path.write_text(
            json.dumps({"seed": seed, "dev_share": DEV_SHARE, "sections": sections}, indent=1)
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"{len(sections)} sections: {dict(Counter(sections.values()))}")
        return 0
    sections = json.loads(splits_path.read_text(encoding="utf-8"))["sections"]
    if set(sections) != {c["section_id"] for c in chunks}:
        print("splits.json does not match the current chunks")
        return 1
    folder = config.data_dir() / "questions"
    accepted = [r for r in jsonl.read(folder / "reviewed.jsonl") if r["decision"] == "accept"]
    items, short = select(accepted, sections, seed)
    jsonl.write(folder / "questions.jsonl", items)
    meta.update_run_meta("question_split", seed=seed, items=len(items), short=short)
    print(f"{len(items)} questions; still needed: {short or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
