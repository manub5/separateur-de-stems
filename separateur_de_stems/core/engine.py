"""Separation engine orchestrating audio-separator models for the CLI."""

import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional

from separateur_de_stems.core.catalog import (
    fetch_catalog, verify_selected_models, validate_model_directory_override,
)
from separateur_de_stems.core.errors import (
    CancelledError,
    ModelUnavailableError,
    OutputError,
    StemSeparatorError,
    UnsupportedFormatError,
)
from separateur_de_stems.core.models import (
    STEM_TO_MODEL,
    SUPPORTED_EXTENSIONS,
    select_models,
)
from separateur_de_stems.core.platform import ffmpeg_executable


def _lazy_separator_factory(**kwargs):
    from audio_separator.separator import Separator

    kwargs["use_soundfile"] = True
    separator = Separator(**kwargs)
    return _FloatInputSeparator(separator, kwargs["output_dir"])


class _FloatInputSeparator:
    """Keep the upstream output writer in floating point until final WAV24 export."""

    def __init__(self, separator, output_dir):
        self._separator = separator
        self._output_dir = output_dir

    def load_model(self, filename):
        return self._separator.load_model(filename)

    def separate(self, input_path):
        # The upstream soundfile writer inherits the input subtype. Decode even
        # PCM16/lossy sources to FLOAT so model estimates are not quantized early.
        with tempfile.TemporaryDirectory(prefix=".decoded-", dir=self._output_dir) as folder:
            decoded = Path(folder) / f"{Path(input_path).stem}.wav"
            try:
                subprocess.run(
                    [ffmpeg_executable(), "-nostdin", "-v", "error", "-y", "-i",
                     str(input_path), "-c:a", "pcm_f32le", "-f", "wav", str(decoded)],
                    capture_output=True, check=True,
                )
            except (OSError, subprocess.CalledProcessError) as error:
                raise UnsupportedFormatError(f"Cannot decode {Path(input_path).name}: {error}") from error
            return self._separator.separate(str(decoded))


class SeparationEngine:
    """Run audio separation for a set of requested stems."""

    def __init__(
        self,
        model_dir: str,
        output_dir: str,
        log_level: int = logging.INFO,
        separator_factory=None,
        catalog_fetcher=fetch_catalog,
    ):
        self._model_dir = model_dir
        self._output_dir = output_dir
        self._log_level = log_level
        self._separator_factory = separator_factory or _lazy_separator_factory
        self._catalog_fetcher = catalog_fetcher

    def run(
        self,
        input_path: str,
        stems: set[str],
        progress_cb: Optional[Callable[[int, str], None]] = None,
        cancel_event=None,
    ) -> dict[str, str]:
        self._check_cancelled(cancel_event)

        if not stems:
            raise ModelUnavailableError("No stems requested")

        source = Path(input_path)
        if not source.is_file():
            raise UnsupportedFormatError(f"Input file not found: {input_path}")

        if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise UnsupportedFormatError(
                f"Unsupported input format: {source.suffix}"
            )

        try:
            validate_model_directory_override(self._model_dir)
            catalog = self._catalog_fetcher(self._model_dir)
        except StemSeparatorError:
            raise
        except Exception as error:  # noqa: BLE001
            raise ModelUnavailableError(
                f"Cannot build model catalogue: {error}"
            ) from error
        verify_selected_models(catalog, stems)

        models = select_models(stems)
        self._prepare_output_dir()

        self._report(progress_cb, 0, "Starting separation")

        collected: dict[str, str] = {}
        total = len(models)
        for index, model in enumerate(models):
            self._check_cancelled(cancel_event)
            start = int(index * 90 / total)
            self._report(progress_cb, start, f"Loading model {model.filename}")

            outputs = self._run_model(
                model.filename, input_path, progress_cb,
                int((index + 0.5) * 90 / total), cancel_event,
            )
            self._collect(outputs, stems, collected, model.filename)

            self._check_cancelled(cancel_event)
            end = int((index + 1) * 90 / total)
            self._report(progress_cb, end, f"Finished model {model.filename}")

        missing = sorted(stems - collected.keys())
        if missing:
            raise OutputError(
                f"Requested stem(s) not found in model outputs: {', '.join(missing)}"
            )

        self._report(progress_cb, 100, "Separation complete")
        return collected

    def _run_model(self, filename, input_path, progress_cb, percent, cancel_event):
        self._check_cancelled(cancel_event)
        try:
            separator = self._separator_factory(
                model_file_dir=self._model_dir, output_dir=self._output_dir,
                output_format="WAV", log_level=self._log_level,
            )
        except StemSeparatorError:
            raise
        except Exception as error:  # noqa: BLE001
            raise ModelUnavailableError(
                f"Cannot construct separator for {filename}: {error}"
            ) from error
        try:
            separator.load_model(filename)
        except StemSeparatorError:
            raise
        except Exception as error:  # noqa: BLE001
            raise ModelUnavailableError(
                f"Cannot load model {filename}: {error}"
            ) from error
        self._report(progress_cb, percent, f"Separating model {filename}")
        return self._separate(separator, input_path, filename)

    def _prepare_output_dir(self) -> None:
        directory = Path(self._output_dir)
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise OutputError(
                f"Cannot create output directory {self._output_dir}: {error}"
            ) from error

        if not directory.is_dir():
            raise OutputError(f"Output path is not a directory: {self._output_dir}")
        if not os.access(directory, os.W_OK | os.X_OK):
            raise OutputError(
                f"Output directory is not writable: {self._output_dir}"
            )

    def _separate(self, separator, input_path: str, filename: str):
        try:
            return separator.separate(input_path)
        except StemSeparatorError:
            raise
        except (KeyboardInterrupt, SystemExit):
            raise
        except Exception as error:  # noqa: BLE001
            from audio_separator.separator import (
                AudioExportError,
                BatchSeparationError,
                InvalidAudioDataError,
            )

            if isinstance(error, InvalidAudioDataError):
                raise UnsupportedFormatError(str(error)) from error
            if isinstance(error, (AudioExportError, BatchSeparationError)):
                raise OutputError(str(error)) from error
            raise OutputError(
                f"Separation failed for {Path(input_path).name} "
                f"with model {filename}: {error}"
            ) from error

    def _collect(
        self,
        outputs,
        stems: set[str],
        collected: dict[str, str],
        model_filename: str,
    ) -> None:
        for output in outputs:
            resolved = self._resolve_output(output)
            stem = self._stem_from_output(output)
            if stem is None:
                continue
            if stem not in stems or stem in collected:
                continue
            if STEM_TO_MODEL.get(stem) != model_filename:
                continue
            collected[stem] = resolved

    def _resolve_output(self, output: str) -> str:
        path = Path(output)
        if not path.is_absolute():
            path = Path(self._output_dir) / path
        try:
            path.resolve().relative_to(Path(self._output_dir).resolve())
        except ValueError as error:
            raise OutputError(
                f"Model output is outside the private output directory: {output}"
            ) from error
        return str(path)

    def _stem_from_output(self, path: str) -> Optional[str]:
        basename = Path(path).stem
        lowered = basename.lower()
        known = sorted(STEM_TO_MODEL.keys(), key=len, reverse=True)
        best_stem: Optional[str] = None
        best_position = -1
        for stem in known:
            marker = f"({stem})"
            position = lowered.rfind(marker)
            while position != -1:
                after = position + len(marker)
                if after == len(lowered) or lowered[after] in "_. ":
                    break
                position = lowered.rfind(marker, 0, position)
            if position > best_position:
                best_position = position
                best_stem = stem
        return best_stem

    def _check_cancelled(self, cancel_event) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("Separation cancelled")

    def _report(self, progress_cb, percent: int, message: str) -> None:
        if progress_cb is not None:
            progress_cb(percent, message)
