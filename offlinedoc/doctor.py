"""Report whether this machine has what the pipeline needs. Reads only; downloads nothing."""

import importlib.util
import sqlite3
import sys

from offlinedoc import config

PACKAGES = ("numpy", "pypdf", "sqlite_vec", "psutil")


def sqlite_extensions_supported() -> bool:
    """Some Python builds are compiled without extension loading, which sqlite-vec needs."""
    connection = sqlite3.connect(":memory:")
    try:
        return hasattr(connection, "enable_load_extension")
    finally:
        connection.close()


def checks() -> list[tuple[str, bool, str]]:
    server = config.llama_server_path()
    models = config.models_dir()
    gguf = sorted(models.glob("*.gguf")) if models.is_dir() else []
    return [
        ("python >= 3.11", sys.version_info >= (3, 11), sys.version.split()[0]),
        ("sqlite extensions", sqlite_extensions_supported(), sqlite3.sqlite_version),
        *[(f"package {name}", importlib.util.find_spec(name) is not None, "") for name in PACKAGES],
        ("llama-server", bool(server and server.is_file()), str(server or "not set")),
        ("model files", bool(gguf), f"{len(gguf)} .gguf in {models}"),
    ]


def report() -> str:
    return "\n".join(
        f"{'ok' if ok else 'missing':<9}{name}  {detail}".rstrip() for name, ok, detail in checks()
    )
