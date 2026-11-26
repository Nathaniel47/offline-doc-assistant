"""Download the documents in the manifest and check them against their recorded hashes.

Without --yes this only lists what would be fetched.
"""

import argparse
import json
import urllib.request
from collections.abc import Callable
from pathlib import Path

from offlinedoc import config, meta
from offlinedoc.ingest import manifest

MAX_BYTES = 50_000_000
USER_AGENT = "offlinedoc/0.1"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        content = response.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ValueError(f"{url}: larger than {MAX_BYTES} bytes")
    return content


def check(document: dict, content: bytes, target: Path) -> str:
    """Write the file only if it is the PDF the manifest expects, and return its hash."""
    if not content.startswith(b"%PDF"):
        raise ValueError(f"{document['id']}: the server did not return a PDF")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    partial.write_bytes(content)
    digest = meta.sha256_file(partial)
    if document.get("sha256") and digest != document["sha256"]:
        partial.unlink()
        raise ValueError(
            f"{document['id']}: file differs from the recorded SHA-256. The publisher has "
            "probably issued a new version; the question set was written for the old one."
        )
    partial.replace(target)
    return digest


def run(source: Path, get: Callable[[str], bytes] = fetch) -> list[str]:
    """Fetch missing files and record the hash of any document that had none."""
    manifest.load(source)
    data = json.loads(source.read_text(encoding="utf-8"))
    done = []
    for document in data["documents"]:
        target = manifest.raw_path(document)
        if target.exists() and document.get("sha256") == meta.sha256_file(target):
            continue
        document["sha256"] = check(document, get(document["url"]), target)
        source.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
        done.append(document["id"])
    return done


def listing(documents: list[dict]) -> str:
    lines = [f"{d['id']:<10}{d['bytes'] / 1e6:6.2f} MB  {d['url']}" for d in documents]
    total = sum(d["bytes"] for d in documents) / 1e6
    return "\n".join([*lines, f"{len(documents)} files, {total:.1f} MB"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="download the listed files")
    args = parser.parse_args(argv)
    config.load_env()
    print(listing(manifest.load()))
    if not args.yes:
        print("Nothing downloaded. Check the list and licences, then add --yes.")
        return 0
    done = run(manifest.path())
    print(f"downloaded: {', '.join(done) or 'nothing new'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
