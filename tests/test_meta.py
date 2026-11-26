import json

from offlinedoc import meta


def test_runs_are_kept_apart(tmp_path):
    path = tmp_path / "results" / "run_meta.json"
    meta.update_run_meta("a", path, seed=42, quantization="Q4_K_M")
    meta.update_run_meta("b", path, seed=42, quantization="Q8_0")
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["a"]["quantization"] == "Q4_K_M"
    assert stored["b"]["quantization"] == "Q8_0"
    assert {"git_commit", "git_dirty", "platform"} <= stored["a"].keys()


def test_git_state_without_git(monkeypatch):
    monkeypatch.setattr(meta, "_git", lambda *args: None)
    assert meta.git_state() == {"git_commit": "unknown", "git_dirty": None}


def test_sha256_file(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"abc")
    assert meta.sha256_file(path).startswith("ba7816bf8f01cfea")
