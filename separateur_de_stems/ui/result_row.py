"""Compact actions for an original audio file or a published stem."""

from html import escape
from pathlib import Path

from PySide6.QtCore import QMimeData, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDrag, QIcon
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QSizePolicy, QToolButton, QWidget

_ICONS = Path(__file__).with_name("icons")


class _AudioDragHandle(QToolButton):
    def __init__(self, audio_path: Path, parent: QWidget):
        super().__init__(parent)
        self._audio_path = audio_path
        self._origin = None
        self.setObjectName("dragHandle")
        self.setIcon(QIcon(str(_ICONS / "grip.svg")))
        self.setIconSize(QSize(18, 18))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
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
        if not self._audio_path.is_file():
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self._audio_path))])
        # Selection can change during Qt's drag loop; keep the source on the window.
        drag = QDrag(self.window())
        drag.setMimeData(mime)
        event.accept()
        drag.exec(Qt.DropAction.CopyAction)


class ResultRow(QWidget):
    """Keep the stem path, label and controls together in a reusable row."""

    play_requested = Signal(str)

    def __init__(self, audio_path: Path, parent: QWidget | None = None, *, stem="other"):
        super().__init__(parent)
        self.audio_path = audio_path.absolute()
        self._playing = False
        self.setObjectName("audioRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setProperty("stem", stem)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 3, 8, 3)
        self.play_button = QToolButton(self)
        self.play_button.setObjectName("previewPlay")
        self.play_button.setIconSize(QSize(18, 18))
        layout.addWidget(self.play_button)
        self.name_label = QPushButton(self.audio_path.name.replace("&", "&&"), self)
        self.name_label.setObjectName("audioTitle")
        self.name_label.setToolTip(f"<qt>{escape(self.audio_path.name)}</qt>")
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.name_label, stretch=1)
        self.drag_handle = _AudioDragHandle(self.audio_path, self)
        layout.addWidget(self.drag_handle)
        for button in (self.play_button, self.name_label):
            button.clicked.connect(self._request_preview)
        self.set_playing(False)

    def _request_preview(self):
        self.play_requested.emit(str(self.audio_path))

    def set_playing(self, playing: bool):
        self._playing = playing
        icon = "pause.svg" if playing else "play.svg"
        self.play_button.setIcon(QIcon(str(_ICONS / icon)))
        self.retranslate_ui()

    def retranslate_ui(self):
        drag = self.tr("Drag this audio file to another application")
        action = self.tr("Pause") if self._playing else self.tr("Play")
        self.drag_handle.setToolTip(drag)
        self.drag_handle.setAccessibleName(drag)
        self.play_button.setToolTip(action)
        self.play_button.setAccessibleName(action)
        self.name_label.setAccessibleName(f"{action}: {self.audio_path.name}")
