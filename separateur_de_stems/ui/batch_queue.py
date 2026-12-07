"""Audio list and frozen selection for a serial separation batch."""

import os
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from html import escape
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem


_RETRYABLE = {"pending", "cancelled"}


def readable_file(path: str) -> bool:
    try:
        return Path(path).is_file() and os.access(path, os.R_OK)
    except (OSError, ValueError):
        return False


class AudioItem(QListWidgetItem):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.state = "pending"
        self.outputs: list[str] = []
        self.setCheckState(Qt.CheckState.Unchecked)
        self.setToolTip(f"<qt>{escape(path)}</qt>")


@dataclass(frozen=True)
class Batch:
    output_dir: str
    model_dir: str
    stems: frozenset[str]
    _remaining: deque[AudioItem]

    def take_next(self) -> AudioItem | None:
        return self._remaining.popleft() if self._remaining else None

    def clear(self) -> None:
        self._remaining.clear()


class BatchQueue(QObject):
    added = Signal(str)
    unsupported = Signal(str)
    unreadable = Signal(str)

    def __init__(
        self,
        view: QListWidget,
        state_label: Callable[[str], str],
        is_supported: Callable[[str], bool],
    ):
        super().__init__(view)
        self._view = view
        self._state_label = state_label
        self._is_supported = is_supported

    @property
    def current_item(self) -> AudioItem | None:
        return self._view.currentItem()

    def select(self, item: AudioItem) -> None:
        self._view.setCurrentItem(item)

    def add_files(self, paths: list[str], *, busy: bool) -> tuple[list[str], list[str]]:
        added, rejected = [], []
        for raw_path in paths:
            if not self._is_supported(raw_path):
                rejected.append(raw_path)
                self.unsupported.emit(raw_path)
                continue
            path = str(Path(raw_path).absolute())
            if not readable_file(path):
                rejected.append(raw_path)
                self.unreadable.emit(path)
                continue
            item = AudioItem(path)
            if busy:
                self._set_checkable(item, False)
            self._update_item(item)
            self._view.addItem(item)
            if not busy or self.current_item is None:
                self.select(item)
            self.added.emit(path)
            added.append(raw_path)
        return added, rejected

    def _items(self) -> Iterator[AudioItem]:
        for row in range(self._view.count()):
            yield self._view.item(row)

    def checked_items(self) -> Iterator[AudioItem]:
        for item in self._items():
            if item.state in _RETRYABLE and item.checkState() == Qt.CheckState.Checked:
                yield item

    def checked_snapshot(self) -> deque[AudioItem]:
        return deque(self.checked_items())

    @staticmethod
    def _set_checkable(item: AudioItem, checkable: bool) -> None:
        flag = Qt.ItemFlag.ItemIsUserCheckable
        flags = item.flags()
        item.setFlags(flags | flag if checkable else flags & ~flag)

    def set_busy(self, busy: bool) -> None:
        for item in self._items():
            if item.state in _RETRYABLE:
                self._set_checkable(item, not busy)

    def _update_item(self, item: AudioItem) -> None:
        item.setText(f"{Path(item.path).name} — {self._state_label(item.state)}")

    def refresh_labels(self) -> None:
        for item in self._items():
            self._update_item(item)

    def set_item_state(self, item: AudioItem, state: str) -> None:
        item.state = state
        if state in {"done", "failed"}:
            item.setData(Qt.ItemDataRole.CheckStateRole, None)
        self._update_item(item)

    def store_outputs(self, item: AudioItem, exported: list[str]) -> None:
        item.outputs = list(exported)

    def can_remove_current(self) -> bool:
        item = self.current_item
        return item is not None and item.state in _RETRYABLE

    def remove_current(self, *, busy: bool) -> bool:
        if busy or not self.can_remove_current():
            return False
        self._view.takeItem(self._view.row(self.current_item))
        return True
