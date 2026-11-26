"""Checks that the repository keeps the rules in CLAUDE.md."""

import re

from offlinedoc.config import ROOT


def _lines(name: str) -> list[str]:
    return (ROOT / name).read_text(encoding="utf-8").splitlines()


def test_env_example_has_names_with_empty_values():
    entries = [line for line in _lines(".env.example") if line and not line.startswith("#")]
    assert entries
    for line in entries:
        assert re.fullmatch(r"OFFLINEDOC_[A-Z_]+=", line), line


def test_env_example_lists_every_variable_config_reads():
    source = (ROOT / "offlinedoc" / "config.py").read_text(encoding="utf-8")
    read = set(re.findall(r'(?:_env_path\(|ENV_PREFIX \+ )"([A-Z_]+)"', source))
    listed = {line.split("=")[0] for line in _lines(".env.example") if "=" in line}
    assert len(read) == 4
    assert {f"OFFLINEDOC_{name}" for name in read} <= listed


def test_secrets_documents_and_models_are_ignored():
    wanted = {".env", "data/raw/", "models/", "*.gguf", "*.keystore", "*.jks"}
    assert wanted <= set(_lines(".gitignore"))
