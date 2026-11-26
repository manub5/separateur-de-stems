"""Platform helpers kept deliberately small and torch-free."""

__all__ = ["ffmpeg_executable"]


def ffmpeg_executable() -> str:
    """Return the ffmpeg executable name; the system PATH is searched."""
    return "ffmpeg"
