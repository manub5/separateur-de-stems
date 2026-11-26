"""Default locations for models, cache and output.

Models and cache live next to the project; the output defaults to the user's
Music or Documents folder.
"""

from pathlib import Path

from PySide6.QtCore import QStandardPaths

__all__ = [
    "default_model_dir",
    "default_cache_dir",
    "default_output_dir",
]


def default_model_dir() -> str:
    """Directory holding the separation models."""
    return "models"


def default_cache_dir() -> str:
    """Directory holding downloaded caches."""
    return ".cache"


def default_output_dir() -> str:
    """Default directory where separated stems are written."""
    for location_type in (
        QStandardPaths.StandardLocation.MusicLocation,
        QStandardPaths.StandardLocation.DocumentsLocation,
    ):
        location = QStandardPaths.writableLocation(location_type)
        if location:
            return location
    return str(Path.home())
