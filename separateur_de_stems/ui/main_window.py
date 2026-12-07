"""Main application window.

A compact single-window interface composing the drag and drop zone, the stem
selection, the output directory picker, the progress/history widgets and the
menu bar. Separation runs in a ``SeparationWorker`` thread; the window only
bridges its signals to the widgets and never blocks the event loop.

The window deliberately holds no separation or export logic: the worker stages
and publishes complete deliverables before reporting their final paths.
"""

import os
import shutil
import tempfile
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum, auto
from html import escape
from pathlib import Path

from PySide6.QtCore import QEvent, QProcess, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from separateur_de_stems.core.models import is_supported_audio, missing_assets_by_stem
from separateur_de_stems.ui import i18n
from separateur_de_stems.ui.drop_zone import DropZone
from separateur_de_stems.ui.paths import default_output_dir, resolve_model_dir
from separateur_de_stems.ui.result_row import ResultRow
from separateur_de_stems.ui.run_context import RunContext
from separateur_de_stems.ui.settings import Settings
from separateur_de_stems.ui.settings_dialog import SettingsDialog
from separateur_de_stems.ui.worker import SeparationWorker

__all__ = ["MainWindow"]

_CANONICAL_STEMS = ("vocals", "instrumental", "drums", "bass", "guitar", "piano")


class _AudioItem(QListWidgetItem):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.state = "pending"
        self.outputs: list[str] = []
        self.setCheckState(Qt.CheckState.Unchecked)
        self.setToolTip(f"<qt>{escape(path)}</qt>")


@dataclass(frozen=True)
class _Batch:
    output_dir: str
    model_dir: str
    stems: frozenset[str]
    remaining: deque[_AudioItem]


class _RunPhase(Enum):
    IDLE = auto()
    WORKING = auto()  # The worker owns both separation and export.
    DRAINING = auto()
    CANCELLING = auto()
    CANCEL_DRAINING = auto()
    CLOSING = auto()
    CLOSE_DRAINING = auto()
    CLOSED = auto()
    EXPORT_LOCKED = auto()  # Existing non-cancellable export control presentation.

    @property
    def busy(self) -> bool:
        return self not in {_RunPhase.IDLE, _RunPhase.CLOSED}

    @property
    def closing(self) -> bool:
        return self in {_RunPhase.CLOSING, _RunPhase.CLOSE_DRAINING, _RunPhase.CLOSED}

    @property
    def stopping(self) -> bool:
        return self in {
            _RunPhase.CANCELLING, _RunPhase.CANCEL_DRAINING,
            _RunPhase.CLOSING, _RunPhase.CLOSE_DRAINING,
        }

    @property
    def terminal(self) -> bool:
        return self in {_RunPhase.DRAINING, _RunPhase.CANCEL_DRAINING, _RunPhase.CLOSE_DRAINING}

    @property
    def shows_cancel(self) -> bool:
        return self.busy and self is not _RunPhase.EXPORT_LOCKED


@dataclass(frozen=True)
class _RunState:
    phase: _RunPhase = _RunPhase.IDLE
    batch: _Batch | None = None
    worker: SeparationWorker | None = None
    item: _AudioItem | None = None
    context: RunContext | None = None
    published: bool = False


class MainWindow(QMainWindow):
    """Single-window front-end for the stem separator."""

    def __init__(self, settings: Settings | None = None, worker_factory=None, asset_checker=None,
                 *, preview_factory=None):
        super().__init__()
        self._settings = settings if settings is not None else Settings()
        self._worker_factory = worker_factory or self._default_worker_factory
        self._asset_checker = asset_checker or missing_assets_by_stem
        self._preview_factory = preview_factory
        self._preview = None
        self.original_row: ResultRow | None = None
        self._run = _RunState()
        self._status_renderer: Callable[[], str] | None = None

        self.setWindowTitle(self.tr("Stem Separator"))
        self._build_menu()
        self._build_ui()
        self._restore_settings()
        self._refresh_stem_availability()
        self._update_controls()

    # -- construction -----------------------------------------------------

    def _build_menu(self) -> None:
        self._file_menu = self.menuBar().addMenu(self.tr("File"))

        self._open_action = self._file_menu.addAction(self.tr("Open…"))
        self._open_action.triggered.connect(self._choose_input_file)

        self._file_menu.addSeparator()
        self._quit_action = self._file_menu.addAction(self.tr("Quit"))
        self._quit_action.setShortcut("Ctrl+Q")
        self._quit_action.triggered.connect(self.close)

        self._edit_menu = self.menuBar().addMenu(self.tr("Edit"))
        self._settings_action = self._edit_menu.addAction(self.tr("Settings…"))
        self._settings_action.triggered.connect(self.open_settings)

        self._help_menu = self.menuBar().addMenu(self.tr("Help"))
        self._about_action = self._help_menu.addAction(self.tr("About"))
        self._about_action.triggered.connect(self._show_about)

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("workspace")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(7)

        self.drop_zone = DropZone(central, add_files=self.add_files)
        self.drop_zone.setObjectName("dropZone")
        self.drop_zone.fileRejected.connect(self._on_file_rejected)
        layout.addWidget(self.drop_zone)

        self.open_button = QPushButton(self.tr("Open…"), central)
        self.open_button.clicked.connect(self._choose_input_file)
        layout.addWidget(self.open_button)

        self.file_list = QListWidget(central)
        self.file_list.setMinimumHeight(64)
        self.file_list.currentItemChanged.connect(self._on_file_selected)
        self.file_list.itemChanged.connect(self._update_controls)
        self.file_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_list.customContextMenuRequested.connect(self._show_file_context_menu)
        self._file_context_menu = QMenu(self.file_list)
        self._separate_selected_action = self._file_context_menu.addAction(self.tr("Separate"))
        self._separate_selected_action.triggered.connect(self.start_separation)
        layout.addWidget(self.file_list)
        self.remove_file_button = QPushButton(self.tr("Remove pending file"), central)
        self.remove_file_button.clicked.connect(self._remove_pending_file)
        self.remove_file_button.setEnabled(False)
        layout.addWidget(self.remove_file_button)

        self.stems_label = QLabel(self.tr("Stems to extract"), central)
        layout.addWidget(self.stems_label)

        self.stem_checkboxes: dict[str, QCheckBox] = {}
        stems_layout = QHBoxLayout()
        for stem in _CANONICAL_STEMS:
            checkbox = QCheckBox(self._stem_label(stem), central)
            checkbox.stateChanged.connect(self._update_controls)
            self.stem_checkboxes[stem] = checkbox
            stems_layout.addWidget(checkbox)
        layout.addLayout(stems_layout)

        self.output_label = QLabel(self.tr("Output folder"), central)
        layout.addWidget(self.output_label)

        output_layout = QHBoxLayout()
        self.output_edit = QLineEdit(central)
        self.output_edit.textChanged.connect(self._update_controls)
        output_layout.addWidget(self.output_edit)

        self.choose_button = QPushButton(self.tr("Choose…"), central)
        self.choose_button.clicked.connect(self._choose_output_dir)
        output_layout.addWidget(self.choose_button)
        layout.addLayout(output_layout)

        self.separate_button = QPushButton(self.tr("Separate"), central)
        self.separate_button.setObjectName("separateAction")
        self.separate_button.clicked.connect(self._on_separate_clicked)
        layout.addWidget(self.separate_button)

        self.progress_bar = QProgressBar(central)
        self.progress_bar.setRange(0, 100)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("", central)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self._results_area = QScrollArea(central)
        self._results_area.setWidgetResizable(True)
        self._results_area.setMinimumHeight(116)
        self._results_widget = QWidget()
        self._results_layout = QVBoxLayout(self._results_widget)
        self._results_layout.setContentsMargins(0, 0, 3, 0)
        self._results_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._results_area.setWidget(self._results_widget)
        self._results_area.hide()
        layout.addWidget(self._results_area)

        self.log_view = QPlainTextEdit(central)
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(60)
        layout.addWidget(self.log_view)

        self.setCentralWidget(central)
        self.resize(560, 480)

    def _restore_settings(self) -> None:
        default_output = self._settings.output_dir or default_output_dir()
        self.output_edit.setText(default_output)

        enabled = set(self._settings.default_stems)
        for stem, checkbox in self.stem_checkboxes.items():
            checkbox.setChecked(stem in enabled)

    # -- public API -------------------------------------------------------

    def open_file(self, path: str) -> None:
        """Add one path through the same queue as a batch of paths."""
        self.add_files([path])

    def add_files(self, paths: list[str]) -> tuple[list[str], list[str]]:
        """Queue readable audio paths and report rejected paths to the caller."""
        if self._run.phase.closing:
            return [], list(paths)
        added, rejected = [], []
        for raw_path in paths:
            if not self._is_supported(raw_path):
                rejected.append(raw_path)
                self._on_file_rejected(raw_path)
                continue
            path = str(Path(raw_path).absolute())
            if not self._readable_file(path):
                rejected.append(raw_path)
                self._log(self.tr("Input file is not readable: {path}").format(path=path))
                continue
            item = _AudioItem(path)
            if self._run.phase.busy:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            self._update_item(item)
            self.file_list.addItem(item)
            if not self._run.phase.busy or self.file_list.currentItem() is None:
                self.file_list.setCurrentItem(item)
            self._log(self.tr("Selected file: {name}").format(name=Path(path).name))
            added.append(raw_path)
        self._update_controls()
        return added, rejected

    def current_file(self) -> str | None:
        item = self.file_list.currentItem()
        return item.path if item is not None else None

    def receive_files(self, paths: list[str]) -> dict:
        if self._run.phase.closing:
            return {"status": "closing", "added": [], "rejected": paths}
        added, rejected = self.add_files(paths)
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        return {"status": "ok", "added": added, "rejected": rejected}

    def selected_stems(self) -> set[str]:
        return {
            stem
            for stem, checkbox in self.stem_checkboxes.items()
            if checkbox.isChecked() and checkbox.isEnabled()
        }

    def _refresh_stem_availability(self) -> None:
        self._availability_error = None
        try:
            model_dir = resolve_model_dir(self._settings.model_dir)
            missing = self._asset_checker(model_dir)
        except (OSError, ValueError) as error:
            self._availability_error = str(error)
            missing = {stem: (str(error),) for stem in _CANONICAL_STEMS}
        for stem, checkbox in self.stem_checkboxes.items():
            unavailable = missing.get(stem)
            checkbox.setEnabled(not unavailable)
            checkbox.setToolTip(
                self.tr("Missing model files: {files}").format(files=", ".join(unavailable))
                if unavailable else ""
            )
        self._update_controls()

    def start_separation(self) -> None:
        if self._run.phase.busy or self._run.phase.closing:
            return
        self._refresh_stem_availability()
        if self._availability_error:
            self.on_failed(self._availability_error)
            return
        stems = self.selected_stems()
        output_dir = self.output_edit.text().strip()
        remaining = deque(self._checked_files())
        if not remaining or not stems or not output_dir:
            return

        try:
            destination = str(Path(output_dir).resolve())
        except (OSError, RuntimeError, ValueError) as error:
            self.on_failed(str(error))
            return
        self._settings.output_dir = destination
        batch = _Batch(destination, resolve_model_dir(self._settings.model_dir),
                       frozenset(stems), remaining)
        self._transition_run(phase=_RunPhase.WORKING, batch=batch, published=False)
        self._advance_batch()

    def _advance_batch(self) -> None:
        batch = self._run.batch
        while batch.remaining and not self._run.phase.stopping:
            item = batch.remaining.popleft()
            self._transition_run(phase=_RunPhase.WORKING, item=item)
            self._set_item_state("active")
            if self._start_item(item.path, batch):
                return
            self._transition_run(item=None)
        offer_folder = self._run.published and not self._run.phase.stopping
        self._transition_run(phase=_RunPhase.IDLE, batch=None, published=False)
        if offer_folder:
            self._offer_open_folder(batch.output_dir)

    def _start_item(self, input_path: str, batch: _Batch) -> bool:
        error = self._validate_run_paths(input_path, batch.output_dir, batch.model_dir)
        if error:
            self.on_failed(error)
            return False

        try:
            workspace = tempfile.mkdtemp(prefix=".stem-separator-", dir=batch.output_dir)
        except OSError as error:
            self.on_failed(str(error))
            return False
        context = RunContext(
            input_path=input_path,
            output_dir=batch.output_dir,
            model_dir=batch.model_dir,
            stems=batch.stems,
            workspace=workspace,
        )
        self._transition_run(context=context)

        try:
            worker = self._worker_factory(context)
            worker.progress.connect(self.on_progress)
            worker.completed.connect(self.on_finished)
            worker.failed.connect(self.on_failed)
            worker.cancelled.connect(self.on_cancelled)
            worker.finished.connect(self._on_thread_finished)

            self._transition_run(worker=worker)
            self.progress_bar.setValue(0)
            self._log(self._set_status(lambda: self.tr("Starting separation…")))
            worker.start()
        except Exception as error:  # noqa: BLE001
            if self._run.worker is not None:
                self._run.worker.deleteLater()
            self._cleanup_workspace()
            self._transition_run(worker=None, context=None)
            self.on_failed(str(error))
            return False
        return True

    def cancel_separation(self) -> None:
        self._request_run_stop(closing=False)

    def _request_run_stop(self, *, closing: bool) -> None:
        run = self._run
        if closing:
            phase = _RunPhase.CLOSE_DRAINING if run.phase.terminal else _RunPhase.CLOSING
        else:
            phase = _RunPhase.CANCEL_DRAINING if run.phase.terminal else _RunPhase.CANCELLING
        if run.batch is None or run.phase.stopping:
            if closing and not run.phase.closing:
                self._transition_run(phase=phase)
            return
        run.batch.remaining.clear()
        self._transition_run(phase=phase)
        if not run.phase.terminal:
            self.progress_bar.setRange(0, 0)
            self._set_status(lambda: self.tr("Cancelling…"))
        if run.worker is not None:
            run.worker.request_cancel()

    # -- slots ------------------------------------------------------------

    def on_progress(self, percent: int, message: str) -> None:
        if self._run.phase.stopping:
            return
        self.progress_bar.setValue(int(percent))
        if message:
            self._set_status(lambda: message)

    def on_finished(self, exported: list[str]) -> None:
        self._mark_terminal()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_status(lambda: self.tr("Done"))
        for path in exported:
            self._log(path)
        item = self._run.item
        if item is not None:
            item.outputs = list(exported)
            self._transition_run(published=True)
            self._set_item_state("done")
            if self.file_list.currentItem() is not item:
                self.file_list.setCurrentItem(item)
                return
        self._show_results(exported)

    def on_failed(self, message: str) -> None:
        self._mark_terminal()
        if self.progress_bar.maximum() == 0:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
        details = self._set_status(
            lambda: self.tr("Error: {message}").format(
                message=message or self.tr("No error details were provided; consult the application log.")
            )
        )
        self._log(details)
        self._set_item_state("failed")

    def on_cancelled(self) -> None:
        self._mark_terminal()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._log(self._set_status(lambda: self.tr("Cancelled")))
        self._set_item_state("cancelled")
        if self._run.item is not None and not self._run.phase.closing:
            self.file_list.setCurrentItem(self._run.item)

    def open_settings(self) -> None:
        """Open the settings dialog and persist accepted values.

        A language change is applied live through ``apply_language`` so the
        window, menus and dialogs switch without a restart.
        """
        if self._run.phase.busy:
            return
        dialog = SettingsDialog(self._settings, parent=self, output_dir=self.output_edit.text())
        dialog.languageChanged.connect(self.apply_language)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.output_edit.setText(self._settings.output_dir or default_output_dir())
        self._refresh_stem_availability()

    def apply_language(self, setting: str) -> None:
        """Persist ``setting`` and install the matching translators.

        The translators are installed on the running application; Qt then
        sends a ``LanguageChange`` event to every widget, which triggers
        ``retranslate_ui`` through ``changeEvent``. The explicit call keeps
        the window consistent when no event loop is running.
        """
        self._settings.language = setting
        self._settings.sync()
        app = QApplication.instance()
        if app is not None:
            i18n.install_translators(app, setting)
        self.retranslate_ui()

    # -- translation ------------------------------------------------------

    def retranslate_ui(self) -> None:
        """Reapply every translated string after a language change.

        Safe to call when the widgets do not exist yet: each block runs only
        when the attribute has been built.
        """
        self.setWindowTitle(self.tr("Stem Separator"))
        self._retranslate_menu()
        self._retranslate_widgets()
        if self._status_renderer is not None:
            self.status_label.setText(self._status_renderer())

    def _retranslate_menu(self) -> None:
        if hasattr(self, "_file_menu"):
            self._file_menu.setTitle(self.tr("File"))
            self._open_action.setText(self.tr("Open…"))
            self._quit_action.setText(self.tr("Quit"))
            self._edit_menu.setTitle(self.tr("Edit"))
            self._settings_action.setText(self.tr("Settings…"))
            self._help_menu.setTitle(self.tr("Help"))
            self._about_action.setText(self.tr("About"))

    def _retranslate_widgets(self) -> None:
        if hasattr(self, "drop_zone"):
            self.drop_zone.retranslate_ui()
        if hasattr(self, "open_button"):
            self.open_button.setText(self.tr("Open…"))
        if hasattr(self, "stems_label"):
            self.stems_label.setText(self.tr("Stems to extract"))
        if hasattr(self, "stem_checkboxes"):
            for stem, checkbox in self.stem_checkboxes.items():
                checkbox.setText(self._stem_label(stem))
        if hasattr(self, "output_label"):
            self.output_label.setText(self.tr("Output folder"))
        if hasattr(self, "choose_button"):
            self.choose_button.setText(self.tr("Choose…"))
        if hasattr(self, "separate_button"):
            self._set_button_label()
            self._separate_selected_action.setText(self.tr("Separate"))
        if hasattr(self, "remove_file_button"):
            self.remove_file_button.setText(self.tr("Remove pending file"))
            for row in range(self.file_list.count()):
                self._update_item(self.file_list.item(row))
        if hasattr(self, "_results_layout"):
            for index in range(self._results_layout.count()):
                self._results_layout.itemAt(index).widget().retranslate_ui()
        if self.original_row is not None:
            self.original_row.retranslate_ui()

    def _set_status(self, render: Callable[[], str]) -> str:
        self._status_renderer = render
        text = render()
        self.status_label.setText(text)
        return text

    def _set_button_label(self) -> None:
        """Refresh the separate/cancel button for the current run state."""
        if self._run.phase.shows_cancel:
            self.separate_button.setText(self.tr("Cancel"))
        else:
            self.separate_button.setText(self.tr("Separate"))

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate_ui()
        super().changeEvent(event)

    # -- helpers ----------------------------------------------------------

    def _checked_files(self):
        for row in range(self.file_list.count()):
            item = self.file_list.item(row)
            if item.state in {"pending", "cancelled"} and item.checkState() == Qt.CheckState.Checked:
                yield item

    def _show_file_context_menu(self, position) -> None:
        if self.file_list.itemAt(position) is not None:
            self._file_context_menu.popup(self.file_list.viewport().mapToGlobal(position))

    def _update_item(self, item: _AudioItem) -> None:
        states = {
            "pending": self.tr("Pending"),
            "active": self.tr("In progress"),
            "done": self.tr("Done"),
            "failed": self.tr("Failed"),
            "cancelled": self.tr("Cancelled"),
        }
        item.setText(f"{Path(item.path).name} — {states[item.state]}")

    def _set_item_state(self, state: str) -> None:
        if (item := self._run.item) is not None:
            item.state = state
            if state in {"done", "failed"}:
                item.setData(Qt.ItemDataRole.CheckStateRole, None)
            self._update_item(item)
            self._update_controls()

    def _on_file_selected(self, item, _previous) -> None:
        if self._preview is not None:
            self._preview.stop()
        self.drop_zone.set_file(item.path if item is not None else None)
        if self.original_row is not None:
            self.original_row.hide()
            self.original_row.setParent(None)
            self.original_row.deleteLater()
        self.original_row = None
        self.drop_zone.label.setVisible(item is None)
        if item is not None:
            self.original_row = self._audio_row(Path(item.path), self.drop_zone, "original")
            self.drop_zone.layout().addWidget(self.original_row)
        self._show_results(item.outputs if item is not None else [])
        self._update_controls()

    def _remove_pending_file(self) -> None:
        item = self.file_list.currentItem()
        if not self._run.phase.busy and item is not None and item.state in {"pending", "cancelled"}:
            self.file_list.takeItem(self.file_list.row(item))
            self._update_controls()

    def _show_results(self, exported: list[str]) -> None:
        while self._results_layout.count():
            row = self._results_layout.takeAt(0).widget()
            row.setParent(None)
            row.deleteLater()
        for filename in exported:
            path = Path(filename)
            if path.suffix.lower() != ".wav":
                continue
            stem = path.stem.rsplit("_", 1)[-1].lower()
            row = self._audio_row(path, self._results_widget, stem)
            self._results_layout.addWidget(row)
        self._results_area.setVisible(bool(self._results_layout.count()))

    def _audio_row(self, path: Path, parent: QWidget, stem: str) -> ResultRow:
        row = ResultRow(path, parent, stem=stem)
        row.play_requested.connect(self._toggle_preview)
        if self._preview and self._preview.playing_path == str(row.audio_path):
            row.set_playing(True)
        return row

    def _toggle_preview(self, path: str) -> None:
        if not self._readable_file(path):
            self._preview_failed(self.tr("Input file is not readable: {path}").format(path=path))
            return
        if self._preview is None:
            try:
                if self._preview_factory is None:
                    from separateur_de_stems.ui.audio_preview import AudioPreview

                    self._preview_factory = AudioPreview
                self._preview = self._preview_factory(self)
            except (ImportError, OSError, RuntimeError) as error:
                self._preview_failed(str(error))
                return
            self._preview.changed.connect(self._refresh_preview)
            self._preview.failed.connect(self._preview_failed)
        self._preview.toggle(path)

    def _refresh_preview(self) -> None:
        for row in self.findChildren(ResultRow):
            row.set_playing(str(row.audio_path) == self._preview.playing_path)

    def _preview_failed(self, message: str) -> None:
        details = self._set_status(
            lambda: self.tr("Audio playback failed: {message}").format(message=message)
        )
        self._log(details)

    def _send_to_chopper(self, wav_path: Path) -> None:
        """Retained for future reuse; no interface control calls this method."""
        try:
            available = wav_path.is_file() and os.access(wav_path, os.R_OK)
        except OSError:
            available = False
        if not available:
            message = self._set_status(
                lambda: self.tr("The WAV file is no longer available: {name}").format(name=wav_path.name)
            )
        elif not (program := shutil.which("chopper")):
            message = self._set_status(lambda: self.tr("The chopper command was not found in PATH."))
        else:
            started, _ = QProcess.startDetached(os.path.abspath(program), [str(wav_path)])
            if started:
                return
            message = self._set_status(lambda: self.tr("Could not start chopper."))
        self._log(message)

    def _default_worker_factory(self, context: RunContext):
        return SeparationWorker(context)

    def _on_separate_clicked(self) -> None:
        if self._run.phase.busy:
            self.cancel_separation()
        else:
            self.start_separation()

    def _choose_input_file(self) -> None:
        start_dir = self._settings.last_input_dir or ""
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            self.tr("Open audio files"),
            start_dir,
            self.tr("Audio files (*.wav *.flac *.mp3 *.aif *.aiff *.m4a)"),
        )
        if paths:
            self.add_files(paths)
            self._settings.last_input_dir = os.path.dirname(paths[0])

    def _choose_output_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, self.tr("Choose output folder"), self.output_edit.text()
        )
        if path:
            self.output_edit.setText(path)

    def _on_file_rejected(self, payload: str) -> None:
        self._log(self.tr("Unsupported file: {name}").format(
            name=os.path.basename(payload)
        ))

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            self.tr("About"),
            self.tr("Stem Separator"),
        )

    def _offer_open_folder(self, folder: str) -> None:
        """Ask, without blocking, whether to reveal the output folder."""
        if not folder:
            return
        box = QMessageBox(self)
        box.setWindowTitle(self.tr("Open output folder?"))
        box.setText(self.tr("Open the output folder?"))
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        box.accepted.connect(lambda: self._open_folder(folder))
        box.open()

    @staticmethod
    def _open_folder(folder: str) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _transition_run(self, **changes) -> None:
        previous = self._run.phase
        self._run = replace(self._run, **changes)
        phase = self._run.phase
        if previous.busy != phase.busy:
            self._sync_run_controls()
        elif previous.shows_cancel != phase.shows_cancel or previous.stopping != phase.stopping:
            self._set_button_label()
            self._update_controls()

    def _mark_terminal(self) -> None:
        phase = {
            _RunPhase.WORKING: _RunPhase.DRAINING,
            _RunPhase.CANCELLING: _RunPhase.CANCEL_DRAINING,
            _RunPhase.CLOSING: _RunPhase.CLOSE_DRAINING,
        }.get(self._run.phase)
        if phase is not None:
            self._transition_run(phase=phase)

    def _sync_run_controls(self) -> None:
        running = self._run.phase.busy
        for row in range(self.file_list.count()):
            item = self.file_list.item(row)
            if item.state in {"pending", "cancelled"}:
                flags = item.flags()
                if running:
                    flags &= ~Qt.ItemFlag.ItemIsUserCheckable
                else:
                    flags |= Qt.ItemFlag.ItemIsUserCheckable
                item.setFlags(flags)
        self._set_button_label()
        self.output_edit.setEnabled(not running)
        self.choose_button.setEnabled(not running)
        self._settings_action.setEnabled(not running)
        if running:
            for checkbox in self.stem_checkboxes.values():
                checkbox.setEnabled(False)
        else:
            self._refresh_stem_availability()
        self._update_controls()

    def _on_thread_finished(self) -> None:
        worker = self._run.worker
        if worker is not None and not self._run.phase.terminal:
            self.on_failed(self.tr("Error: worker stopped without a terminal result"))
        self._cleanup_workspace()
        self._transition_run(worker=None, context=None, item=None)
        if worker is not None:
            worker.deleteLater()
        if self._run.phase.closing:
            self._transition_run(batch=None, published=False)
            self.close()
        elif self._run.batch is not None:
            self._advance_batch()

    def _cleanup_workspace(self) -> None:
        context = self._run.context
        if context is not None:
            shutil.rmtree(context.workspace, ignore_errors=True)

    @staticmethod
    def _readable_file(path: str) -> bool:
        try:
            return Path(path).is_file() and os.access(path, os.R_OK)
        except (OSError, ValueError):
            return False

    def _validate_run_paths(
        self, input_path: str, output_dir: str, model_dir: str
    ) -> str | None:
        if not self._readable_file(input_path):
            return self.tr("Input file is not readable: {path}").format(path=input_path)
        destination = Path(output_dir)
        try:
            destination.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            return f"Output folder cannot be created: {error}"
        if not destination.is_dir() or not os.access(destination, os.W_OK):
            return f"Output folder is not writable: {output_dir}"
        models = Path(model_dir)
        if not models.is_dir() or not os.access(models, os.R_OK):
            return f"Model folder is not readable: {model_dir}"
        return None

    def closeEvent(self, event) -> None:
        if self._run.worker is not None:
            self._request_run_stop(closing=True)
            event.ignore()
            return
        if not self._run.phase.closing:
            self._transition_run(phase=_RunPhase.CLOSED)
        if self._preview is not None:
            self._preview.stop()
        event.accept()

    def _update_controls(self) -> None:
        phase = self._run.phase
        if hasattr(self, "remove_file_button"):
            item = self.file_list.currentItem()
            removable = item is not None and item.state in {"pending", "cancelled"}
            self.remove_file_button.setEnabled(removable and not phase.busy)
        can_start = (not phase.busy
                     and bool(self.output_edit.text().strip()) and bool(self.selected_stems())
                     and next(self._checked_files(), None) is not None)
        self._separate_selected_action.setEnabled(can_start)
        if phase is _RunPhase.EXPORT_LOCKED:
            self.separate_button.setEnabled(False)
            return
        if phase.busy:
            self.separate_button.setEnabled(not phase.stopping)
            return
        self.separate_button.setEnabled(can_start)

    def _log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    @staticmethod
    def _is_supported(path: str) -> bool:
        return is_supported_audio(path)

    def _stem_label(self, stem: str) -> str:
        """Translated checkbox label for ``stem`` using literal strings."""
        labels = {
            "vocals": lambda: self.tr("Vocals"),
            "instrumental": lambda: self.tr("Instrumental"),
            "drums": lambda: self.tr("Drums"),
            "bass": lambda: self.tr("Bass"),
            "guitar": lambda: self.tr("Guitar"),
            "piano": lambda: self.tr("Piano"),
        }
        return labels[stem]()
