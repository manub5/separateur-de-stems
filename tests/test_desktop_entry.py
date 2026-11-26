"""Regression checks for the launcher kept at the project root."""

import configparser
from pathlib import Path
import shlex
import subprocess

import pytest


def test_desktop_launcher_is_a_regular_project_file():
    desktop = Path("separateur-de-stems.desktop")
    assert not desktop.is_symlink()
    assert desktop.is_file()


@pytest.mark.parametrize("folder_name", ["project", "Été d'essai ; $(false)"])
def test_desktop_launcher_uses_adjacent_venv_from_any_working_directory(tmp_path, folder_name):
    root = tmp_path / folder_name
    root.mkdir()
    desktop = root / "separateur-de-stems.desktop"
    desktop.write_bytes(Path("separateur-de-stems.desktop").read_bytes())
    executable = root / ".venv" / "bin" / "separateur-de-stems-ui"
    executable.parent.mkdir(parents=True)
    executable.write_text("#!/bin/sh\npwd\n", encoding="utf-8")
    executable.chmod(0o755)

    config = configparser.ConfigParser(interpolation=None)
    config.read(desktop, encoding="utf-8")
    entry = config["Desktop Entry"]
    assert "Path" not in entry
    # The desktop specification expands %k as one argument, without a shell.
    command = [str(desktop) if part == "%k" else part
               for part in shlex.split(entry["Exec"])]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, timeout=10)

    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == root
