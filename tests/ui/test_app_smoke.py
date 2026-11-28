"""Application smoke tests.

Prove that the application starts offscreen without running any inference,
touching the network or blocking on an infinite event loop. ``Settings`` uses
an isolated organization/application pair so the real user configuration is
never read or written.
"""

import json
import os
from pathlib import Path
import subprocess

import pytest
from PySide6.QtWidgets import QApplication

from separateur_de_stems.ui import app as app_module
from separateur_de_stems.ui.app import build_parser
from separateur_de_stems.ui.main_window import MainWindow
from separateur_de_stems.ui.settings import Settings

ORG = "TestOrg"
APP = "TestApp"


@pytest.fixture
def settings():
    """A Settings instance isolated from the real user configuration."""
    store = Settings(organization=ORG, application=APP)
    store.clear()
    yield store
    store.clear()


@pytest.fixture(autouse=True)
def restore_translators(monkeypatch, tmp_path):
    """Reset the module-level translator after each test."""
    runtime = tmp_path / "qt-runtime"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    yield
    app = QApplication.instance()
    if app is not None:
        app_module.i18n.install_translators(app, "en")


def test_main_window_constructs_with_isolated_settings(qtbot, settings):
    window = MainWindow(settings=settings)
    qtbot.addWidget(window)

    assert window.windowTitle()
    assert window.drop_zone is not None
    assert window.output_edit is not None
    assert window.separate_button is not None
    assert window.progress_bar is not None
    assert window.log_view is not None
    assert set(window.stem_checkboxes) == {
        "vocals",
        "instrumental",
        "drums",
        "bass",
        "guitar",
        "piano",
    }


def test_build_parser_file_is_optional():
    parser = build_parser()

    assert parser.parse_args([]).file == []
    assert parser.parse_args(["--file", "song.wav"]).file == ["song.wav"]
    assert parser.parse_args(["--file", "song.wav", "--file", "other.wav"]).file == [
        "song.wav", "other.wav",
    ]


def test_console_entry_selects_relative_wav_without_separating(tmp_path, synth_wav):
    root = Path(__file__).resolve().parents[2]
    command = root / ".venv/bin/separateur-de-stems-ui"
    caller = tmp_path / "dossier appelant"
    caller.mkdir()
    relative_wav = Path("sous dossier") / "Été voix.wav"
    wav = caller / relative_wav
    wav.parent.mkdir()
    wav.write_bytes(Path(synth_wav).read_bytes())
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    home = tmp_path / "home"
    home.mkdir()
    report = tmp_path / "selection.json"

    # The child runs the installed command and the real Qt loop. The probe
    # observes the visible window at idle and prevents any accidental inference.
    (tmp_path / "sitecustomize.py").write_text(
        """
import json
import os
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from separateur_de_stems.ui.main_window import MainWindow

original_exec = QApplication.exec
worker_attempts = []

def record_worker(self, context):
    worker_attempts.append(context.input_path)
    raise RuntimeError("Do not start inference in the launch test")

def observe_and_quit(app):
    window, = [widget for widget in app.topLevelWidgets() if isinstance(widget, MainWindow)]
    selected = window.current_file()
    Path(os.environ["STEMS_TEST_REPORT"]).write_text(json.dumps({
        "selected": str(Path(selected).resolve()) if selected else None,
        "drop_zone": window.drop_zone.current_file() == selected,
        "visible": window.isVisible(),
        "worker_attempts": worker_attempts,
    }), encoding="utf-8")
    app.quit()

def probe_exec(app):
    QTimer.singleShot(0, app, lambda: observe_and_quit(app))
    return original_exec()

MainWindow._default_worker_factory = record_worker
QApplication.exec = probe_exec
""",
        encoding="utf-8",
    )
    environment = {
        **os.environ,
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / "config"),
        "XDG_CACHE_HOME": str(home / "cache"),
        "XDG_DATA_HOME": str(home / "data"),
        "XDG_STATE_HOME": str(home / "state"),
        "XDG_RUNTIME_DIR": str(runtime),
        "QT_QPA_PLATFORM": "offscreen",
        "TMPDIR": str(tmp_path),
        "PYTHONPATH": str(tmp_path),
        "STEMS_TEST_REPORT": str(report),
    }
    launched = subprocess.run([str(command), "--file", str(relative_wav)], cwd=caller,
                              env=environment, capture_output=True, text=True, timeout=10)
    assert launched.returncode == 0, launched.stderr
    assert json.loads(report.read_text(encoding="utf-8")) == {
        "selected": str(wav.resolve()),
        "drop_zone": True,
        "visible": True,
        "worker_attempts": [],
    }


def test_main_does_not_block(qtbot, settings, monkeypatch):
    """``main([])`` returns the exec result without running a blocking loop.

    ``QApplication.exec`` is replaced by a stub so no real event loop is
    started here. Calling the shared application's ``quit`` would corrupt the
    ``QApplication`` for every later test, so the loop must never run.
    """
    monkeypatch.setattr(app_module, "Settings", lambda: settings)
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)

    exit_code = app_module.main([])

    assert exit_code == 0


def test_main_installs_translators_with_settings_language(
    qtbot, settings, monkeypatch
):
    """``main`` installs the translator for the language stored in Settings."""
    settings.language = "fr"
    calls = []

    def spy(app, setting):
        calls.append(setting)
        return "fr"

    monkeypatch.setattr(app_module, "Settings", lambda: settings)
    monkeypatch.setattr(app_module.i18n, "install_translators", spy)
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)

    exit_code = app_module.main([])

    assert exit_code == 0
    assert calls == ["fr"]


def test_main_does_not_crash_with_unknown_language(qtbot, settings, monkeypatch):
    """An unknown stored language falls back safely at startup."""
    settings.language = "de"
    calls = []

    def spy(app, setting):
        calls.append(setting)
        return "en"

    monkeypatch.setattr(app_module, "Settings", lambda: settings)
    monkeypatch.setattr(app_module.i18n, "install_translators", spy)
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)

    exit_code = app_module.main([])

    assert exit_code == 0
    assert calls == ["de"]


def test_main_help_exits_zero_without_crash(capsys):
    """``--help`` prints usage and never raises."""
    with pytest.raises(SystemExit) as excinfo:
        app_module.main(["--help"])

    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "separateur-de-stems-ui" in captured.out


@pytest.mark.parametrize(
    ("platform_name", "initial", "session", "expected"),
    [
        ("linux", None, "x11", "xcb"),
        ("linux", None, "wayland", "wayland"),
        ("linux", "xcb", "wayland", "xcb"),
        ("linux", "offscreen", "wayland", "offscreen"),
    ],
)
def test_qt_platform_is_selected_before_qapplication(
    monkeypatch, platform_name, initial, session, expected
):
    monkeypatch.setattr(app_module.sys, "platform", platform_name)
    monkeypatch.setenv("XDG_SESSION_TYPE", session)
    if initial is None:
        monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    else:
        monkeypatch.setenv("QT_QPA_PLATFORM", initial)

    class FakeApplication:
        @staticmethod
        def instance():
            return None

        def __init__(self, argv):
            assert os.environ.get("QT_QPA_PLATFORM") == expected

        def exec(self):
            return 0

        def setStyleSheet(self, stylesheet):
            assert "#separateAction" in stylesheet

    class FakeWindow:
        def __init__(self, settings):
            pass

        def show(self):
            pass

        def receive_files(self, paths):
            pytest.fail("The platform smoke test did not send a launch request")

    monkeypatch.setattr(app_module, "QApplication", FakeApplication)
    monkeypatch.setattr(
        app_module, "Settings", lambda: type("FakeSettings", (), {"language": "en"})()
    )
    monkeypatch.setattr(app_module, "MainWindow", FakeWindow)
    monkeypatch.setattr(app_module.i18n, "install_translators", lambda *args: None)

    assert app_module.main([]) == 0
