"""Synthetic subprocess targets shared by the audit and regression tests."""

import time


def sleeping_worker(queue, input_path, stems, sleep_seconds, progress_queue=None):
    """Simulate a long separation for cancellation checks."""
    try:
        time.sleep(sleep_seconds)
        queue.put(("ok", {"vocals": "vocals.wav"}))
    finally:
        queue.close()


def echo_worker(queue, input_path, stems, payload, progress_queue=None):
    """Return a serializable result dict immediately."""
    try:
        queue.put(("ok", dict(payload)))
    finally:
        queue.close()
