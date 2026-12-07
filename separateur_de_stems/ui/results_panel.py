"""Original and exported audio rows sharing one preview player."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from separateur_de_stems.ui.batch_queue import readable_file
from separateur_de_stems.ui.drop_zone import DropZone
from separateur_de_stems.ui.result_row import ResultRow


class ResultsPanel(QObject):
    preview_failed = Signal(str)

    def __init__(
        self,
        owner: QWidget,
        area: QScrollArea,
        drop_zone: DropZone,
        *,
        preview_factory,
        unreadable_message: Callable[[str], str],
    ):
        super().__init__(owner)
        self._owner = owner
        self._drop_zone = drop_zone
        self._preview_factory = preview_factory
        self._unreadable_message = unreadable_message
        self._preview = None
        self.original_row: ResultRow | None = None

        self.area = area
        self.area.setWidgetResizable(True)
        self.area.setMinimumHeight(116)
        self._widget = QWidget()
        self._layout = QVBoxLayout(self._widget)
        self._layout.setContentsMargins(0, 0, 3, 0)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.area.setWidget(self._widget)
        self.area.hide()

    def show_selection(self, path: str | None, exported: list[str]) -> None:
        self.stop_preview()
        self._drop_zone.set_file(path)
        if self.original_row is not None:
            self.original_row.hide()
            self.original_row.setParent(None)
            self.original_row.deleteLater()
        self.original_row = None
        self._drop_zone.label.setVisible(path is None)
        if path is not None:
            self.original_row = self._audio_row(Path(path), self._drop_zone, "original")
            self._drop_zone.layout().addWidget(self.original_row)
        self.show_results(exported)

    def show_results(self, exported: list[str]) -> None:
        while self._layout.count():
            row = self._layout.takeAt(0).widget()
            row.setParent(None)
            row.deleteLater()
        for filename in exported:
            path = Path(filename)
            if path.suffix.lower() != ".wav":
                continue
            stem = path.stem.rsplit("_", 1)[-1].lower()
            self._layout.addWidget(self._audio_row(path, self._widget, stem))
        self.area.setVisible(bool(self._layout.count()))

    def retranslate_ui(self) -> None:
        for index in range(self._layout.count()):
            self._layout.itemAt(index).widget().retranslate_ui()
        if self.original_row is not None:
            self.original_row.retranslate_ui()

    def stop_preview(self) -> None:
        if self._preview is not None:
            self._preview.stop()

    def _audio_row(self, path: Path, parent: QWidget, stem: str) -> ResultRow:
        row = ResultRow(path, parent, stem=stem)
        row.play_requested.connect(self._toggle_preview)
        if self._preview and self._preview.playing_path == str(row.audio_path):
            row.set_playing(True)
        return row

    def _toggle_preview(self, path: str) -> None:
        if not readable_file(path):
            self.preview_failed.emit(self._unreadable_message(path))
            return
        if self._preview is None:
            try:
                if self._preview_factory is None:
                    from separateur_de_stems.ui.audio_preview import AudioPreview

                    self._preview_factory = AudioPreview
                self._preview = self._preview_factory(self._owner)
            except (ImportError, OSError, RuntimeError) as error:
                self.preview_failed.emit(str(error))
                return
            self._preview.changed.connect(self._refresh_preview)
            self._preview.failed.connect(self.preview_failed)
        self._preview.toggle(path)

    def _refresh_preview(self) -> None:
        for row in self._owner.findChildren(ResultRow):
            row.set_playing(str(row.audio_path) == self._preview.playing_path)
