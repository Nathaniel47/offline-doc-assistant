"""Record what produced a result: settings, file hashes, platform and git commit."""

import hashlib
import json
import platform
import subprocess
from pathlib import Path

from offlinedoc.config import ROOT

META_PATH = ROOT / "results" / "run_meta.json"


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=ROOT)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


def git_state() -> dict:
    """Commit hash, and whether uncommitted changes mean the hash does not tell the whole story."""
    status = _git("status", "--porcelain")
    return {
        "git_commit": _git("rev-parse", "HEAD") or "unknown",
        "git_dirty": None if status is None else bool(status),
    }


def sha256_file(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def update_run_meta(run_id: str, path: Path = META_PATH, **fields) -> dict:
    """Store one run's record under its ID, so a later run cannot relabel an earlier one."""
    runs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    runs[run_id] = {**fields, "platform": platform.platform(), **git_state()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(runs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return runs[run_id]
