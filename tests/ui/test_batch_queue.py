from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget

from separateur_de_stems.core.models import is_supported_audio
from separateur_de_stems.ui.batch_queue import Batch, BatchQueue


def test_batch_keeps_checked_order_and_excludes_late_arrivals(qtbot, tmp_path, synth_wav):
    view = QListWidget()
    qtbot.addWidget(view)
    queue = BatchQueue(view, str, is_supported_audio)
    paths = [tmp_path / f"song {number}.wav" for number in range(4)]
    for path in paths:
        path.write_bytes(Path(synth_wav).read_bytes())

    queue.add_files(list(map(str, paths[:3])), busy=False)
    first, unchecked, third = (view.item(row) for row in range(3))
    assert all(item.checkState() == Qt.CheckState.Unchecked for item in (first, unchecked, third))
    third.setCheckState(Qt.CheckState.Checked)
    first.setCheckState(Qt.CheckState.Checked)
    batch = Batch("output", "models", frozenset({"vocals"}), queue.checked_snapshot())

    queue.set_busy(True)
    queue.add_files([str(paths[3])], busy=True)
    assert queue.current_item is third
    assert not view.item(3).flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert batch.take_next() is first
    assert batch.take_next() is third
    assert batch.take_next() is None


def test_queue_removes_only_retryable_selection_at_rest(qtbot, synth_wav):
    view = QListWidget()
    qtbot.addWidget(view)
    queue = BatchQueue(view, str, is_supported_audio)
    queue.add_files([str(synth_wav), str(synth_wav)], busy=False)
    assert view.count() == 2
    selected = queue.current_item
    selected.setCheckState(Qt.CheckState.Checked)
    queue.set_item_state(selected, "cancelled")
    assert selected.checkState() == Qt.CheckState.Checked
    assert not queue.remove_current(busy=True)
    assert queue.remove_current(busy=False)

    queue.set_item_state(queue.current_item, "done")
    assert queue.current_item.data(Qt.ItemDataRole.CheckStateRole) is None
    assert not queue.remove_current(busy=False)
    assert view.count() == 1
