"""MPS recovery remains visible and translated in the existing Qt UI."""

import pytest

from separateur_de_stems.ui import i18n
from separateur_de_stems.ui.main_window import MainWindow
from separateur_de_stems.ui.settings import Settings
from separateur_de_stems.ui.worker import SeparationWorker


def local_settings(tmp_path):
    from PySide6.QtCore import QSettings
    settings = Settings.__new__(Settings)
    settings._settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.language = "en"
    return settings


@pytest.mark.parametrize("language, phrase", [("en", "memory"), ("fr", "mémoire")])
def test_recovery_messages_are_translated(qapp, language, phrase):
    i18n.install_translators(qapp, language)
    try:
        worker = SeparationWorker.__new__(SeparationWorker)
        # QObject.tr requires a fully initialized Qt object.
        from PySide6.QtCore import QThread
        QThread.__init__(worker)
        smaller = worker._translated_stage("mps.retry_smaller")
        cpu = worker._translated_stage("mps.retry_cpu")
        assert "MPS" in smaller and phrase in smaller.lower()
        assert "CPU" in cpu and phrase in cpu.lower()
        assert "MPS" in worker._format_error(
            "MPS memory exhausted; CPU retry failed for model.ckpt. Details: allocation failed"
        )
        assert phrase in worker._format_error(
            "MPS memory exhausted; CPU retry failed for model.ckpt. Details: allocation failed"
        ).lower()
    finally:
        i18n.install_translators(qapp, "en")


def test_error_details_are_visible_in_status(qtbot, tmp_path):
    window = MainWindow(settings=local_settings(tmp_path), asset_checker=lambda _: {})
    qtbot.addWidget(window)
    window.on_failed("MPS memory exhausted; CPU retry failed: allocation failed")
    assert "CPU" in window.status_label.text()
    assert "allocation failed" in window.status_label.text()
    assert "allocation failed" in window.log_view.toPlainText()


def test_recovery_progress_is_kept_in_log(qtbot, tmp_path):
    window = MainWindow(settings=local_settings(tmp_path), asset_checker=lambda _: {})
    qtbot.addWidget(window)
    message = "MPS memory exhausted: retrying on CPU (slower)."
    window.on_progress(45, message)
    window.on_progress(45, "Separating model model.ckpt")
    assert message in window.log_view.toPlainText()
