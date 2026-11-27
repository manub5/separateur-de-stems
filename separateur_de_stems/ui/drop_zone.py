"""Drag and drop zone accepting local audio files.

Keeps a single selected file path and reports it through ``fileDropped``
when a supported file is dropped, or through ``fileRejected`` otherwise.
The widget only decides *which path* was chosen; format validation relies on
``core.models.SUPPORTED_EXTENSIONS`` so the catalogue stays the single source
of truth.
"""

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from separateur_de_stems.core.models import is_supported_audio

__all__ = ["DropZone"]


class DropZone(QFrame):
    """A frame that accepts local audio files through drag and drop.

    Signals:
        fileDropped: emitted for each supported local path, in drop order.
        fileRejected: each dropped path that is not usable, or a message.
            The payload is a raw path (not a translated sentence) when a path
            exists; the interface is responsible for mapping it to a message.
    """

    fileDropped = Signal(str)
    fileRejected = Signal(str)

    def __init__(self, parent=None, *, add_files=None):
        super().__init__(parent)
        self._current_file = None
        self._add_files = add_files

        self.setAcceptDrops(True)
        self.label = QLabel(self.tr("Drop audio files here"), self)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addWidget(self.label)

    def current_file(self) -> str | None:
        """Return the currently memorised file path, if any."""
        return self._current_file

    def set_file(self, path: str | None) -> None:
        """Memorise ``path`` and refresh the label (filename or prompt)."""
        self._current_file = path
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Reapply the label after a language change, honouring the state."""
        if self._current_file:
            name = os.path.basename(self._current_file)
            self.label.setText(self.tr("Selected file: {name}").format(name=name))
        else:
            self.label.setText(self.tr("Drop audio files here"))

    def dragEnterEvent(self, event) -> None:
        if (event.source() is not self.window() and event.mimeData().hasUrls()
                and event.possibleActions() & Qt.DropAction.CopyAction):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event) -> None:
        if event.source() is self.window() or not event.possibleActions() & Qt.DropAction.CopyAction:
            event.ignore()
            return
        urls = event.mimeData().urls()
        paths = []
        for url in urls:
            path = url.toLocalFile()
            if url.isLocalFile() and self._is_supported(path):
                paths.append(path)
            else:
                self.fileRejected.emit(path or url.toDisplayString())
        if self._add_files is not None:
            paths, _ = self._add_files(paths)
        for path in paths:
            if self._add_files is None:
                self.set_file(path)
            self.fileDropped.emit(path)
        if paths:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()
            if not urls:
                self.fileRejected.emit(self.tr("Unsupported drop"))

    @staticmethod
    def _is_supported(path: str) -> bool:
        return is_supported_audio(path)
