"""Tests for the main window and its export/state wiring.

Everything runs offscreen with an injected fake worker factory and mocked
export helpers: no inference, no subprocess and no network access ever happen
here. ``Settings`` uses an isolated organization/application pair so the real
user configuration is never touched.
"""

import os
import threading
import time
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QObject, QPoint, QPointF, Qt, QUrl, Signal
from PySide6.QtGui import QDrag, QDropEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

from separateur_de_stems.core.errors import CancelledError
from separateur_de_stems.ui import i18n
from separateur_de_stems.ui.main_window import MainWindow
from separateur_de_stems.ui.result_row import ResultRow
from separateur_de_stems.ui.run_context import RunContext
from separateur_de_stems.ui.settings import Settings
from separateur_de_stems.ui.worker import SeparationWorker

ORG = "TestOrg"
APP = "TestApp"


@pytest.fixture
def settings():
    """A Settings instance isolated from the real user configuration."""
    store = Settings(organization=ORG, application=APP)
    store.clear()
    store.model_dir = os.getcwd()
    yield store
    store.clear()


class FakeWorker(QObject):
    """Minimal stand-in for ``SeparationWorker`` exposing the same signals."""

    progress = Signal(int, str)
    completed = Signal(list)
    finished = Signal()
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.args = args
        self.kwargs = kwargs
        self.started = False
        self.cancel_calls = 0

    def start(self):
        self.started = True

    def request_cancel(self):
        self.cancel_calls += 1

    def deleteLater(self):
        self.deleted = True


def _make_window(qtbot, settings, worker_factory=None):
    window = MainWindow(
        settings=settings,
        worker_factory=worker_factory,
        asset_checker=lambda model_dir: {},
    )
    qtbot.addWidget(window)
    return window


def _check_file(window, path):
    window.open_file(str(path))
    window.file_list.currentItem().setCheckState(Qt.CheckState.Checked)


def test_missing_model_disables_checkbox_with_explanation(qtbot, settings):
    window = MainWindow(
        settings=settings,
        asset_checker=lambda model_dir: {"guitar": ("5c90dfd2-34c22ccb.th",)},
    )
    qtbot.addWidget(window)
    checkbox = window.stem_checkboxes["guitar"]
    assert not checkbox.isEnabled()
    assert "5c90dfd2-34c22ccb.th" in checkbox.toolTip()
    assert "guitar" not in window.selected_stems()
    assert window.stem_checkboxes["piano"].isEnabled()


@pytest.fixture
def fake_factory():
    """Worker factory creating fakes and keeping them alive for inspection."""
    created = []

    def factory(context):
        worker = FakeWorker(context)
        created.append(worker)
        return worker

    factory.created = created
    return factory


def test_main_window_constructs(qtbot, settings):
    window = _make_window(qtbot, settings)
    assert window.windowTitle()
    assert window.separate_button.isEnabled() is False
    assert set(window.stem_checkboxes) == {
        "vocals",
        "instrumental",
        "drums",
        "bass",
        "guitar",
        "piano",
    }


def _chopper_buttons(window):
    return [button for button in window.findChildren(QPushButton)
            if button.text() in {"Send to chopper", "Envoyer au chopper"}]


def test_dormant_chopper_launcher_still_accepts_each_wav(qtbot, settings, tmp_path,
                                                      synth_wav, monkeypatch, qapp):
    window = _make_window(qtbot, settings)
    wavs = [tmp_path / "Été voix.wav", tmp_path / "batterie.WAV"]
    for wav in wavs:
        wav.write_bytes(Path(synth_wav).read_bytes())
    # A standalone probe records the real Qt process arguments without running chopper.
    import sys

    args_file = tmp_path / "chopper-args"
    chopper = tmp_path / "chopper"
    chopper.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\nfrom pathlib import Path\n"
        f"with Path({str(args_file)!r}).open('a', encoding='utf-8') as out:\n"
        "    out.write(json.dumps(sys.argv[1:]) + '\\n')\n",
        encoding="utf-8",
    )
    chopper.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    window.apply_language("en")
    try:
        window.on_finished([str(wavs[0]), str(wavs[0].with_suffix(".mp3")), str(wavs[1])])
        assert not _chopper_buttons(window)
        for index, wav in enumerate(wavs):
            window._send_to_chopper(wav)
            qtbot.waitUntil(lambda: args_file.exists() and len(args_file.read_text().splitlines()) > index)
        import json

        assert [json.loads(line) for line in args_file.read_text().splitlines()] == [
            [str(wav)] for wav in wavs
        ]
        window.on_finished([str(wavs[1])])
        window.apply_language("fr")
        assert not _chopper_buttons(window)
    finally:
        i18n.install_translators(qapp, "en")


@pytest.mark.parametrize(("scenario", "message"), [
    ("absent", "The chopper command was not found in PATH."),
    ("deleted", "The WAV file is no longer available:"),
    ("unlaunchable", "Could not start chopper."),
])
def test_chopper_launch_errors_are_reported(qtbot, settings, tmp_path, synth_wav,
                                           monkeypatch, scenario, message):
    window = _make_window(qtbot, settings)
    wav = tmp_path / "voice.wav"
    wav.write_bytes(Path(synth_wav).read_bytes())
    monkeypatch.setenv("PATH", str(tmp_path))
    if scenario != "absent":
        chopper = tmp_path / "chopper"
        chopper.write_text("#!/nonexistent-chopper-interpreter\n", encoding="utf-8")
        chopper.chmod(0o755)
    window.on_finished([str(wav)])
    if scenario == "deleted":
        wav.unlink()
    assert not _chopper_buttons(window)
    window._send_to_chopper(wav)
    assert message in window.status_label.text()
    assert message in window.log_view.toPlainText()


def test_run_context_is_immutable():
    context = RunContext("in", "out", "models", frozenset({"vocals"}), "work")
    with pytest.raises(FrozenInstanceError):
        context.output_dir = "elsewhere"


def test_default_stems_come_from_settings(qtbot, settings):
    settings.default_stems = ["vocals", "drums"]
    window = _make_window(qtbot, settings)
    assert window.selected_stems() == {"vocals", "drums"}


def test_open_file_enables_button(qtbot, settings, tmp_path):
    window = _make_window(qtbot, settings)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    assert window.current_file() == str(audio)
    assert window.separate_button.isEnabled() is True


def test_open_file_rejects_unsupported_extension(qtbot, settings, tmp_path):
    window = _make_window(qtbot, settings)
    other = tmp_path / "notes.txt"
    other.write_bytes(b"")
    window.open_file(str(other))
    assert window.current_file() is None
    assert window.separate_button.isEnabled() is False


def test_open_file_rejects_double_extension(qtbot, settings, tmp_path):
    window = _make_window(qtbot, settings)
    disguised = tmp_path / "song.wav.exe"
    disguised.write_bytes(b"")
    window.open_file(str(disguised))
    assert window.current_file() is None
    assert window.separate_button.isEnabled() is False


def test_open_file_rejects_extension_only_basename(qtbot, settings, tmp_path):
    """A hidden file named exactly ``.wav`` has no real extension."""
    window = _make_window(qtbot, settings)
    hidden = tmp_path / ".wav"
    hidden.write_bytes(b"")
    window.open_file(str(hidden))
    assert window.current_file() is None


def test_open_file_rejects_backup_extension(qtbot, settings, tmp_path):
    window = _make_window(qtbot, settings)
    backup = tmp_path / "song.wav.bak"
    backup.write_bytes(b"")
    window.open_file(str(backup))
    assert window.current_file() is None


def test_open_file_accepts_uppercase_extension(qtbot, settings, tmp_path):
    window = _make_window(qtbot, settings)
    audio = tmp_path / "SONG.WAV"
    audio.write_bytes(b"")
    window.open_file(str(audio))
    assert window.current_file() == str(audio)


def test_selected_stems_reflects_checkboxes(qtbot, settings):
    window = _make_window(qtbot, settings)
    window.stem_checkboxes["drums"].setChecked(True)
    window.stem_checkboxes["vocals"].setChecked(False)
    assert "drums" in window.selected_stems()
    assert "vocals" not in window.selected_stems()


def test_no_stem_selected_disables_button_even_with_file(qtbot, settings, tmp_path):
    window = _make_window(qtbot, settings)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    for checkbox in window.stem_checkboxes.values():
        checkbox.setChecked(False)
    assert window.separate_button.isEnabled() is False


def test_start_separation_sets_running_state(qtbot, settings, tmp_path, fake_factory):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    settings.model_dir = str(tmp_path)

    window.start_separation()

    assert len(fake_factory.created) == 1
    assert fake_factory.created[0].started is True
    assert window.separate_button.text() == window.tr("Cancel")
    assert window.drop_zone.isEnabled()
    assert window.output_edit.isEnabled() is False
    assert window.open_button.isEnabled()
    assert window.choose_button.isEnabled() is False
    assert window._open_action.isEnabled()
    assert window._settings_action.isEnabled() is False
    for checkbox in window.stem_checkboxes.values():
        assert checkbox.isEnabled() is False


def test_cancel_separation_requests_cancel(qtbot, settings, tmp_path, fake_factory):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    assert window._run.phase.name == "IDLE"
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    settings.model_dir = str(tmp_path)
    window.start_separation()
    assert window._run.phase.name == "WORKING"

    window.cancel_separation()
    assert fake_factory.created[0].cancel_calls == 1
    assert window._run.phase.name == "CANCELLING"
    fake_factory.created[0].cancelled.emit()
    assert window._run.phase.name == "CANCEL_DRAINING"
    fake_factory.created[0].finished.emit()
    assert window._run.phase.name == "IDLE"


def test_terminal_result_uses_captured_paths_and_stays_locked_until_thread_finished(
    qtbot, settings, tmp_path, fake_factory, monkeypatch
):
    offered = []
    audio = tmp_path / "original.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "original-output"
    settings.model_dir = str(tmp_path)
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    _check_file(window, audio)
    window.output_edit.setText(str(output))
    window.start_separation()
    monkeypatch.setattr(window, "_offer_open_folder", offered.append)

    window.output_edit.setText(str(tmp_path / "changed-output"))
    fake_factory.created[0].completed.emit([str(output / "original" / "stem.wav")])

    assert offered == []
    assert window._run.worker is fake_factory.created[0]

    fake_factory.created[0].finished.emit()
    assert offered == [str(output)]
    assert window.drop_zone.isEnabled() is True
    assert window._run.worker is None


def test_configured_model_directory_and_private_workspace_are_passed_to_worker(
    qtbot, settings, tmp_path, fake_factory
):
    model_dir = tmp_path / "custom-models"
    model_dir.mkdir()
    settings.model_dir = f"  {model_dir}  "
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"audio")
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))

    window.start_separation()

    worker = fake_factory.created[0]
    assert worker.args == (window._run.context,)
    assert worker.args[0].model_dir == str(model_dir)
    assert Path(worker.args[0].workspace).parent == tmp_path / "out"


def test_missing_input_and_empty_output_do_not_start(
    qtbot, settings, tmp_path, fake_factory
):
    settings.model_dir = str(tmp_path)
    missing = tmp_path / "missing.wav"
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    missing.write_bytes(b"audio")
    _check_file(window, missing)
    missing.unlink()
    window.output_edit.setText(str(tmp_path / "out"))

    window.start_separation()

    assert fake_factory.created == []
    assert window.status_label.text().startswith(window.tr("Error: {message}").split("{")[0])
    assert "not readable" in window.log_view.toPlainText()


def test_incomplete_outputs_fail_and_cleanup_only_workspace(
    qtbot, settings, tmp_path, fake_factory
):
    settings.model_dir = str(tmp_path)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"audio")
    output = tmp_path / "out"
    output.mkdir()
    user_file = output / "keep.wav"
    user_file.write_bytes(b"keep")
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    _check_file(window, audio)
    window.output_edit.setText(str(output))
    window.start_separation()
    workspace = Path(window._run.context.workspace)
    partial = workspace / "partial.wav"
    partial.write_bytes(b"partial")

    fake_factory.created[0].failed.emit("Missing outputs: instrumental")
    fake_factory.created[0].finished.emit()

    assert window.status_label.text().startswith(window.tr("Error: {message}").split("{")[0])
    assert workspace.exists() is False
    assert user_file.read_bytes() == b"keep"


def test_active_close_is_deferred_until_native_thread_finish(
    qtbot, settings, tmp_path, fake_factory
):
    settings.model_dir = str(tmp_path)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"audio")
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    window.show()
    window.start_separation()

    window.close()

    assert window.isVisible() is True
    assert fake_factory.created[0].cancel_calls == 1
    assert window._run.phase.name == "CLOSING"
    fake_factory.created[0].cancelled.emit()
    assert window._run.phase.name == "CLOSE_DRAINING"
    fake_factory.created[0].finished.emit()
    qtbot.waitUntil(lambda: not window.isVisible())


@pytest.mark.parametrize("close_window", [True, False], ids=["close", "cancel-button"])
def test_cancel_during_export_cleans_without_publication(
    qtbot, settings, tmp_path, close_window
):
    entered = threading.Event()
    created = []

    class ImmediateSeparator:
        def start(self, input_path, stems):
            pass

        def poll(self, timeout=0):
            return "ok", {"vocals": str(tmp_path / "raw.wav")}

        def poll_progress(self):
            return []

    def slow_finalize(context, outputs, cancel_requested=None):
        entered.set()
        while not cancel_requested():
            time.sleep(0.01)
        raise CancelledError("cancelled")

    def worker_factory(context):
        worker = SeparationWorker(
            context,
            separator_factory=lambda **kwargs: ImmediateSeparator(),
            finalize_outputs=slow_finalize,
        )
        created.append(worker)
        return worker

    audio = tmp_path / "song.wav"
    audio.write_bytes(b"audio")
    (tmp_path / "raw.wav").write_bytes(b"raw")
    window = _make_window(qtbot, settings, worker_factory=worker_factory)
    _check_file(window, audio)
    output = tmp_path / "out"
    window.output_edit.setText(str(output))
    window.show()
    window.start_separation()
    workspace = Path(window._run.context.workspace)
    assert entered.wait(timeout=2)

    try:
        assert window._run.phase.name == "WORKING"
        assert window.separate_button.isEnabled()
        if close_window:
            window.close()
            assert window._run.phase.name == "CLOSING"
            qtbot.waitUntil(lambda: not window.isVisible(), timeout=2000)
        else:
            window.separate_button.click()
            assert window._run.phase.name == "CANCELLING"
            qtbot.waitUntil(lambda: window._run.phase.name == "IDLE", timeout=2000)
            assert window.isVisible()
    finally:
        worker = window._run.worker
        if worker is not None and worker.isRunning():
            worker.request_cancel()
            worker.wait(2000)
    assert created
    assert workspace.exists() is False
    assert (output / "song").exists() is False


def test_immediate_relaunch_is_blocked_until_native_thread_finish(
    qtbot, settings, tmp_path, fake_factory
):
    settings.model_dir = str(tmp_path)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"audio")
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    window.start_separation()
    fake_factory.created[0].cancelled.emit()

    window.start_separation()
    assert len(fake_factory.created) == 1

    fake_factory.created[0].finished.emit()
    window.start_separation()
    assert len(fake_factory.created) == 2


def test_native_finish_without_terminal_result_fails(
    qtbot, settings, tmp_path, fake_factory
):
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"audio")
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    window.start_separation()

    fake_factory.created[0].finished.emit()

    assert window.status_label.text().startswith(window.tr("Error: {message}").split("{")[0])
    assert "terminal" in window.log_view.toPlainText().lower()


@pytest.mark.parametrize("failure_stage", ["construct", "start"])
def test_worker_launch_failure_cleans_workspace_and_restores_ui(
    qtbot, settings, tmp_path, failure_stage
):
    contexts = []

    class StartFailWorker(FakeWorker):
        def start(self):
            raise RuntimeError("start failed")

    def factory(context):
        contexts.append(context)
        if failure_stage == "construct":
            raise RuntimeError("construction failed")
        return StartFailWorker(context)

    audio = tmp_path / "song.wav"
    audio.write_bytes(b"audio")
    window = _make_window(qtbot, settings, worker_factory=factory)
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))

    window.start_separation()

    assert len(contexts) == 1
    assert Path(contexts[0].workspace).exists() is False
    assert window._run.worker is None
    assert window.drop_zone.isEnabled() is True
    assert window.status_label.text().startswith(window.tr("Error: {message}").split("{")[0])
    assert "failed" in window.log_view.toPlainText().lower()


def test_workspace_disk_full_is_reported_in_ui(qtbot, settings, tmp_path, monkeypatch):
    import errno
    from separateur_de_stems.ui import main_window

    source = tmp_path / "song.wav"
    source.write_bytes(b"audio")
    window = _make_window(qtbot, settings)
    _check_file(window, source)
    window.output_edit.setText(str(tmp_path / "out"))

    def disk_full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(main_window.tempfile, "mkdtemp", disk_full)
    window.start_separation()
    assert window.status_label.text().startswith(window.tr("Error: {message}").split("{")[0])
    assert "No space" in window.log_view.toPlainText()
    assert window._run.worker is None


def test_on_progress_updates_bar_and_status(qtbot, settings):
    window = _make_window(qtbot, settings)
    window.on_progress(42, "Separating vocals")
    assert window.progress_bar.value() == 42
    assert "Separating vocals" in window.status_label.text()


def test_on_finished_resets_running_state(
    qtbot, settings, tmp_path, fake_factory
):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    window.stem_checkboxes["instrumental"].setChecked(False)
    window.start_separation()

    fake_factory.created[0].completed.emit([str(tmp_path / "out" / "song.wav")])

    assert window.separate_button.text() == window.tr("Cancel")
    assert window.drop_zone.isEnabled()
    fake_factory.created[0].finished.emit()
    assert window.separate_button.text() == window.tr("Separate")
    assert window.output_edit.isEnabled() is True


def test_cancel_without_worker_is_harmless(qtbot, settings):
    window = _make_window(qtbot, settings)
    window.cancel_separation()
    window.cancel_separation()
    assert window.separate_button.text() == window.tr("Separate")


def test_on_failed_logs_and_resets(qtbot, settings, tmp_path, fake_factory):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    window.start_separation()

    window.on_failed("engine exploded")
    assert window.separate_button.text() == window.tr("Cancel")
    fake_factory.created[0].finished.emit()
    assert window.separate_button.text() == window.tr("Separate")
    assert "engine exploded" in window.log_view.toPlainText()


def test_on_cancelled_resets(qtbot, settings, tmp_path, fake_factory):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    window.output_edit.setText(str(tmp_path / "out"))
    window.start_separation()

    window.on_cancelled()
    assert window.separate_button.text() == window.tr("Cancel")
    fake_factory.created[0].finished.emit()
    assert window.separate_button.text() == window.tr("Separate")
    assert window.tr("Cancelled") in window.log_view.toPlainText()


def test_cancel_is_visible_until_worker_finishes_and_allows_retry(
    qtbot, settings, tmp_path, synth_wav, fake_factory
):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    source = tmp_path / "audio.wav"
    source.write_bytes(Path(synth_wav).read_bytes())
    window.open_file(str(source))
    window.file_list.item(0).setCheckState(Qt.CheckState.Checked)
    window.output_edit.setText(str(tmp_path / "out"))
    window.start_separation()
    worker = fake_factory.created[0]
    worker.progress.emit(17, "Separating")
    window.separate_button.click()
    worker.progress.emit(18, "Separating")
    assert window.status_label.text() == "Cancelling…"
    assert window.progress_bar.maximum() == 0
    assert not window.separate_button.isEnabled()
    worker.cancelled.emit()
    assert not window.stem_checkboxes["drums"].isEnabled()
    worker.finished.emit()
    assert window.progress_bar.maximum() == 100
    assert window.progress_bar.value() == 0
    assert window.stem_checkboxes["drums"].isEnabled()
    window.stem_checkboxes["drums"].setChecked(True)
    assert window.separate_button.isEnabled()
    window.separate_button.click()
    assert fake_factory.created[1].args[0].input_path == str(source)
    assert "drums" in fake_factory.created[1].args[0].stems


@pytest.mark.parametrize("context_menu", [False, True])
def test_only_checked_tracks_are_started_in_list_order(
    qtbot, settings, tmp_path, synth_wav, fake_factory, context_menu
):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    paths = [tmp_path / f"song {number}.wav" for number in range(4)]
    for path in paths:
        path.write_bytes(Path(synth_wav).read_bytes())
    window.add_files(list(map(str, paths[:3])))
    window.output_edit.setText(str(tmp_path / "out"))
    assert not window.separate_button.isEnabled()


    window.file_list.item(2).setCheckState(Qt.CheckState.Checked)
    window.file_list.item(0).setCheckState(Qt.CheckState.Checked)
    window.file_list.setCurrentRow(1)
    if context_menu:
        window.file_list.customContextMenuRequested.emit(QPoint(2, 2))
        window._separate_selected_action.trigger()
        window._file_context_menu.hide()
    else:
        window.separate_button.click()
    first, = fake_factory.created
    assert first.args[0].input_path == str(paths[0])
    window.open_file(str(paths[3]))
    first.failed.emit("test error")
    assert window._run.phase.name == "DRAINING"
    assert fake_factory.created == [first]
    first.finished.emit()
    second = fake_factory.created[1]
    assert window._run.phase.name == "WORKING"
    assert second.args[0].input_path == str(paths[2])
    second.failed.emit("test error")
    second.finished.emit()
    assert window._run.phase.name == "IDLE"
    assert len(fake_factory.created) == 2
    assert window.file_list.count() == 4
    assert not window.separate_button.isEnabled()


@pytest.mark.parametrize("answer", [QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No])
def test_output_dialog_opens_folder_only_for_yes(qtbot, settings, tmp_path, monkeypatch, answer):
    window = _make_window(qtbot, settings)
    window.show()
    opened = []
    monkeypatch.setattr(window, "_open_folder", opened.append)
    window._offer_open_folder(str(tmp_path))
    dialog, = window.findChildren(QMessageBox)
    assert dialog.isVisible()
    qtbot.mouseClick(dialog.button(answer), Qt.MouseButton.LeftButton)
    assert opened == ([str(tmp_path)] if answer == QMessageBox.StandardButton.Yes else [])
    assert not dialog.isVisible()


def test_on_cancelled_removes_only_run_partials(
    qtbot, settings, tmp_path, fake_factory
):
    """Cancelling deletes files created during the run, never pre-existing ones."""
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    preexisting = output_dir / "previous_song.wav"
    preexisting.write_bytes(b"keep me")

    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    audio = tmp_path / "song.wav"
    audio.write_bytes(b"")
    _check_file(window, audio)
    window.output_edit.setText(str(output_dir))
    window.start_separation()

    workspace = Path(window._run.context.workspace)
    workspace_partial = workspace / "song_vocals.part.wav"
    workspace_partial.write_bytes(b"half written")
    partial = output_dir / "unrelated.part.wav"
    partial.write_bytes(b"half written")

    window.on_cancelled()
    fake_factory.created[0].finished.emit()

    assert workspace.exists() is False
    assert partial.exists() is True
    assert preexisting.read_bytes() == b"keep me"
    window.on_cancelled()
    assert preexisting.read_bytes() == b"keep me"


def test_queue_keeps_order_and_results_after_failure(
    qtbot, settings, tmp_path, synth_wav, fake_factory, monkeypatch, qapp
):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    files = [tmp_path / f"morceau {index}.wav" for index in range(4)]
    for path in files:
        path.write_bytes(Path(synth_wav).read_bytes())
    settings.default_stems = ["vocals"]
    window.stem_checkboxes["vocals"].setChecked(True)
    output = tmp_path / "out"
    window.output_edit.setText(str(output))
    offered = []
    monkeypatch.setattr(window, "_offer_open_folder", offered.append)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (list(map(str, files[:3])), ""))
    window.open_button.click()
    assert window.file_list.count() == 3
    assert fake_factory.created == []
    window.file_list.setCurrentRow(1)
    window.remove_file_button.click()
    assert window.file_list.count() == 2
    for row in range(window.file_list.count()):
        window.file_list.item(row).setCheckState(Qt.CheckState.Checked)
    window.start_separation()
    first = fake_factory.created[0]
    assert first.args[0].input_path == str(files[0])
    window.output_edit.setText(str(tmp_path / "changed"))
    window.stem_checkboxes["vocals"].setChecked(False)
    assert window.add_files([str(files[3])]) == ([str(files[3])], [])
    first_stem = output / "première piste.wav"
    first_stem.write_bytes(Path(synth_wav).read_bytes())
    first.completed.emit([str(first_stem)])
    assert len(fake_factory.created) == 1 and offered == []
    first.finished.emit()
    second = fake_factory.created[1]
    assert second.args[0].input_path == str(files[2])
    assert second.args[0].output_dir == str(output)
    assert "vocals" in second.args[0].stems
    second.failed.emit("test error")
    assert len(fake_factory.created) == 2
    second.finished.emit()
    assert len(fake_factory.created) == 2
    window.file_list.item(2).setCheckState(Qt.CheckState.Checked)
    window.output_edit.setText(str(output))
    window.stem_checkboxes["vocals"].setChecked(True)
    window.start_separation()
    third = fake_factory.created[2]
    assert third.args[0].input_path == str(files[3])
    third.completed.emit([str(output / "lastStem.wav")])
    third.finished.emit()
    assert offered == [str(output), str(output)]
    window.file_list.setCurrentRow(0)
    assert not _chopper_buttons(window)
    original_row = window._results_panel.original_row
    row, = [row for row in window.findChildren(ResultRow) if row is not original_row]
    assert row.audio_path == first_stem
    assert row.name_label.text() == first_stem.name
    assert row.drag_handle.text() == ""
    dragged = []

    def capture_drag(drag, _actions):
        dragged.extend(drag.mimeData().urls())
        return Qt.DropAction.IgnoreAction

    monkeypatch.setattr(QDrag, "exec", capture_drag)
    origin = QPoint(2, 2)
    qtbot.mousePress(row.drag_handle, Qt.MouseButton.LeftButton, pos=origin)
    qtbot.mouseMove(row.drag_handle, origin + QPoint(QApplication.startDragDistance() + 1, 0))
    qtbot.mouseRelease(row.drag_handle, Qt.MouseButton.LeftButton, pos=origin)
    assert dragged == [QUrl.fromLocalFile(str(first_stem))]
    assert not window.remove_file_button.isEnabled()
    try:
        window.apply_language("fr")
        assert "Terminé" in window.file_list.item(0).text()
        assert "Échec" in window.file_list.item(1).text()
        assert row.drag_handle.toolTip() == "Glisser ce fichier audio vers une autre application"
    finally:
        i18n.install_translators(qapp, "en")


@pytest.mark.parametrize("close", [False, True])
def test_queue_stops_without_discarding_late_publication(
    qtbot, settings, tmp_path, synth_wav, fake_factory, close
):
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    first, second = tmp_path / "first.wav", tmp_path / "second.wav"
    for path in (first, second):
        path.write_bytes(Path(synth_wav).read_bytes())
    window.add_files([str(first), str(second)])
    for row in range(window.file_list.count()):
        window.file_list.item(row).setCheckState(Qt.CheckState.Checked)
    window.output_edit.setText(str(tmp_path / "out"))
    window.show()
    window.start_separation()
    worker = fake_factory.created[0]
    if close:
        window.close()
        assert window.isVisible()
        assert window.receive_files([str(second)]) == {
            "status": "closing", "added": [], "rejected": [str(second)],
        }
    else:
        window.cancel_separation()
    assert worker.cancel_calls == 1
    assert window.file_list.count() == 2
    published = tmp_path / "out" / "songStem.wav"
    published.write_bytes(Path(synth_wav).read_bytes())
    worker.completed.emit([str(published)])
    worker.finished.emit()
    assert len(fake_factory.created) == 1
    assert "Done" in window.file_list.item(0).text()
    assert published.is_file()
    if close:
        assert not window.isVisible()


def test_queue_preserves_filesystem_resolution_of_parent_after_symlink(
    qtbot, settings, tmp_path, synth_wav, fake_factory
):
    root = tmp_path / "real"
    (root / "sub").mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(root / "sub", target_is_directory=True)
    (root / "voix.wav").write_bytes(Path(synth_wav).read_bytes())
    window = _make_window(qtbot, settings, worker_factory=fake_factory)
    source = str(alias / ".." / "voix.wav")
    assert window.add_files([source]) == ([source], [])
    window.file_list.item(0).setCheckState(Qt.CheckState.Checked)
    window.output_edit.setText(str(alias / ".." / "out"))
    window.start_separation()
    context = fake_factory.created[0].args[0]
    assert Path(context.input_path).samefile(root / "voix.wav")
    assert Path(context.output_dir).samefile(root / "out")


def test_queue_drop_rejects_directories_and_never_accepts_move(
    qtbot, settings, tmp_path, synth_wav
):
    window = _make_window(qtbot, settings)
    directory = tmp_path / "archive.wav"
    directory.mkdir()
    file = tmp_path / "audio.wav"
    file.write_bytes(Path(synth_wav).read_bytes())
    mime = QMimeData()

    def drop(path, actions):
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        event = QDropEvent(QPointF(5, 5), actions, mime, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
        window.drop_zone.dropEvent(event)
        return event

    assert not drop(directory, Qt.DropAction.CopyAction).isAccepted()
    assert not drop(file, Qt.DropAction.MoveAction).isAccepted()
    assert window.file_list.count() == 0
    event = drop(file, Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)
    assert event.isAccepted() and event.dropAction() == Qt.DropAction.CopyAction
    assert window.file_list.count() == 1


def test_original_and_result_share_preview(qtbot, settings, tmp_path, synth_wav):
    class Preview(QObject):
        changed = Signal()
        failed = Signal(str)
        playing_path = ""

        def toggle(self, path):
            self.playing_path = "" if self.playing_path == path else path
            self.changed.emit()

        def stop(self):
            self.playing_path = ""
            self.changed.emit()

    original = tmp_path / "Été original.wav"
    stem = tmp_path / "Été_vocals.wav"
    for path in (original, stem):
        path.write_bytes(Path(synth_wav).read_bytes())
    window = MainWindow(settings=settings, preview_factory=Preview)
    qtbot.addWidget(window)
    window.open_file(str(original))
    window.on_finished([str(stem.with_suffix(".mp3")), str(stem)])
    panel = window._results_panel
    result, = [row for row in window.findChildren(ResultRow) if row is not panel.original_row]
    assert panel.original_row.parentWidget() is window.drop_zone
    assert result.parentWidget() is panel.area.widget()
    assert result.audio_path == stem
    panel.original_row.name_label.click()
    assert panel.original_row.play_button.accessibleName() == "Pause"
    assert result.play_button.accessibleName() == "Play"
    result.play_button.click()
    assert panel.original_row.play_button.accessibleName() == "Play"
    assert result.play_button.accessibleName() == "Pause"
    result.name_label.click()
    assert result.play_button.accessibleName() == "Play"
    result.name_label.click()
    assert result.play_button.accessibleName() == "Pause"
    panel._preview.stop()
    assert result.play_button.accessibleName() == "Play"
    panel._preview.failed.emit("backend error")
    assert window.status_label.text() == window.tr("Audio playback failed: {message}").format(
        message="backend error"
    )
    stem.unlink()
    result.name_label.click()
    assert "Audio playback failed" in window.status_label.text()
    panel.original_row.play_button.click()
    assert panel._preview.playing_path == str(original)
    window.remove_file_button.click()
    assert panel._preview.playing_path == ""


def test_original_cannot_be_dropped_back_into_its_window(
    qtbot, settings, tmp_path, synth_wav, monkeypatch
):
    wav = tmp_path / "original.wav"
    wav.write_bytes(Path(synth_wav).read_bytes())
    window = _make_window(qtbot, settings)
    window.open_file(str(wav))
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(wav))])
    event = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, mime,
                       Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    monkeypatch.setattr(QDropEvent, "source", lambda _: window)
    window.drop_zone.dropEvent(event)
    assert not event.isAccepted()
    assert window.file_list.count() == 1
