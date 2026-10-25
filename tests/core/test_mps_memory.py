"""Exercise the existing engine on simulated Apple Silicon, without Metal."""

import threading
import weakref

import pytest

from separateur_de_stems.core import engine as engine_mod
from separateur_de_stems.core.errors import CancelledError, OutputError
from separateur_de_stems.core.models import STEM_TO_MODEL


OOM = "MPS backend out of memory. Tried to allocate 240 MiB"


def setup_engine(tmp_path, monkeypatch, failures=(), phase="separate", apple=True):
    source = tmp_path / "signal.wav"
    source.write_bytes(b"synthetic placeholder")
    options, references, cleanups = [], [], []
    monkeypatch.setattr(engine_mod, "is_apple_silicon", lambda: apple, raising=False)
    monkeypatch.setattr(engine_mod, "_release_mps_memory", lambda: cleanups.append(
        all(ref() is None for ref in references)
    ), raising=False)

    def factory(**kwargs):
        index = len(options)
        options.append(kwargs)
        if phase == "construct" and index < len(failures):
            raise RuntimeError(failures[index])

        class Backend:
            def load_model(self, filename):
                if phase == "load" and index < len(failures):
                    raise RuntimeError(failures[index])

            def separate(self, path):
                if phase == "separate" and index < len(failures):
                    raise RuntimeError(failures[index])
                return ["signal_(Vocals).wav", "signal_(Drums).wav"]

        backend = Backend()
        references.append(weakref.ref(backend))
        return backend

    engine = engine_mod.SeparationEngine(
        str(tmp_path / "models"), str(tmp_path / "out"),
        separator_factory=factory,
        catalog_fetcher=lambda _: {name: {} for name in STEM_TO_MODEL.values()},
    )
    return engine, str(source), options, cleanups


def test_mps_short_segments_and_release_between_models(tmp_path, monkeypatch):
    engine, source, options, cleanups = setup_engine(tmp_path, monkeypatch)
    engine.run(source, {"vocals", "drums"})
    assert len(options) == 2
    for config in options:
        assert config["mdxc_params"] == {
            "segment_size": 128, "override_model_segment_size": True, "batch_size": 1,
        }
        assert config["mdx_params"]["batch_size"] == 1
        assert config["demucs_params"]["segment_size"] == 4
    assert cleanups == [True, True]


@pytest.mark.parametrize("phase", ["construct", "load", "separate"])
@pytest.mark.parametrize("failures", [(OOM,), (OOM, OOM)])
def test_mps_retries_smaller_then_cpu(tmp_path, monkeypatch, phase, failures):
    engine, source, options, cleanups = setup_engine(tmp_path, monkeypatch, failures, phase)
    messages = []
    assert "vocals" in engine.run(source, {"vocals"}, lambda p, m: messages.append(m))
    assert len(options) == len(failures) + 1
    assert options[1]["mdxc_params"]["segment_size"] == 64
    assert options[1]["demucs_params"]["segment_size"] == 2
    assert "mps.retry_smaller" in messages
    if len(failures) == 2:
        assert options[2]["_force_cpu"] is True
        assert "mps.retry_cpu" in messages
    assert cleanups == [True] * len(options)


def test_cpu_failure_after_mps_has_actionable_context(tmp_path, monkeypatch):
    engine, source, options, _ = setup_engine(tmp_path, monkeypatch, (OOM, OOM, "CPU allocation failed"))
    with pytest.raises(OutputError, match="MPS.*CPU.*CPU allocation failed"):
        engine.run(source, {"vocals"})
    assert len(options) == 3


@pytest.mark.parametrize("apple", [True, False])
def test_non_mps_error_is_not_retried(tmp_path, monkeypatch, apple):
    engine, source, options, _ = setup_engine(tmp_path, monkeypatch, ("CUDA out of memory",), apple=apple)
    with pytest.raises(OutputError, match="CUDA out of memory"):
        engine.run(source, {"vocals"})
    assert len(options) == 1
    if not apple:
        assert "mdxc_params" not in options[0]


@pytest.mark.parametrize("stage, count", [("mps.retry_smaller", 1), ("mps.retry_cpu", 2)])
def test_cancel_before_retry(tmp_path, monkeypatch, stage, count):
    engine, source, options, _ = setup_engine(tmp_path, monkeypatch, (OOM, OOM))
    cancel = threading.Event()

    def progress(percent, message):
        if message == stage:
            cancel.set()

    with pytest.raises(CancelledError):
        engine.run(source, {"vocals"}, progress, cancel)
    assert len(options) == count


def test_cpu_factory_sets_devices_before_load(tmp_path, monkeypatch):
    from audio_separator import separator as upstream
    import torch

    class Backend:
        def __init__(self, **kwargs):
            assert "_force_cpu" not in kwargs
            self.torch_device = torch.device("mps")
            self.torch_device_cpu = torch.device("cpu")
            self.torch_device_mps = self.torch_device

        def load_model(self, filename):
            assert self.torch_device.type == "cpu"
            assert self.torch_device_mps is None
            assert self.onnx_execution_provider == ["CPUExecutionProvider"]

    monkeypatch.setattr(upstream, "Separator", Backend)
    backend = engine_mod._lazy_separator_factory(output_dir=str(tmp_path), _force_cpu=True)
    backend.load_model("model.ckpt")


def test_release_mps_memory_collects_before_empty_cache(monkeypatch):
    import torch

    events = []
    monkeypatch.setattr(engine_mod.gc, "collect", lambda: events.append("gc"))
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: True)
    monkeypatch.setattr(torch.mps, "empty_cache", lambda: events.append("cache"))
    engine_mod._release_mps_memory()
    assert events == ["gc", "cache"]


def test_real_cleanup_reclaims_traceback_cycles_before_retry(tmp_path, monkeypatch):
    import gc
    import torch

    cleanup = engine_mod._release_mps_memory
    engine, source, options, _ = setup_engine(tmp_path, monkeypatch, (OOM, OOM))
    monkeypatch.setattr(engine_mod, "_release_mps_memory", cleanup)
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: True)
    references, released = [], []
    original_factory = engine._separator_factory

    def factory(**kwargs):
        assert all(ref() is None for ref in references)
        backend = original_factory(**kwargs)
        backend.cycle = backend
        references.append(weakref.ref(backend))
        return backend

    monkeypatch.setattr(torch.mps, "empty_cache", lambda: released.append(
        all(ref() is None for ref in references)
    ))
    monkeypatch.setenv("PYTORCH_MPS_HIGH_WATERMARK_RATIO", "0.85")
    import os
    engine._separator_factory = factory
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        engine.run(source, {"vocals"})
    finally:
        if was_enabled:
            gc.enable()
    assert len(options) == 3
    assert released == [True, True, True]
    assert os.environ["PYTORCH_MPS_HIGH_WATERMARK_RATIO"] == "0.85"


def test_linux_does_not_retry_mps_error(tmp_path, monkeypatch):
    engine, source, options, cleanups = setup_engine(tmp_path, monkeypatch, (OOM,), apple=False)
    with pytest.raises(OutputError, match="MPS backend out of memory"):
        engine.run(source, {"vocals"})
    assert len(options) == 1
    assert cleanups == []
