"""Offscreen checks for the published-file drag payload."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QPoint, QPointF, Qt
from PySide6.QtGui import QDrag, QMouseEvent
from PySide6.QtWidgets import QApplication


def test_drag_handle_exports_one_published_wav_in_copy_mode(qtbot, tmp_path, synth_wav,
                                                           monkeypatch):
    from separateur_de_stems.ui.result_row import ResultRow

    output = tmp_path / "sortie"
    output.mkdir()
    wav = output / "Été voix #1.wav"
    wav.write_bytes(Path(synth_wav).read_bytes())
    row = ResultRow(wav)
    qtbot.addWidget(row)
    row.show()
    handle = row.drag_handle
    assert row.wav_path == wav
    assert row.chopper_button.text() == "Send to chopper"
    drags = []

    def capture(drag, actions):
        mime = drag.mimeData()
        urls = mime.urls()
        drags.append((mime.hasFormat("text/uri-list"), [url.toLocalFile() for url in urls],
                      actions))
        return Qt.DropAction.IgnoreAction

    monkeypatch.setattr(QDrag, "exec", capture)
    distance = QApplication.startDragDistance()
    origin = QPoint(2, 2)

    def move(dx):
        point = origin + QPoint(dx, 0)
        event = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(point),
                            QPointF(handle.mapToGlobal(point)), Qt.MouseButton.NoButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QCoreApplication.sendEvent(handle, event)

    qtbot.mousePress(handle, Qt.MouseButton.LeftButton, pos=origin)
    move(max(0, distance - 1))
    assert not drags
    move(distance + 1)
    move(distance + 2)
    qtbot.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=origin)
    assert drags == [(True, [str(wav)], Qt.DropAction.CopyAction)]
    assert list(output.iterdir()) == [wav]
    assert wav.read_bytes() == Path(synth_wav).read_bytes()
