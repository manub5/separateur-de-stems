"""Cancellable subprocess runner for stem separation.

Runs a separation worker in a killable child process so the UI thread can
request cancellation without waiting indefinitely. No Qt dependency.
"""

import multiprocessing
import os
import queue as queue_module
import threading
import time
import signal
from typing import Callable, Optional

from separateur_de_stems.core.errors import CancelledError, StemSeparatorError

_TERMINATE_TIMEOUT = 5.0
_POLL_SLICE = 0.05
_DRAIN_SLICE = 0.05
_DRAIN_BUDGET = 2.0


class _ResultSender:
    """Queue-compatible sender passed exclusively to the child."""

    def __init__(self, connection):
        self.connection = connection

    def put(self, item):
        self.connection.send(item)

    def close(self):
        self.connection.close()


class _ResultChannel:
    """Receive complete frames away from the polling/cancellation lock.

    The parent closes its sending endpoint after spawn. Killing an interrupted
    producer therefore yields EOF, including in the middle of a frame.
    """

    def __init__(self, context):
        self._reader, writer = context.Pipe(duplex=False)
        self.sender = _ResultSender(writer)
        self._messages = queue_module.Queue()
        self._thread = None

    def start_receiver(self):
        self.sender.close()
        self._thread = threading.Thread(target=self._receive, name="stem-result-reader", daemon=True)
        self._thread.start()

    def _receive(self):
        try:
            self._messages.put(self._reader.recv())
        except Exception as error:  # noqa: BLE001
            self._messages.put(("error", f"unexpected: worker result channel closed: {error}"))
        finally:
            self._reader.close()

    def get_nowait(self):
        return self._messages.get_nowait()

    def get(self, timeout):
        return self._messages.get(timeout=timeout)

    def close(self):
        self.sender.close()
        if self._thread is None or self._thread.ident is None:
            self._reader.close()
        else:
            self._thread.join(timeout=_DRAIN_BUDGET)


def _child_entry_point(
    worker_target, queue, input_path, stems, *args, progress_queue=None, group_ready=None,
    cancel_event=None, publication_lock=None, committed_event=None, launch_allowed=None,
):
    """Spawn-safe child entry: run the worker in the child process.

    Spawn requires a picklable target, so the real worker is forwarded as an
    argument rather than closed over.
    """
    if os.name == "posix":
        os.setsid()
    if group_ready is not None:
        group_ready.set()
    if launch_allowed is not None:
        launch_allowed.wait()
    options = {"progress_queue": progress_queue}
    if worker_target is _default_worker:
        options.update(cancel_event=cancel_event, publication_lock=publication_lock,
                       committed_event=committed_event)
    worker_target(queue, input_path, stems, *args, **options)


def _default_worker(queue, input_path, stems, engine_kwargs, progress_queue=None,
                    cancel_event=None, publication_lock=None, committed_event=None):
    """Real worker: runs the complete pipeline inside the child process."""
    try:
        from separateur_de_stems.core.pipeline import run_pipeline

        def progress_cb(percent, stage):
            if progress_queue is None:
                return
            try:
                progress_queue.put((percent, stage))
            except Exception:  # noqa: BLE001
                pass

        result = run_pipeline(
            input_path, stems, progress_cb=progress_cb,
            cancel_requested=cancel_event.is_set if cancel_event is not None else None,
            _publication_lock=publication_lock, _committed_event=committed_event,
            **engine_kwargs,
        )
        queue.put(("ok", dict(result)))
    except StemSeparatorError as error:
        queue.put(("error", str(error)))
    except Exception as error:  # noqa: BLE001
        queue.put(("error", f"unexpected: {error}"))
    finally:
        _close(queue)


def _close(queue) -> None:
    try:
        queue.close()
    except Exception:  # noqa: BLE001
        pass


class SubprocessSeparator:
    """Run a separation worker in a killable, cancellable child process."""

    def __init__(
        self,
        engine_kwargs: dict,
        worker_target=None,
        context=None,
        worker_args=(),
        progress_queue=None,
    ):
        self._engine_kwargs = dict(engine_kwargs)
        self._worker_target = worker_target or _default_worker
        self._worker_args = (
            tuple(worker_args) if worker_target is not None else (self._engine_kwargs,)
        )
        self._context = context or multiprocessing.get_context("spawn")
        sync_context = self._context if hasattr(self._context, "Event") else multiprocessing.get_context("spawn")
        self._group_ready = sync_context.Event()
        self._launch_allowed = sync_context.Event()
        self._cancel_event = sync_context.Event()
        self._committed_event = sync_context.Event()
        self._publication_lock = sync_context.Lock()
        self._progress_queue = progress_queue
        self._progress_queue_enabled = progress_queue is not None
        self._progress_queue_closed = False
        self._pending_progress = []
        self._queue = None
        self._result = None
        self._process = None
        self._cancelled = threading.Event()
        self._lock = threading.Lock()

    def start(
        self,
        input_path: str,
        stems,
        progress_cb: Optional[Callable[[int, str], None]] = None,
    ) -> None:
        # Progress is reported through ``progress_queue``/``poll_progress``;
        # a callback cannot cross the process boundary, so reject it loudly
        # instead of silently ignoring it.
        if progress_cb is not None:
            raise ValueError(
                "progress_cb is not supported; use progress_queue instead"
            )
        with self._lock:
            if self._process is not None:
                raise RuntimeError("separation already running")
            if self._cancelled.is_set():
                return

            self._pending_progress = []
            self._result = None
            self._group_ready.clear()
            self._launch_allowed.clear()
            self._cancel_event.clear()
            self._committed_event.clear()
            self._ensure_progress_queue()
            queue = None
            process = None
            try:
                queue = _ResultChannel(self._context)
                process = self._context.Process(
                    target=_child_entry_point,
                    args=(
                        self._worker_target,
                        queue.sender,
                        input_path,
                        stems,
                        *self._worker_args,
                    ),
                    kwargs={
                        "progress_queue": self._progress_queue, "group_ready": self._group_ready,
                        "cancel_event": self._cancel_event, "publication_lock": self._publication_lock,
                        "committed_event": self._committed_event,
                        "launch_allowed": self._launch_allowed,
                    },
                )
                process.start()
                queue.start_receiver()
            except BaseException:
                if process is not None and process.is_alive():
                    self._process = process
                    self._queue = queue
                    self._terminate_locked()
                else:
                    self._finish_locked(process, queue)
                raise
            self._queue = queue
            self._process = process
            # No descendant can start before the parent acknowledges setsid().
            # This closes the ready-event snapshot race during early cancel.
            deadline = time.monotonic() + _TERMINATE_TIMEOUT
            while not self._group_ready.wait(timeout=_POLL_SLICE):
                if self._cancel_event.is_set():
                    self._cancelled.set()
                    self._terminate_locked()
                    return
                if not process.is_alive():
                    return
                if time.monotonic() >= deadline:
                    self._terminate_locked()
                    raise StemSeparatorError("Worker startup handshake timed out")
            if self._cancel_event.is_set():
                self._cancelled.set()
                self._terminate_locked()
            else:
                self._launch_allowed.set()

    def poll_progress(self) -> list:
        messages = self._pending_progress
        self._pending_progress = []
        progress_queue = self._progress_queue
        if progress_queue is not None:
            while True:
                try:
                    messages.append(progress_queue.get_nowait())
                except queue_module.Empty:
                    break
                except Exception:  # noqa: BLE001
                    break
        return messages

    def _ensure_progress_queue(self) -> None:
        if not self._progress_queue_enabled:
            return
        if self._progress_queue is None or self._progress_queue_closed:
            self._progress_queue = self._context.Queue()
            self._progress_queue_closed = False

    def poll(self, timeout: float = 0):
        # A run() polling loop must not starve a concurrent cancel() waiting for
        # the local lock. Also retry a request deferred by active publication.
        if self._cancel_event.is_set() and not self._committed_event.is_set():
            self.cancel()
        with self._lock:
            if self._cancelled.is_set():
                self._terminate_locked()
                return ("cancelled", None)

            process = self._process
            if process is None:
                return None

            # Only complete frames are placed on this thread-local queue.
            if self._result is None and self._queue is not None:
                try:
                    self._result = self._queue.get_nowait()
                except queue_module.Empty:
                    pass

            if timeout and timeout > 0:
                process.join(timeout)
            else:
                process.join(0)

            if process.is_alive():
                return None

            return self._drain_locked(process)

    def cancel(self) -> None:
        if self._cancelled.is_set():
            return
        self._cancel_event.set()
        with self._lock:
            acquired = self._publication_lock.acquire(timeout=0.5)
            try:
                if not acquired and self._process is not None and self._process.is_alive():
                    # Do not kill a live child in the atomic publication section.
                    # poll() retries once it releases the lock or terminates.
                    return
                if self._committed_event.is_set():
                    return
                self._cancelled.set()
            finally:
                if acquired:
                    self._publication_lock.release()
            self._terminate_locked()

    def run(self, input_path: str, stems) -> dict:
        self.start(input_path, stems)
        while True:
            outcome = self.poll(timeout=_POLL_SLICE)
            if outcome is None:
                continue
            status, payload = outcome
            if status == "cancelled":
                raise CancelledError("Separation cancelled")
            if status == "error":
                raise StemSeparatorError(str(payload))
            return payload

    def _drain_locked(self, process):
        queue = self._queue
        status, payload = self._result if self._result is not None else self._drain_result(queue)
        self._finish_locked(process, queue)
        if status is None:
            if self._cancelled.is_set():
                return ("cancelled", None)
            return ("error", "unexpected: worker exited without a result")
        return (status, payload)

    def _drain_result(self, queue):
        deadline = time.monotonic() + _DRAIN_BUDGET
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return (None, None)
            try:
                return queue.get(timeout=min(_DRAIN_SLICE, remaining))
            except queue_module.Empty:
                continue
            except Exception:  # noqa: BLE001
                return (None, None)

    def _finish_locked(self, process, queue) -> None:
        self._process = None
        self._queue = None
        if queue is not None:
            try:
                queue.close()
            except Exception:  # noqa: BLE001
                pass
        self._close_progress_queue()
        if process is not None and not process.is_alive():
            process.join(timeout=_TERMINATE_TIMEOUT)

    def _close_progress_queue(self) -> None:
        progress_queue = self._progress_queue
        if progress_queue is None:
            return
        self._pending_progress.extend(self._drain_progress_queue())
        try:
            progress_queue.close()
        except Exception:  # noqa: BLE001
            pass
        self._progress_queue_closed = True

    def _drain_progress_queue(self) -> list:
        progress_queue = self._progress_queue
        if progress_queue is None:
            return []
        messages = []
        while True:
            try:
                messages.append(progress_queue.get_nowait())
            except queue_module.Empty:
                break
            except Exception:  # noqa: BLE001
                break
        return messages

    def _terminate_locked(self) -> None:
        process = self._process
        queue = self._queue
        if process is not None:
            group_id = process.pid if os.name == "posix" and self._group_ready.is_set() else None
            if group_id is not None:
                self._signal_group(group_id, signal.SIGTERM)
            if process.is_alive():
                process.terminate()
                process.join(timeout=_TERMINATE_TIMEOUT)
            if process.is_alive():
                process.kill()
                process.join(timeout=_TERMINATE_TIMEOUT)
            if not process.is_alive():
                process.join()
            if group_id is not None:
                self._signal_group(group_id, signal.SIGKILL)
        self._process = None
        self._queue = None
        if queue is not None:
            try:
                queue.close()
            except Exception:  # noqa: BLE001
                pass
        self._close_progress_queue()

    @staticmethod
    def _signal_group(group_id, signum):
        try:
            os.killpg(group_id, signum)
        except ProcessLookupError:
            pass
