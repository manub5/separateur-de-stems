"""End-to-end separation on a short synthetic signal.

The slow test loads a real model and may download it (network required).
"""

import os

import pytest
import soundfile as sf

from separateur_de_stems.core.process import SubprocessSeparator


def test_synth_wav_is_readable(synth_wav):
    info = sf.info(synth_wav)
    assert info.frames > 0
    assert info.samplerate == 44100
    assert info.channels == 1


@pytest.mark.slow
def test_separate_lightest_model_full_pipeline_synthetic(synth_wav, tmp_path):
    # htdemucs_6s is the smallest selected weight set. Exercise the real child,
    # model, WAV/MP3 codecs, result transport and transactional publication.
    output = tmp_path / "stems"
    runner = SubprocessSeparator({"model_dir": "models", "output_dir": str(output)})
    try:
        result = runner.run(synth_wav, {"guitar", "piano"})
    finally:
        runner.cancel()

    assert set(result) == {"guitar", "piano"}
    for paths in result.values():
        assert len(paths) == 2
        for path in paths:
            assert os.path.isfile(path)
            assert os.path.getsize(path) > 0
            if path.endswith(".wav"):
                info = sf.info(path)
                assert info.subtype == "PCM_24"
                assert info.frames > 0
                samples, _ = sf.read(path, dtype="int32")
                assert (samples & 0xFF00).any(), "Model output was quantized to 16 bits"
    assert not list(output.glob(".stem-run-*"))
