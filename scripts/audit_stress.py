"""Bounded, offline audit probes; run with ``python -m scripts.audit_stress``.

These are diagnostic probes, not a replacement for the regression suite.
Model inference is deliberately excluded; audio is entirely synthetic.
All artifacts and settings stay under the project cache.
"""

import concurrent.futures
import importlib.metadata
import json
import multiprocessing
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

import numpy as np
import soundfile as sf

from separateur_de_stems.core import pipeline
from separateur_de_stems.core.bundle_manifest import validate_model_bundle
from separateur_de_stems.core.errors import CancelledError, OutputError
from separateur_de_stems.core.export import to_mp3_320, to_wav24
from separateur_de_stems.core.process import SubprocessSeparator
from tests.core.test_process import echo_worker, sleeping_worker


ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / ".cache" / "audit"


class SyntheticEngine:
    """Exercise real publication and codecs without downloading weights."""

    def __init__(self, model_dir, output_dir):
        self.output_dir = Path(output_dir)

    def run(self, input_path, stems, progress_cb=None):
        result = {}
        for stem in stems:
            target = self.output_dir / f"raw_{stem}.wav"
            target.write_bytes(Path(input_path).read_bytes())
            result[stem] = str(target)
        return result


def descendant_worker(queue, input_path, stems, pid_file, progress_queue=None):
    """Start a bounded descendant, mimicking the ffmpeg process topology."""
    child = subprocess.Popen([
        sys.executable, "-c",
        "import pathlib,sys,time; time.sleep(.2); pathlib.Path(sys.argv[1]).write_text('alive'); time.sleep(15)",
        str(Path(pid_file).with_suffix(".alive")),
    ])
    Path(pid_file).write_text(str(child.pid), encoding="utf-8")
    child.wait()
    queue.put(("ok", {}))
    queue.close()


def wait_outcome(runner, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        outcome = runner.poll(timeout=0.02)
        if outcome is not None:
            return outcome
    return None


def main():
    AUDIT.mkdir(parents=True, exist_ok=True)
    results = []

    def record(name, ok, **details):
        entry = {"name": name, "ok": bool(ok), **details}
        results.append(entry)
        print(json.dumps(entry, ensure_ascii=False), flush=True)

    with tempfile.TemporaryDirectory(prefix="stress-", dir=AUDIT) as temporary:
        work = Path(temporary)
        source = work / "synthetic.wav"
        timeline = np.arange(4410) / 44100
        sf.write(source, 0.3 * np.sin(2 * np.pi * 440 * timeline), 44100, subtype="PCM_24")

        for size in (1024, 65536, 1048576):
            runner = SubprocessSeparator({}, worker_target=echo_worker,
                                         worker_args=({"vocals": "x" * size},))
            start = time.monotonic()
            try:
                runner.start(str(source), {"vocals"})
                outcome = wait_outcome(runner, 3)
                record(f"queue_result_{size}", outcome is not None and outcome[0] == "ok",
                       seconds=round(time.monotonic() - start, 3), timed_out=outcome is None)
            finally:
                runner.cancel()

        latencies = []
        for _ in range(20):
            runner = SubprocessSeparator({}, worker_target=sleeping_worker, worker_args=(15,))
            try:
                runner.start(str(source), {"vocals"})
                start = time.monotonic()
                runner.cancel()
                latencies.append(time.monotonic() - start)
            finally:
                runner.cancel()
        record("cancel_20_cycles", not multiprocessing.active_children(),
               max_seconds=round(max(latencies), 3))

        pid_file = work / "descendant.pid"
        runner = SubprocessSeparator({}, worker_target=descendant_worker,
                                     worker_args=(str(pid_file),))
        pid = None
        try:
            runner.start(str(source), {"vocals"})
            deadline = time.monotonic() + 5
            while not pid_file.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            if not pid_file.exists():
                raise RuntimeError("Descendant fixture did not start")
            pid = int(pid_file.read_text(encoding="utf-8"))
            runner.cancel()
            time.sleep(0.4)
            survived = pid_file.with_suffix(".alive").exists()
            record("cancel_descendant", not survived, descendant_survived=survived)
        finally:
            runner.cancel()
            if pid is not None:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass

        with patch.object(pipeline, "SeparationEngine", SyntheticEngine):
            out = work / "concurrent"

            def publish(_):
                try:
                    pipeline.run_pipeline(str(source), {"vocals", "drums"}, out, "models", include_mp3=False)
                    return "ok"
                except OutputError:
                    return "collision"

            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                statuses = list(pool.map(publish, range(12)))
            record("atomic_publication_12_writers", statuses.count("ok") == 1
                   and statuses.count("collision") == 11 and not list(out.glob(".stem-run-*")),
                   successes=statuses.count("ok"), collisions=statuses.count("collision"))

            successful = 0
            for index in range(30):
                output = work / f"cycle-{index}"
                result = pipeline.run_pipeline(str(source), {"vocals"}, output, "models", include_mp3=False)
                assert len(result["vocals"]) == 1
                assert not list(output.glob(".stem-run-*"))
                successful += 1
            record("publication_30_cycles", successful == 30, cycles=successful)

            cancelled = 0
            for index in range(20):
                output = work / f"cancel-{index}"
                output.mkdir()
                sentinel = output / "keep.txt"
                sentinel.write_text("preserve", encoding="utf-8")
                try:
                    pipeline.run_pipeline(str(source), {"vocals"}, output, "models",
                                          cancel_requested=lambda: True)
                except CancelledError:
                    cancelled += 1
                assert sentinel.read_text(encoding="utf-8") == "preserve"
                assert not list(output.glob(".stem-run-*"))
            record("cancel_cleanup_20_cycles", cancelled == 20, cancellations=cancelled)

            tricky = work / "mix_vocals.demo.wav"
            tricky.write_bytes(source.read_bytes())
            result = pipeline.run_pipeline(str(tricky), {"vocals", "drums"},
                                           work / "mapping", "models", include_mp3=False)
            record("stem_mapping_embedded_marker", len(result["vocals"]) == 1,
                   files={key: [Path(path).name for path in paths] for key, paths in result.items()})

            for index, name in enumerate(("Été ' ; test.wav", "--input.wav", "歌曲.wav")):
                named_source = work / name
                named_source.write_bytes(source.read_bytes())
                result = pipeline.run_pipeline(str(named_source), {"vocals", "drums", "bass", "guitar", "piano", "instrumental"},
                                               work / f"names-{index}", "models")
                files = [Path(path) for paths in result.values() for path in paths]
                formats_valid = True
                for path in files:
                    if path.suffix == ".wav":
                        formats_valid &= sf.info(path).subtype == "PCM_24"
                    else:
                        probe = subprocess.run(
                            ["ffprobe", "-v", "error", "-select_streams", "a:0",
                             "-show_entries", "stream=bit_rate", "-of", "json", str(path)],
                            capture_output=True, text=True, check=True, timeout=10,
                        )
                        formats_valid &= json.loads(probe.stdout)["streams"][0]["bit_rate"] == "320000"
                record(f"six_stems_real_codecs_name_{index}", len(files) == 12
                       and all(path.is_file() and path.stat().st_size for path in files) and formats_valid,
                       deliverables=len(files), wav24_and_mp3_320k_verified=bool(formats_valid))

        long_source = work / "long.wav"
        block = np.zeros((65536, 2))
        with sf.SoundFile(long_source, "w", samplerate=44100, channels=2, subtype="FLOAT") as target:
            for _ in range(81):
                target.write(block)
        tracemalloc.start()
        start = time.monotonic()
        to_wav24(str(long_source), str(work / "long24.wav"))
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        record("wav_export_120s_memory", sf.info(work / "long24.wav").subtype == "PCM_24"
               and peak < 8 * 1024 * 1024, python_peak_bytes=peak,
               source_bytes=long_source.stat().st_size, seconds=round(time.monotonic() - start, 3))

        start = time.monotonic()
        try:
            to_mp3_320(str(long_source), str(work / "cancel.mp3"), cancel_requested=lambda: True)
        except CancelledError:
            record("mp3_cooperative_cancel", not (work / "cancel.mp3").exists(),
                   seconds=round(time.monotonic() - start, 3))
        else:
            record("mp3_cooperative_cancel", False, detail="Encoding finished before cancellation")

        try:
            assets = validate_model_bundle(ROOT / "models", require_distributable=False)
        except ValueError as error:
            record("local_model_inventory", False, error=str(error))
        else:
            record("local_model_inventory", True, files=len(assets))

    report = {"python": sys.version.split()[0],
              "audio_separator": importlib.metadata.version("audio-separator"),
              "probes": results,
              "failed": sum(not entry["ok"] for entry in results)}
    (AUDIT / "stress-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Audit probes: {len(results)}, anomalies: {report['failed']}", flush=True)
    return int(bool(report["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
