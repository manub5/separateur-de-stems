"""Install or uninstall the per-user KDE launcher and optional command."""

import argparse
import base64
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
COMMAND = "separateur-de-stems-ui"
APP_ID = "separateur-de-stems"


def _xdg(name, fallback):
    path = Path(os.environ.get(name, ""))
    return path if path.is_absolute() else fallback


def _desktop_string(value):
    return (value.replace("\\", "\\\\").replace("\n", "\\n")
            .replace("\r", "\\r").replace("\t", "\\t"))


def _desktop_entry():
    # Keep project paths out of Exec, where percent signs are field codes.
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Séparateur de stems\n"
        "Comment=Séparer un morceau en pistes\n"
        f"Exec=env .venv/bin/{COMMAND}\n"
        f"Path={_desktop_string(str(PROJECT))}\n"
        "Icon=audio-x-generic\n"
        "Terminal=false\n"
        "Categories=AudioVideo;Audio;\n"
    ).encode()


def _file_state(data, mode):
    return {"type": "file", "data": base64.b64encode(data).decode("ascii"), "mode": mode}


def _read_regular(path, *, follow_link=False):
    flags = os.O_RDONLY | os.O_NONBLOCK
    if not follow_link:
        flags |= os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as stream:
        mode = os.fstat(stream.fileno()).st_mode
        if not stat.S_ISREG(mode):
            raise ValueError(f"Fichier ordinaire attendu : {path}")
        return _file_state(stream.read(), stat.S_IMODE(mode))


def _snapshot(path):
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        return {"type": "link", "target": os.readlink(path)}
    if stat.S_ISREG(mode):
        return _read_regular(path)
    return {"type": "other"}


def _data(entry):
    return base64.b64decode(entry["data"], validate=True)


def _show_launcher(path, entry):
    if entry["type"] == "link":
        print(f"Lanceur existant : lien vers {entry['target']!r}")
        try:
            entry = _read_regular(path, follow_link=True)
        except (OSError, ValueError):
            print("Contenu de la cible indisponible.")
            return
    print("Contenu du lanceur existant :")
    for line in _data(entry).decode("utf-8", errors="replace").splitlines():
        print("  " + "".join(char if char.isprintable() or char == "\t"
                             else ascii(char)[1:-1] for char in line))


def _confirm(prompt):
    try:
        return input(f"{prompt} [o/N] ").strip().casefold() in {"o", "oui", "y", "yes"}
    except EOFError:
        return False


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _ensure_directory(path, mode=0o777):
    if path.is_dir():
        return
    _ensure_directory(path.parent)
    path.mkdir(mode=mode, exist_ok=True)
    _sync_directory(path.parent)


@contextmanager
def _install_lock(directory):
    _ensure_directory(directory, mode=0o700)
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # Lock the persistent directory inode, even when the receipt is removed.
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _apply(path, before, after):
    if _snapshot(path) != before:
        raise ValueError(f"Entrée modifiée depuis la confirmation : {path}")
    if after is None:
        path.unlink()
        _sync_directory(path.parent)
        return
    _ensure_directory(path.parent)
    if before is None and after["type"] == "link":
        path.symlink_to(after["target"])
        _sync_directory(path.parent)
        return
    with tempfile.TemporaryDirectory(prefix=".stems-", dir=path.parent) as directory:
        staged = Path(directory) / "entry"
        if after["type"] == "link":
            staged.symlink_to(after["target"])
        else:
            with staged.open("wb") as stream:
                stream.write(_data(after))
                stream.flush()
                os.fchmod(stream.fileno(), after["mode"])
                os.fsync(stream.fileno())
        if before is None:
            os.link(staged, path)
        else:
            if _snapshot(path) != before:
                raise ValueError(f"Entrée modifiée avant le remplacement : {path}")
            staged.replace(path)
    _sync_directory(path.parent)


def _validate_entry(entry):
    if entry is None:
        return
    match entry:
        case {"type": "link", "target": str(target)} if target and "\0" not in target:
            return
        case {"type": "file", "data": str(), "mode": mode} if type(mode) is int and 0 <= mode <= 0o7777:
            _data(entry)
        case _:
            raise ValueError("Entrée invalide dans le reçu")


def _load(receipt, destinations):
    state = _snapshot(receipt)
    if state is None:
        return {}
    if state["type"] != "file":
        raise ValueError(f"Le reçu n’est pas un fichier ordinaire : {receipt}")
    document = json.loads(_data(state))
    if not isinstance(document, dict) or document.get("version") != 1:
        raise ValueError("Version de reçu invalide")
    records = document.get("entries")
    if not isinstance(records, dict):
        raise ValueError("Reçu invalide")
    for key, record in records.items():
        if (key not in destinations or not isinstance(record, dict)
                or record.get("path") != str(destinations[key])
                or record.get("phase") not in ("install", "installed", "uninstall")
                or "original" not in record or not isinstance(record.get("installed"), dict)):
            raise ValueError("Reçu invalide ou destinations différentes de l’installation")
        _validate_entry(record["original"])
        _validate_entry(record["installed"])
        if (key == "menu" and record["installed"]["type"] != "file"
                or key == "command" and (record["installed"]["type"] != "link"
                                          or record["original"] is not None)):
            raise ValueError("Type d’entrée inattendu dans le reçu")
    return records


def _save(receipt, records):
    before = _snapshot(receipt)
    if not records:
        if before is not None:
            _apply(receipt, before, None)
        return
    data = json.dumps({"version": 1, "entries": records}, indent=2).encode()
    _apply(receipt, before, _file_state(data, 0o600))


def _reconcile(records, snapshots):
    """Classify journaled operations without changing anything on disk."""
    current = records.copy()
    for key, record in records.items():
        phase = record["phase"]
        if phase == "installed":
            continue
        if snapshots[key] == record["installed"]:
            current[key] = {**record, "phase": "installed"}
        elif snapshots[key] == record["original"]:
            del current[key]
    return current


def _choose(action, destinations, snapshots, records):
    approved = []
    conflict = False
    for key, path in destinations.items():
        entry = snapshots[key]
        record = records.get(key)
        label = "lanceur KDE" if key == "menu" else "lien de commande"
        if record and entry != record["installed"]:
            print(f"{label} modifié ou disparu ; entrée et sauvegarde conservées : {path}")
            conflict = True
        elif action == "uninstall":
            if record:
                restore = " et restaurer l’entrée sauvegardée" if record["original"] else ""
                if _confirm(f"Retirer le {label}{restore} ?"):
                    approved.append(key)
        elif record:
            print(f"{label} déjà installé : {path}")
        elif entry and (key == "command" or entry["type"] == "other"):
            print(f"Entrée existante laissée intacte : {path}")
        else:
            if entry:
                _show_launcher(path, entry)
            verb = "Sauvegarder et remplacer" if entry else "Installer"
            if _confirm(f"{verb} le {label} ?"):
                approved.append(key)
    return approved, conflict


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "uninstall"))
    action = parser.parse_args(argv).action
    home = Path.home()
    data = _xdg("XDG_DATA_HOME", home / ".local/share")
    state = _xdg("XDG_STATE_HOME", home / ".local/state")
    destinations = {
        "menu": data / "applications" / f"{APP_ID}.desktop",
        "command": home / ".local/bin" / COMMAND,
    }
    receipt = state / APP_ID / "installation.json"
    command = PROJECT / ".venv/bin" / COMMAND
    print(f"Lanceur KDE : {destinations['menu']}\nLien de commande : {destinations['command']}"
          f"\nCible : {command}\nReçu et copie de sauvegarde : {receipt}", flush=True)

    try:
        if action == "install" and (not command.is_file() or not os.access(command, os.X_OK)):
            raise ValueError(f"Installez d’abord le .venv du projet : {command}")
        saved = _load(receipt, destinations)
        snapshots = {key: _snapshot(path) for key, path in destinations.items()}
        records = _reconcile(saved, snapshots)
        approved, conflict = _choose(action, destinations, snapshots, records)
        if not approved:
            return int(conflict)

        with _install_lock(receipt.parent):
            if saved != _load(receipt, destinations):
                raise ValueError("Le reçu a changé : relancez la commande pour confirmer.")
            current = {key: _snapshot(path) for key, path in destinations.items()}
            records = _reconcile(saved, current)
            for key, record in saved.items():
                parent = destinations[key].parent
                if record != records.get(key) and parent.is_dir():
                    _sync_directory(parent)
            for key in approved:
                path = destinations[key]
                before = snapshots[key]
                if _snapshot(path) != before:
                    raise ValueError(f"Entrée modifiée depuis la confirmation : {path}")
                if action == "install":
                    after = (_file_state(_desktop_entry(), 0o644) if key == "menu"
                             else {"type": "link", "target": str(command)})
                    records[key] = {"path": str(path), "phase": action,
                                    "original": before, "installed": after}
                else:
                    after = records[key]["original"]
                    records[key] = {**records[key], "phase": action}
                _save(receipt, records)
                _apply(path, before, after)
                if action == "install":
                    records[key]["phase"] = "installed"
                else:
                    del records[key]
                _save(receipt, records)
                print(f"{path} : opération terminée.")
        return int(conflict)
    except (OSError, ValueError) as error:
        print(f"Installation KDE : {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nOpération interrompue.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
