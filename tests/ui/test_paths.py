"""Tests for default path resolution. Qt is run in offscreen mode."""

from separateur_de_stems.ui import paths


def test_default_model_dir():
    assert paths.default_model_dir() == "models"


def test_default_cache_dir():
    assert paths.default_cache_dir() == ".cache"


def test_default_output_dir_non_empty():
    result = paths.default_output_dir()
    assert isinstance(result, str)
    assert result
