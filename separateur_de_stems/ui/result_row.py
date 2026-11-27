"""A published WAV and the actions available for that stem."""

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QWidget


class _WavDragHandle(QLabel):
    def __init__(self, wav_path: Path, parent: QWidget):
        super().__init__(parent)
        self._wav_path = wav_path
        self._origin = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self._origin is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        if (event.position() - self._origin).manhattanLength() < QApplication.startDragDistance():
            return
        self._origin = None
        if not self._wav_path.is_file():
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self._wav_path))])
        # Selection can change during Qt's drag loop; keep the source on the window.
        drag = QDrag(self.window())
        drag.setMimeData(mime)
        event.accept()
        drag.exec(Qt.DropAction.CopyAction)


class ResultRow(QWidget):
    """Keep the stem path, label and controls together in a reusable row."""

    def __init__(self, wav_path: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self.wav_path = wav_path.absolute()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.name_label = QLabel(self)
        self.name_label.setTextFormat(Qt.TextFormat.PlainText)
        self.name_label.setWordWrap(True)
        self.name_label.setText(self.wav_path.name)
        layout.addWidget(self.name_label, stretch=1)
        self.drag_handle = _WavDragHandle(self.wav_path, self)
        layout.addWidget(self.drag_handle)
        self.chopper_button = QPushButton(self)
        layout.addWidget(self.chopper_button)
        self.retranslate_ui()

    def retranslate_ui(self):
        self.drag_handle.setText(self.tr("Drag WAV"))
        self.drag_handle.setToolTip(self.tr("Drag the published WAV to another application"))
        self.chopper_button.setText(self.tr("Send to chopper"))
