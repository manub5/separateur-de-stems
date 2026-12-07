"""Launch multiple real desktop commands against an isolated Qt runtime."""

import json
import os
from pathlib import Path
import subprocess


def test_concurrent_launches_relay_and_restart_after_crash(tmp_path, synth_wav, qtbot):
    command = Path(__file__).resolve().parents[2] / ".venv/bin/separateur-de-stems-ui"
    report = tmp_path / "window.json"
    home = tmp_path / "home"
    home.mkdir()
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    environment = {
        **os.environ,
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / "config"),
        "XDG_DATA_HOME": str(home / "data"),
        "XDG_STATE_HOME": str(home / "state"),
        "XDG_CACHE_HOME": str(home / "cache"),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_SESSION_ID": "test-session",
        "DISPLAY": ":123",
        "QT_QPA_PLATFORM": "offscreen",
        "PYTHONPATH": str(tmp_path),
        "TMPDIR": str(tmp_path),
        "STEMS_TEST_REPORT": str(report),
    }
    (tmp_path / "sitecustomize.py").write_text(
        """
import json
import os
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from separateur_de_stems.ui.main_window import MainWindow, _RunPhase

original_exec = QApplication.exec

def probe_exec(app):
    def snapshot():
        window, = [widget for widget in app.topLevelWidgets() if isinstance(widget, MainWindow)]
        report = Path(os.environ["STEMS_TEST_REPORT"])
        if report.with_suffix(".closing").exists():
            window._transition_run(phase=_RunPhase.CLOSED)
        payload = {
            "pid": os.getpid(),
            "files": [window.file_list.item(i).path for i in range(window.file_list.count())],
            "closing": window._run.phase.closing,
        }
        temporary = report.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(payload), encoding="utf-8")
        temporary.replace(report)
    timer = QTimer(app)
    timer.timeout.connect(snapshot)
    timer.start(20)
    return original_exec()

QApplication.exec = probe_exec
""",
        encoding="utf-8",
    )
    files = [tmp_path / f"Été voix {index}.wav" for index in range(3)]
    for path in files:
        path.write_bytes(Path(synth_wav).read_bytes())

    processes = []

    def launch(*args, env=environment):
        process = subprocess.Popen([str(command), *args], cwd=tmp_path, env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        processes.append(process)
        return process

    def state():
        return json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}

    try:
        left = launch("--file", files[0].name, "--file", files[1].name)
        service_environment = {key: value for key, value in environment.items()
                               if key != "XDG_SESSION_ID"}
        right = launch("--file", files[2].name, env=service_environment)
        qtbot.waitUntil(
            lambda: set(state().get("files", [])) == set(map(str, files)), timeout=8000,
        )
        primary, secondary = (left, right) if state()["pid"] == left.pid else (right, left)
        assert primary.poll() is None
        assert secondary.wait(timeout=5) == 0
        assert launch().wait(timeout=5) == 0
        assert len(state()["files"]) == 3
        unknown = subprocess.run(
            [str(command), "--file", "absent.wav"], cwd=tmp_path, env=environment,
            capture_output=True, text=True, timeout=8,
        )
        assert unknown.returncode != 0 and "absent.wav" in unknown.stderr
        report.with_suffix(".closing").touch()
        qtbot.waitUntil(lambda: state().get("closing", False))
        assert launch("--file", files[0].name).wait(timeout=5) != 0
        assert len(state()["files"]) == 3
        primary.kill()
        primary.wait(timeout=5)
        report.with_suffix(".closing").unlink()
        restarted = launch("--file", files[0].name)
        qtbot.waitUntil(lambda: state().get("pid") == restarted.pid, timeout=8000)
        assert state()["files"] == [str(files[0])]
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
