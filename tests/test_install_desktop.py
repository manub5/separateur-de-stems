"""Install only into a synthetic home, using the actual script entry point."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

from scripts import install_desktop


@pytest.fixture
def installation():
    cache = Path(__file__).resolve().parents[1] / ".cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="install-test-", dir=cache) as directory:
        yield _setup_installation(Path(directory))


def _setup_installation(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home)}
    for name in ("DATA", "STATE", "CONFIG", "CACHE", "RUNTIME"):
        env[f"XDG_{name}_HOME" if name != "RUNTIME" else "XDG_RUNTIME_DIR"] = str(home / name)
    project = tmp_path / "Été 100% $ = mix"
    script = project / "scripts" / "install_desktop.py"
    script.parent.mkdir(parents=True)
    shutil.copyfile("scripts/install_desktop.py", script)
    command = project / ".venv/bin/separateur-de-stems-ui"
    command.parent.mkdir(parents=True)
    command.write_text('#!/bin/sh\npwd > "$HOME/launch-result"\n')
    command.chmod(0o755)
    menu = home / "DATA/applications/separateur-de-stems.desktop"
    link = home / ".local/bin/separateur-de-stems-ui"
    receipt = home / "STATE/separateur-de-stems/installation.json"

    def run(action, replies):
        return subprocess.run(
            [sys.executable, str(script), action], input=replies,
            capture_output=True, text=True, env=env, cwd=home, timeout=10,
        )

    return run, home, menu, link, receipt, command, env, project


def test_refus_sans_ecriture(installation):
    run, home, menu, link, receipt, *_ = installation
    result = run("install", "n\nn\n")
    assert result.returncode == 0, result.stderr
    for path in (menu, link, receipt):
        assert str(path) in result.stdout
    assert not list(home.iterdir())


@pytest.mark.parametrize(("answers", "menu_installed", "link_installed"), [
    ("o\nn\n", True, False), ("n\no\n", False, True),
])
def test_menu_et_lien_consentements_independants(installation, answers,
                                                     menu_installed, link_installed):
    run, home, menu, link, _, command, env, _ = installation
    result = run("install", answers)
    assert result.returncode == 0, result.stderr
    assert menu.is_file() == menu_installed
    assert link.is_symlink() == link_installed
    if link_installed:
        assert link.readlink() == command
        command_env = {**env, "PATH": os.pathsep.join((str(link.parent), os.defpath))}
        subprocess.run([link.name, "--file", "Été.wav"], cwd=home, env=command_env,
                       check=True, timeout=10)
        assert (home / "launch-result").read_text().strip() == str(home)
    if menu_installed:
        text = menu.read_text()
        assert f"Path={command.parents[2]}" in text
        if validator := shutil.which("desktop-file-validate"):
            subprocess.run([validator, str(menu)], check=True, capture_output=True)


def test_lanceur_kde_et_chemins_complexes(installation):
    if not (gio := shutil.which("gio")):
        pytest.skip("gio n’est pas disponible")
    run, home, menu, _, _, _, env, project = installation
    Path(env["XDG_RUNTIME_DIR"]).mkdir(mode=0o700)
    assert run("install", "o\nn\n").returncode == 0
    result = subprocess.run([gio, "launch", str(menu)], cwd=home, env=env,
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    marker = home / "launch-result"
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if marker.exists() and marker.read_text().strip() == str(project):
            break
        time.sleep(0.02)
    assert marker.read_text().strip() == str(project)


@pytest.mark.parametrize("symlink", [False, True])
def test_sauvegarde_et_restauration(installation, symlink):
    run, _, menu, link, receipt, *_ = installation
    menu.parent.mkdir(parents=True)
    original = b"[Desktop Entry]\nName=Ancien lanceur\n"
    if symlink:
        menu.symlink_to("ancien-casse.desktop")
    else:
        menu.write_bytes(original)
        menu.chmod(0o640)
    result = run("install", "o\no\n")
    assert result.returncode == 0, result.stderr
    assert ("ancien-casse.desktop" if symlink else "Ancien lanceur") in result.stdout
    assert not menu.is_symlink()
    saved = receipt.read_bytes()
    assert run("install", "").returncode == 0
    assert receipt.read_bytes() == saved
    assert run("uninstall", "o\nn\n").returncode == 0
    assert link.is_symlink()
    if symlink:
        assert menu.readlink() == Path("ancien-casse.desktop")
    else:
        assert menu.read_bytes() == original
        assert menu.stat().st_mode & 0o777 == 0o640
    assert run("uninstall", "o\n").returncode == 0
    assert not link.is_symlink()
    assert not receipt.exists()


def test_lien_existant_jamais_ecrase(installation):
    run, _, menu, link, *_ = installation
    link.parent.mkdir(parents=True)
    link.symlink_to("commande-cassee")
    assert run("install", "n\no\n").returncode == 0
    assert not menu.exists()
    assert link.readlink() == Path("commande-cassee")


@pytest.mark.parametrize("removed", [False, True])
def test_entree_modifiee_ou_disparue_preservee(installation, removed):
    run, _, menu, _, receipt, *_ = installation
    menu.parent.mkdir(parents=True)
    menu.write_text("ancien")
    assert run("install", "o\nn\n").returncode == 0
    if removed:
        menu.unlink()
    else:
        menu.chmod(0o600)
    saved = receipt.read_bytes()
    assert run("uninstall", "o\n").returncode != 0
    assert menu.exists() != removed
    assert receipt.read_bytes() == saved


def test_modification_apres_consentement(installation, monkeypatch):
    _, _, menu, _, receipt, _, env, project = installation
    for name in ("HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, env[name])
    monkeypatch.setattr(install_desktop, "PROJECT", project)
    menu.parent.mkdir(parents=True)
    menu.write_text("ancien")

    def answer(prompt):
        if "lanceur" in prompt:
            menu.write_text("modification externe")
            return "o"
        return "n"

    monkeypatch.setattr("builtins.input", answer)
    assert install_desktop.main(["install"]) != 0
    assert menu.read_text() == "modification externe"
    assert not receipt.exists()


@pytest.mark.parametrize("after_replace", [False, True])
def test_reprise_apres_interruption(installation, monkeypatch, after_replace):
    run, _, menu, _, receipt, _, env, project = installation
    for name in ("HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, env[name])
    monkeypatch.setattr(install_desktop, "PROJECT", project)
    menu.parent.mkdir(parents=True)
    menu.write_text("ancien")
    answers = iter(["o", "n"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    replace = install_desktop._apply

    def interrupt(path, before, after):
        if path != menu:
            return replace(path, before, after)
        if after_replace:
            replace(path, before, after)
        raise OSError("interruption simulée")

    monkeypatch.setattr(install_desktop, "_apply", interrupt)
    assert install_desktop.main(["install"]) != 0
    assert receipt.exists()
    assert run("install", "o\nn\n").returncode == 0
    assert run("uninstall", "o\n").returncode == 0
    assert menu.read_text() == "ancien"


def test_conflit_interrompu_ne_bloque_pas_le_lien(installation):
    run, _, menu, link, receipt, *_ = installation
    menu.parent.mkdir(parents=True)
    menu.write_text("ancien")
    assert run("install", "o\no\n").returncode == 0
    journal = json.loads(receipt.read_text())
    journal["entries"]["menu"]["phase"] = "install"
    receipt.write_text(json.dumps(journal))
    menu.write_text("modification externe")
    assert run("uninstall", "o\n").returncode != 0
    assert not link.is_symlink()
    assert menu.read_text() == "modification externe"
    assert json.loads(receipt.read_text())["entries"] == {"menu": journal["entries"]["menu"]}


def test_destination_synchronisee_avant_finalisation_du_recu(installation, monkeypatch):
    run, _, menu, _, receipt, _, env, project = installation
    for name in ("HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, env[name])
    monkeypatch.setattr(install_desktop, "PROJECT", project)
    menu.parent.mkdir(parents=True)
    menu.write_text("ancien")
    assert run("install", "o\nn\n").returncode == 0
    monkeypatch.setattr("builtins.input", lambda _: "o")
    sync = os.fsync
    destination = menu.parent.stat()

    def interrupt(fd):
        if os.path.samestat(os.fstat(fd), destination):
            raise OSError("synchronisation destination interrompue")
        sync(fd)

    monkeypatch.setattr(os, "fsync", interrupt)
    assert install_desktop.main(["uninstall"]) != 0
    assert menu.read_text() == "ancien"
    record = json.loads(receipt.read_text())["entries"]["menu"]
    assert record["phase"] == "uninstall"
    assert record["original"] is not None
