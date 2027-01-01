"""Musical note helpers for the A2–G6 piano range."""

from __future__ import annotations

import numpy as np

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

MIDI_MIN = 45  # A2  (110.00 Hz)
MIDI_MAX = 91  # G6  (1567.98 Hz)
MIDI_RANGE = np.arange(MIDI_MIN, MIDI_MAX + 1)
NUM_NOTES = len(MIDI_RANGE)  # 47 keys


def midi_to_freq(midi: float | np.ndarray) -> float | np.ndarray:
    """Equal temperament, A4 = 440 Hz."""
    return 440.0 * 2.0 ** ((np.asarray(midi, dtype=float) - 69.0) / 12.0)


def freq_to_midi(freq: float | np.ndarray) -> float | np.ndarray:
    """Fractional MIDI number of a frequency (Hz)."""
    return 69.0 + 12.0 * np.log2(np.asarray(freq, dtype=float) / 440.0)


def midi_to_name(midi: int) -> str:
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def is_black(midi: int) -> bool:
    return "#" in NOTE_NAMES[midi % 12]


def quantize(midi_float: float, fold: bool) -> int | None:
    """Round a fractional MIDI number to the nearest available piano key.

    Out-of-range pitches are either folded by octaves into A2–G6 (``fold=True``)
    or discarded (returns ``None``).
    """
    m = int(round(midi_float))
    if MIDI_MIN <= m <= MIDI_MAX:
        return m
    if not fold:
        return None
    while m < MIDI_MIN:
        m += 12
    while m > MIDI_MAX:
        m -= 12
    return m
