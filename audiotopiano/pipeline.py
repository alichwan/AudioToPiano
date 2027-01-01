"""End-to-end conversion: audio in -> note events + piano audio out."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .analysis import AnalysisParams, AnalysisResult, analyze
from .audio_io import encode_audio, load_audio
from .synth import OUTPUT_SR, render, to_midi_bytes


@dataclass
class Conversion:
    analysis: AnalysisResult
    piano: np.ndarray       # synthesized signal at OUTPUT_SR
    original: np.ndarray    # decoded input (mono)
    original_sr: int

    def piano_mp3(self) -> bytes:
        return encode_audio(self.piano, OUTPUT_SR, "mp3")

    def piano_wav(self) -> bytes:
        return encode_audio(self.piano, OUTPUT_SR, "wav")

    def midi(self) -> bytes:
        return to_midi_bytes(self.analysis.events)


def convert(source: str | Path | bytes, filename: str | None = None,
            params: AnalysisParams = AnalysisParams()) -> Conversion:
    y, sr = load_audio(source, filename)
    if y.size == 0:
        raise ValueError("The audio is empty.")
    result = analyze(y, sr, params)
    piano = render(result.events, result.duration)
    return Conversion(analysis=result, piano=piano, original=y, original_sr=sr)
