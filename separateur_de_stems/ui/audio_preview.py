"""One Qt player shared by all audio rows."""

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer


class AudioPreview(QObject):
    changed = Signal()
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._output = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._output)
        self._player.playbackStateChanged.connect(self.changed)
        self._player.errorOccurred.connect(self._on_error)

    @property
    def playing_path(self) -> str:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            return self._player.source().toLocalFile()
        return ""

    def toggle(self, path: str) -> None:
        source = QUrl.fromLocalFile(path)
        if self.playing_path == path:
            self._player.pause()
            return
        if self._player.source() != source:
            self._player.stop()
            self._player.setSource(source)
        elif self._player.mediaStatus() == QMediaPlayer.MediaStatus.InvalidMedia:
            self._player.setSource(QUrl())
            self._player.setSource(source)
        self._player.play()

    def stop(self) -> None:
        self._player.stop()

    def _on_error(self, _error, message):
        self._player.stop()
        self.failed.emit(message)
