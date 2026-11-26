import os

import pytest

from offlinedoc import config


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Give each test no project variables, and put the real environment back afterwards."""
    saved = dict(os.environ)
    for name in list(os.environ):
        if name.startswith(config.ENV_PREFIX):
            monkeypatch.delenv(name)
    yield
    os.environ.clear()
    os.environ.update(saved)


def test_defaults_point_inside_the_repo():
    assert config.data_dir() == config.ROOT / "data"
    assert config.models_dir() == config.ROOT / "models"
    assert config.llama_server_path() is None
    assert config.gen_api_key() is None


def test_load_env_reads_only_project_variables(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        'OFFLINEDOC_MODELS_DIR="C:/some models"\nOFFLINEDOC_GEN_API_KEY=\nUNRELATED_X=1\n',
        encoding="utf-8-sig",
    )
    config.load_env(env)
    assert config.models_dir().as_posix() == "C:/some models"
    assert config.gen_api_key() is None
    assert "UNRELATED_X" not in os.environ


def test_load_env_does_not_override_the_environment(tmp_path):
    os.environ["OFFLINEDOC_DATA_DIR"] = "from-shell"
    env = tmp_path / ".env"
    env.write_text("OFFLINEDOC_DATA_DIR=from-file\n", encoding="utf-8")
    config.load_env(env)
    assert config.data_dir().name == "from-shell"


def test_missing_env_file_is_fine(tmp_path):
    config.load_env(tmp_path / "absent")
