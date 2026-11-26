"""Choose which chunks to draft questions from, reproducibly."""

import math
import random
from collections import defaultdict

MIN_TOKENS = 40  # many articles are a single short clause


def quotas(sizes: dict[str, int], total: int) -> dict[str, int]:
    """Share drafts by the square root of document size, so one long document cannot dominate.

    No document gets more drafts than it has chunks; the surplus goes to the others.
    """
    result = dict.fromkeys(sizes, 0)
    total = min(total, sum(sizes.values()))
    while sum(result.values()) < total:
        open_docs = [d for d in sorted(sizes) if result[d] < sizes[d]]
        # Give the next draft to the document furthest below its weighted share.
        best = min(open_docs, key=lambda d: ((result[d] + 1) / math.sqrt(sizes[d]), d))
        result[best] += 1
    return result


def pick(chunks: list[dict], total: int, seed: int) -> list[dict]:
    """Pick chunks, taking one from every section of a document before a second from any."""
    rng = random.Random(seed)
    by_doc: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for chunk in chunks:
        if chunk["tokens"] >= MIN_TOKENS:
            by_doc[chunk["doc_id"]][chunk["section_id"]].append(chunk)
    sizes = {doc: sum(map(len, parts.values())) for doc, parts in by_doc.items()}
    chosen = []
    for doc, count in quotas(sizes, total).items():
        ranked = []
        for section_id in sorted(by_doc[doc]):
            group = list(by_doc[doc][section_id])
            rng.shuffle(group)
            ranked += [(rank, rng.random(), chunk) for rank, chunk in enumerate(group)]
        ranked.sort(key=lambda row: row[:2])
        chosen += [chunk for _, _, chunk in ranked[:count]]
    return sorted(chosen, key=lambda c: c["chunk_id"])
