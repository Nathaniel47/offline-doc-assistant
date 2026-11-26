"""Central settings and the OFFLINEDOC_* environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

ENV_PREFIX = "OFFLINEDOC_"
ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    """Starting values; later steps tune them on the dev split only."""

    seed: int = 42
    temperature: float = 0.0
    chunk_tokens: int = 300
    chunk_overlap_tokens: int = 40
    top_k: int = 4
    context_tokens: int = 2048
    max_answer_tokens: int = 200


def load_env(path: Path = ROOT / ".env") -> None:
    """Copy OFFLINEDOC_* lines from a local .env into the environment, never overriding it."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        name = name.strip()
        value = value.strip().strip("\"'")
        if sep and name.startswith(ENV_PREFIX) and value:
            os.environ.setdefault(name, value)


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(ENV_PREFIX + name)
    return Path(value) if value else default


def data_dir() -> Path:
    return _env_path("DATA_DIR", ROOT / "data")


def models_dir() -> Path:
    return _env_path("MODELS_DIR", ROOT / "models")


def llama_server_path() -> Path | None:
    value = os.environ.get(ENV_PREFIX + "LLAMA_SERVER")
    return Path(value) if value else None


def gen_api_key() -> str | None:
    """Only needed if a hosted API drafts questions; the assistant itself needs no key."""
    return os.environ.get(ENV_PREFIX + "GEN_API_KEY") or None
