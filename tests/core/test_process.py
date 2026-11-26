"""Tests for cancellable subprocess separation runner (no ML, no network)."""

import multiprocessing
import os
import sys
import threading
import time

import pytest

from separateur_de_stems.core.errors import (
    CancelledError,
    OutputError,
    StemSeparatorError,
)
from separateur_de_stems.core.process import SubprocessSeparator


def sleeping_worker(queue, input_path, stems, sleep_seconds, progress_queue=None):
    """Simulates a long separation that never finishes on its own."""
    try:
        time.sleep(sleep_seconds)
        queue.put(("ok", {"vocals": "vocals.wav"}))
    finally:
        queue.close()


def echo_worker(queue, input_path, stems, payload, progress_queue=None):
    """Returns a serializable result dict immediately."""
    try:
        queue.put(("ok", dict(payload)))
    finally:
        queue.close()


def partial_result_worker(queue, input_path, stems, ready_path, release_path, progress_queue=None):
    """Inject an interrupted transport frame using a real pipe descriptor."""
    import struct
    from pathlib import Path

    connection = getattr(queue, "connection", None)
    if connection is None:
        connection = queue._writer
        queue._sem.acquire()
    payload = b"interrupted-frame" * 4096
    os.write(connection.fileno(), struct.pack("!i", len(payload)) + payload[:10])
    Path(ready_path).touch()
    deadline = time.monotonic() + 8
    while not Path(release_path).exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    remainder = memoryview(payload)[10:]
    while remainder:
        remainder = remainder[os.write(connection.fileno(), remainder):]
    queue.close()


def malformed_result_worker(queue, input_path, stems, progress_queue=None):
    queue.connection.send_bytes(b"invalid-pickle")
    queue.close()


def env_echo_worker(queue, input_path, stems, progress_queue=None):
    """Returns the PATH and ffmpeg resolution seen inside the child process."""
    from pydub.utils import which

    try:
        queue.put(
            (
                "ok",
                {
                    "path": os.environ.get("PATH", ""),
                    "which": which("ffmpeg"),
                },
            )
        )
    finally:
        queue.close()


def failing_worker(queue, input_path, stems, message, progress_queue=None):
    """Raises a project error inside the subprocess."""
    try:
        raise OutputError(message)
    except OutputError as error:
        queue.put(("error", str(error)))
    finally:
        queue.close()


def _sleeping_progress_worker(queue, input_path, stems, sleep_seconds, progress_queue=None):
    """Sleeps, then reports a result; drains progress messages meanwhile."""
    try:
        deadline = time.monotonic() + sleep_seconds
        while time.monotonic() < deadline:
            time.sleep(0.05)
        queue.put(("ok", {"vocals": "vocals.wav"}))
    finally:
        queue.close()


def _progress_emitting_worker(queue, input_path, stems, progress_queue=None):
    """Emits progress messages then a terminal result."""
    try:
        if progress_queue is not None:
            progress_queue.put((10, "Loading model"))
            progress_queue.put((50, "Separating"))
        queue.put(("ok", {"vocals": "vocals.wav"}))
    finally:
        queue.close()


def setup_function():
    _drain_children()


def teardown_function():
    _drain_children()


def _drain_children():
    for child in multiprocessing.active_children():
        child.terminate()
        child.join(timeout=5)


def test_poll_returns_none_while_running_then_status(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=sleeping_worker,
        worker_args=(1.5,),
    )
    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    assert runner.poll(timeout=0) is None

    status, result = _wait_status(runner, timeout=10)
    assert status == "ok"
    assert result == {"vocals": "vocals.wav"}
    assert not any(p.is_alive() for p in multiprocessing.active_children())


def test_worker_result_is_returned(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=echo_worker,
        worker_args=({"vocals": "vocals.wav"},),
    )
    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    status, result = _wait_status(runner, timeout=10)
    assert status == "ok"
    assert result == {"vocals": "vocals.wav"}


def test_large_result_is_drained_before_child_exit(tmp_path):
    payload = {"vocals": "x" * 1048576}
    runner = SubprocessSeparator({}, worker_target=echo_worker, worker_args=(payload,))
    try:
        runner.start(str(tmp_path / "in.wav"), {"vocals"})
        assert _wait_status(runner, timeout=3) == ("ok", payload)
    finally:
        runner.cancel()


def test_partial_result_cannot_hold_cancellation_lock(tmp_path):
    ready = tmp_path / "ready"
    release = tmp_path / "release"
    runner = SubprocessSeparator({}, worker_target=partial_result_worker,
                                 worker_args=(str(ready), str(release)))
    polling_done = threading.Event()
    cancel_done = threading.Event()

    def poll_once():
        try:
            runner.poll(0)
        finally:
            polling_done.set()

    def cancel():
        runner.cancel()
        cancel_done.set()

    poller = threading.Thread(target=poll_once, daemon=True)
    canceller = threading.Thread(target=cancel, daemon=True)
    try:
        runner.start("in.wav", {"vocals"})
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists()
        poller.start()
        time.sleep(0.1)
        canceller.start()
        assert cancel_done.wait(2), "A partial frame blocked cancellation"
        assert polling_done.wait(2)
        assert not any(thread.name == "stem-result-reader" for thread in threading.enumerate())
    finally:
        release.touch()
        if poller.ident is not None:
            poller.join(timeout=5)
        if canceller.ident is not None:
            canceller.join(timeout=5)
        runner.cancel()


def test_receiver_start_failure_stops_started_child(tmp_path, monkeypatch):
    from separateur_de_stems.core import process as process_module

    runner = SubprocessSeparator({}, worker_target=sleeping_worker, worker_args=(15,))

    def fail_receiver(self):
        raise RuntimeError("Cannot start receiver thread")

    monkeypatch.setattr(process_module._ResultChannel, "start_receiver", fail_receiver)
    with pytest.raises(RuntimeError, match="receiver thread"):
        runner.start("in.wav", {"vocals"})
    assert not multiprocessing.active_children()


def test_malformed_result_is_reported_without_thread_exception(tmp_path):
    runner = SubprocessSeparator({}, worker_target=malformed_result_worker)
    try:
        runner.start("in.wav", {"vocals"})
        status, detail = _wait_status(runner, timeout=5)
        assert status == "error"
        assert "result channel" in detail
    finally:
        runner.cancel()


def test_cancellation_stops_descendant_before_it_can_write(tmp_path):
    from scripts.audit_stress import descendant_worker

    pid_file = tmp_path / "descendant.pid"
    runner = SubprocessSeparator({}, worker_target=descendant_worker,
                                 worker_args=(str(pid_file),))
    pid = None
    try:
        runner.start(str(tmp_path / "in.wav"), {"vocals"})
        deadline = time.monotonic() + 5
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert pid_file.exists()
        pid = int(pid_file.read_text())
        runner.cancel()
        # A signal-zero check also sees unreaped zombies. A bounded descendant
        # instead acknowledges continued execution via its marker.
        time.sleep(0.3)
        assert not pid_file.with_suffix(".alive").exists()
    finally:
        runner.cancel()
        if pid is not None:
            import signal
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass


def test_worker_project_error_is_reported(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={}, worker_target=failing_worker, worker_args=("boom",)
    )
    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    status, result = _wait_status(runner, timeout=10)
    assert status == "error"
    assert "boom" in result


def test_run_raises_project_error_with_message(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={}, worker_target=failing_worker, worker_args=("boom",)
    )

    with pytest.raises(StemSeparatorError) as excinfo:
        runner.run(str(tmp_path / "in.wav"), {"vocals"})

    assert "boom" in str(excinfo.value)


def test_start_rejects_progress_cb(tmp_path):
    """``progress_cb`` is not part of the contract: progress uses the queue."""
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=echo_worker,
        worker_args=({"vocals": "out.wav"},),
    )

    with pytest.raises(ValueError, match="progress_cb"):
        runner.start(str(tmp_path / "in.wav"), {"vocals"}, progress_cb=lambda p, m: None)


def test_run_returns_result_dict(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=echo_worker,
        worker_args=({"vocals": "out.wav"},),
    )

    result = runner.run(str(tmp_path / "in.wav"), {"vocals"})

    assert result == {"vocals": "out.wav"}


def test_cancel_during_execution_marks_cancelled(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={}, worker_target=sleeping_worker, worker_args=(30,)
    )
    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    canceller = threading.Thread(target=runner.cancel)
    canceller.start()
    canceller.join(timeout=10)

    status, result = _wait_status(runner, timeout=10)
    assert status == "cancelled"
    assert result is None
    assert not any(p.is_alive() for p in multiprocessing.active_children())


def test_run_raises_cancelled_when_cancelled_during_execution(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={}, worker_target=sleeping_worker, worker_args=(30,)
    )

    canceller = threading.Timer(0.3, runner.cancel)
    canceller.start()
    try:
        with pytest.raises(CancelledError):
            runner.run(str(tmp_path / "in.wav"), {"vocals"})
    finally:
        canceller.cancel()

    assert not any(p.is_alive() for p in multiprocessing.active_children())


def test_cancel_before_start_gives_immediate_cancellation(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=echo_worker,
        worker_args=({"vocals": "out.wav"},),
    )
    runner.cancel()

    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    status, result = _wait_status(runner, timeout=10)
    assert status == "cancelled"
    assert result is None


def test_cancel_is_idempotent(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={}, worker_target=sleeping_worker, worker_args=(30,)
    )
    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    runner.cancel()
    runner.cancel()

    status, _ = _wait_status(runner, timeout=10)
    assert status == "cancelled"
    assert not any(p.is_alive() for p in multiprocessing.active_children())


def test_committed_result_survives_late_cancellation(tmp_path):
    runner = SubprocessSeparator({}, worker_target=echo_worker,
                                 worker_args=({"vocals": ["published.wav"]},))
    # Model the event set by the publication critical section in the child.
    committed = multiprocessing.get_context("spawn").Event()
    runner._committed_event = committed
    try:
        runner.start(str(tmp_path / "in.wav"), {"vocals"})
        committed.set()
        runner.cancel()
        assert _wait_status(runner, timeout=5) == ("ok", {"vocals": ["published.wav"]})
    finally:
        committed.clear()
        runner.cancel()


def test_start_twice_raises_runtime_error(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=_sleeping_progress_worker,
        worker_args=(30,),
    )
    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    children_before = {p.pid for p in multiprocessing.active_children()}
    try:
        with pytest.raises(RuntimeError, match="separation already running"):
            runner.start(str(tmp_path / "in.wav"), {"vocals"})
        children_after = {p.pid for p in multiprocessing.active_children()}
        assert children_after == children_before
    finally:
        runner.cancel()


def test_failed_process_start_resets_state_closes_queue_and_allows_retry(tmp_path):
    class Process:
        attempts = 0

        def __init__(self, ready):
            self.ready = ready

        def start(self):
            Process.attempts += 1
            if Process.attempts == 1:
                raise OSError("spawn boom")
            self.ready.set()

        def join(self, timeout=0):
            pass

        def is_alive(self):
            return False

    class Context:
        def __init__(self):
            self.connections = []

        def Pipe(self, duplex):
            pair = multiprocessing.get_context("spawn").Pipe(duplex=duplex)
            self.connections.extend(pair)
            return pair

        def Process(self, **kwargs):
            return Process(kwargs["kwargs"]["group_ready"])

    context = Context()
    runner = SubprocessSeparator(engine_kwargs={}, context=context)

    with pytest.raises(OSError, match="spawn boom"):
        runner.start(str(tmp_path / "in.wav"), {"vocals"})

    assert all(connection.closed for connection in context.connections)
    runner.start(str(tmp_path / "in.wav"), {"vocals"})


def test_instance_can_run_twice_with_progress_queue(tmp_path):
    context = multiprocessing.get_context("spawn")
    progress_queue = context.Queue()
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=_progress_emitting_worker,
        worker_args=(),
        progress_queue=progress_queue,
    )

    first = runner.run(str(tmp_path / "in.wav"), {"vocals"})
    first_progress = _wait_progress(runner, timeout=10)
    second = runner.run(str(tmp_path / "in.wav"), {"vocals"})
    second_progress = _wait_progress(runner, timeout=10)

    assert first == {"vocals": "vocals.wav"}
    assert second == {"vocals": "vocals.wav"}
    assert (10, "Loading model") in first_progress
    assert (10, "Loading model") in second_progress


def test_poll_progress_collects_worker_messages(tmp_path):
    context = multiprocessing.get_context("spawn")
    progress_queue = context.Queue()
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=_progress_emitting_worker,
        worker_args=(),
        progress_queue=progress_queue,
    )
    runner.start(str(tmp_path / "in.wav"), {"vocals"})

    messages, outcome = _collect_progress(runner, timeout=10)
    status, result = outcome
    assert status == "ok"
    assert result == {"vocals": "vocals.wav"}
    assert (10, "Loading model") in messages
    assert (50, "Separating") in messages


def test_run_without_progress_queue_still_returns_result(tmp_path):
    runner = SubprocessSeparator(
        engine_kwargs={},
        worker_target=echo_worker,
        worker_args=({"vocals": "out.wav"},),
    )

    result = runner.run(str(tmp_path / "in.wav"), {"vocals"})

    assert result == {"vocals": "out.wav"}


def _wait_progress(runner, timeout):
    deadline = time.monotonic() + timeout
    messages = []
    while time.monotonic() < deadline:
        messages.extend(runner.poll_progress())
        if messages:
            return messages
        time.sleep(0.05)
    return messages


def _collect_progress(runner, timeout):
    deadline = time.monotonic() + timeout
    messages = []
    while time.monotonic() < deadline:
        messages.extend(runner.poll_progress())
        outcome = runner.poll(timeout=0)
        if outcome is not None:
            messages.extend(runner.poll_progress())
            return messages, outcome
        time.sleep(0.05)
    raise AssertionError("runner did not reach a terminal status in time")


def _wait_status(runner, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        outcome = runner.poll(timeout=0.1)
        if outcome is not None:
            return outcome
    raise AssertionError("runner did not reach a terminal status in time")
