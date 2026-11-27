"""Tests for default path resolution. Qt is run in offscreen mode."""

from pathlib import Path

from separateur_de_stems.ui import paths

ROOT = Path(__file__).resolve().parents[2]


def test_default_model_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert Path(paths.default_model_dir()) == ROOT / "models"
    assert Path(paths.resolve_model_dir("autres modèles")) == ROOT / "autres modèles"
    assert Path(paths.resolve_model_dir(str(tmp_path))) == tmp_path


def test_default_cache_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert Path(paths.default_cache_dir()) == ROOT / ".cache"


def test_default_output_dir_non_empty():
    result = paths.default_output_dir()
    assert isinstance(result, str)
    assert result
