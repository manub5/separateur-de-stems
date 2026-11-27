"""Tests for the drag and drop zone widget.

Qt runs in offscreen mode; drop events are built by hand with a ``QMimeData``
carrying local file URLs and handed straight to ``dropEvent``.
"""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent

from separateur_de_stems.ui.drop_zone import DropZone


def _drop_event(paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    event = QDropEvent(
        QPoint(0, 0),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    event._mime = mime
    return event


def test_default_label_and_no_current_file(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    assert zone.current_file() is None
    assert zone.label.text() == "Drop audio files here"


def test_set_file_stores_path_and_shows_name(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    zone.set_file("/x/song.wav")

    assert zone.current_file() == "/x/song.wav"
    assert "song.wav" in zone.label.text()
    assert zone.label.text() == "Selected file: song.wav"


def test_set_file_none_restores_prompt(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    zone.set_file("/x/song.wav")
    zone.set_file(None)

    assert zone.current_file() is None
    assert zone.label.text() == "Drop audio files here"


def test_drop_valid_wav_emits_file_dropped(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/song.wav"])
    with qtbot.waitSignal(zone.fileDropped) as blocker:
        zone.dropEvent(event)

    assert blocker.args == ["/x/song.wav"]
    assert zone.current_file() == "/x/song.wav"


def test_local_wav_url_enters_and_drops_through_qt(qtbot, tmp_path, synth_wav):
    wav = tmp_path / "Été voix.wav"
    wav.write_bytes(Path(synth_wav).read_bytes())
    zone = DropZone()
    qtbot.addWidget(zone)
    zone.show()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(wav))])
    assert mime.hasFormat("text/uri-list")
    arguments = (Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
                 Qt.KeyboardModifier.NoModifier)

    position = QPointF(5, 5)
    enter = QDragEnterEvent(position, *arguments)
    QCoreApplication.sendEvent(zone, enter)
    assert enter.isAccepted()

    drop = QDropEvent(position, *arguments)
    with qtbot.waitSignal(zone.fileDropped) as signal:
        QCoreApplication.sendEvent(zone, drop)
    assert drop.isAccepted()
    assert signal.args == [str(wav)]
    assert zone.current_file() == str(wav)


def test_drop_invalid_extension_emits_rejected(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    emitted = []
    zone.fileDropped.connect(emitted.append)
    event = _drop_event(["/x/song.ogg"])
    with qtbot.waitSignal(zone.fileRejected) as blocker:
        zone.dropEvent(event)

    assert blocker.args == ["/x/song.ogg"]
    assert emitted == []
    assert zone.current_file() is None


def test_drop_mixed_accepts_supported_file_after_rejection(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/bad.ogg", "/x/good.flac"])
    with qtbot.waitSignal(zone.fileDropped) as blocker:
        zone.dropEvent(event)

    assert blocker.args == ["/x/good.flac"]
    assert zone.current_file() == "/x/good.flac"


def test_drop_mixed_emits_every_supported_file_in_order(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)
    added, rejected = [], []
    zone.fileDropped.connect(added.append)
    zone.fileRejected.connect(rejected.append)
    event = _drop_event(["/x/first.wav", "/x/bad.ogg", "/x/second.flac"])
    zone.dropEvent(event)
    assert event.isAccepted()
    assert added == ["/x/first.wav", "/x/second.flac"]
    assert rejected == ["/x/bad.ogg"]


def test_drop_uppercase_extension_is_accepted(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/SONG.WAV"])
    with qtbot.waitSignal(zone.fileDropped) as blocker:
        zone.dropEvent(event)

    assert blocker.args == ["/x/SONG.WAV"]


def test_drop_double_extension_is_rejected(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/song.wav.exe"])
    with qtbot.waitSignal(zone.fileRejected) as blocker:
        zone.dropEvent(event)

    assert blocker.args == ["/x/song.wav.exe"]
    assert zone.current_file() is None
    assert event.isAccepted() is False


def test_drop_extension_only_basename_is_rejected(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/.wav"])
    with qtbot.waitSignal(zone.fileRejected) as blocker:
        zone.dropEvent(event)

    assert blocker.args == ["/x/.wav"]
    assert zone.current_file() is None


def test_drop_backup_extension_is_rejected(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/song.wav.bak"])
    with qtbot.waitSignal(zone.fileRejected) as blocker:
        zone.dropEvent(event)

    assert blocker.args == ["/x/song.wav.bak"]
    assert zone.current_file() is None


def test_supported_drop_accepts_event(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/song.wav"])
    zone.dropEvent(event)

    assert event.isAccepted() is True


def test_unsupported_drop_ignores_event(qtbot):
    zone = DropZone()
    qtbot.addWidget(zone)

    event = _drop_event(["/x/song.ogg"])
    zone.dropEvent(event)

    assert event.isAccepted() is False
