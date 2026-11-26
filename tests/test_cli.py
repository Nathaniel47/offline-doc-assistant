from offlinedoc import cli, config, doctor


def test_doctor_reports_missing_pieces_without_failing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(config, "load_env", lambda: None)
    monkeypatch.setenv("OFFLINEDOC_MODELS_DIR", str(tmp_path))
    monkeypatch.delenv("OFFLINEDOC_LLAMA_SERVER", raising=False)
    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "missing  llama-server  not set" in out
    assert "missing  model files  0 .gguf" in out


def test_doctor_finds_model_files(monkeypatch, tmp_path):
    (tmp_path / "tiny.gguf").write_bytes(b"")
    monkeypatch.setenv("OFFLINEDOC_MODELS_DIR", str(tmp_path))
    found = {name: ok for name, ok, _ in doctor.checks()}
    assert found["model files"]
