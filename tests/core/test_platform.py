"""Tests for the platform helpers."""

from separateur_de_stems.core import platform as platform_mod


def test_ffmpeg_executable_uses_system_path():
    assert platform_mod.ffmpeg_executable() == "ffmpeg"


def test_importing_platform_does_not_import_torch():
    import subprocess
    import sys

    code = (
        "import sys; import separateur_de_stems.core.platform; "
        "assert 'torch' not in sys.modules"
    )
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0
