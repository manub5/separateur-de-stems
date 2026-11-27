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
    "resolve_model_dir",
]

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def default_model_dir() -> str:
    """Directory holding the separation models."""
    return str(_PROJECT_ROOT / "models")


def resolve_model_dir(configured: str) -> str:
    """Resolve a configured model directory relative to the project."""
    configured = configured.strip()
    return str(_PROJECT_ROOT / configured) if configured else default_model_dir()


def default_cache_dir() -> str:
    """Directory holding downloaded caches."""
    return str(_PROJECT_ROOT / ".cache")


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
