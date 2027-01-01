"""Fourier analysis: find the dominant frequencies of each frame and quantize
them to the piano keys C1–C7, producing a list of note events."""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import find_peaks

from .notes import MIDI_MIN, NUM_NOTES, freq_to_midi, midi_to_freq, quantize

ANALYSIS_SR = 22050


@dataclass(frozen=True)
class AnalysisParams:
    window_size: int = 4096        # samples per FFT frame (at 22.05 kHz ≈ 186 ms)
    hop_size: int = 512            # step between frames (≈ 23 ms)
    zero_padding: int = 2          # FFT length = window_size * zero_padding
    max_polyphony: int = 4         # max simultaneous notes per frame
    peak_threshold_db: float = -30.0   # peaks weaker than (frame max + this) are ignored
    silence_threshold_db: float = -45.0  # frames quieter than (loudest frame + this) are silent
    min_note_ms: float = 70.0      # shorter notes are dropped
    smoothing_frames: int = 3      # median filter length over time (odd number)
    suppress_harmonics: bool = True
    fold_out_of_range: bool = True  # fold pitches outside C1–C7 by octaves
    min_freq: float = 30.0
    max_freq: float = 5000.0

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class NoteEvent:
    midi: int
    start: float     # seconds
    end: float       # seconds
    velocity: float  # 0..1

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class AnalysisResult:
    events: list[NoteEvent]
    roll: np.ndarray    # (frames, NUM_NOTES) magnitudes of the chosen notes
    times: np.ndarray   # frame centre times (s)
    duration: float     # input length (s)


def _frames(y: np.ndarray, win: int, hop: int) -> np.ndarray:
    if len(y) < win:
        y = np.pad(y, (0, win - len(y)))
    n = 1 + (len(y) - win) // hop
    return np.lib.stride_tricks.sliding_window_view(y, win)[::hop][:n]


def _frame_peaks(mag: np.ndarray, freqs: np.ndarray, lo: int, hi: int, rel_db: float):
    """Spectral peaks of one frame, with parabolic frequency refinement."""
    band = mag[lo:hi]
    if band.size < 3:
        return np.empty(0), np.empty(0)
    peak_max = band.max()
    if peak_max <= 0:
        return np.empty(0), np.empty(0)
    idx, _ = find_peaks(band, height=peak_max * 10 ** (rel_db / 20.0))
    if idx.size == 0:
        return np.empty(0), np.empty(0)
    idx = idx + lo
    # Parabolic interpolation on the log magnitude around each peak bin.
    a = np.log(mag[idx - 1] + 1e-12)
    b = np.log(mag[idx] + 1e-12)
    c = np.log(mag[idx + 1] + 1e-12)
    denom = a - 2 * b + c
    offset = np.where(np.abs(denom) > 1e-12, 0.5 * (a - c) / denom, 0.0)
    bin_hz = freqs[1] - freqs[0]
    return freqs[idx] + offset * bin_hz, mag[idx]


def _is_harmonic(f: float, kept: list[float], tol_semitones: float = 0.5) -> bool:
    for f0 in kept:
        ratio = f / f0
        n = round(ratio)
        if n >= 2 and abs(12 * np.log2(ratio / n)) < tol_semitones:
            return True
    return False


def analyze(y: np.ndarray, sr: int, params: AnalysisParams = AnalysisParams()) -> AnalysisResult:
    """Run the STFT, pick and quantize peaks, and build note events."""
    from .audio_io import resample

    y = resample(np.asarray(y, dtype=np.float32), sr, ANALYSIS_SR)
    sr = ANALYSIS_SR
    duration = len(y) / sr
    win, hop = params.window_size, params.hop_size
    n_fft = win * max(1, params.zero_padding)

    frames = _frames(y, win, hop)
    window = np.hanning(win).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, 1 / sr)
    times = (np.arange(len(frames)) * hop + win / 2) / sr

    # Search band: the piano range only, or wider when folding is enabled.
    if params.fold_out_of_range:
        f_lo, f_hi = params.min_freq, min(params.max_freq, sr / 2 * 0.95)
    else:
        f_lo, f_hi = midi_to_freq(MIDI_MIN - 0.5), midi_to_freq(MIDI_MIN + NUM_NOTES - 0.5)
    lo = max(1, int(np.searchsorted(freqs, f_lo)))
    hi = min(len(freqs) - 1, int(np.searchsorted(freqs, f_hi)))

    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1)) + 1e-12
    loud = 20 * np.log10(rms / rms.max()) > params.silence_threshold_db

    roll = np.zeros((len(frames), NUM_NOTES), dtype=np.float32)
    chunk = 256
    for start in range(0, len(frames), chunk):
        spec = np.abs(np.fft.rfft(frames[start:start + chunk] * window, n=n_fft, axis=1))
        for j, mag in enumerate(spec):
            fi = start + j
            if not loud[fi]:
                continue
            pf, pm = _frame_peaks(mag, freqs, lo, hi, params.peak_threshold_db)
            if pf.size == 0:
                continue
            order = np.argsort(pm)[::-1]
            kept_f: list[float] = []
            notes: dict[int, float] = {}
            for k in order:
                f, m = float(pf[k]), float(pm[k])
                if f <= 0:
                    continue
                if params.suppress_harmonics and _is_harmonic(f, kept_f):
                    continue
                key = quantize(float(freq_to_midi(f)), params.fold_out_of_range)
                if key is None:
                    continue
                kept_f.append(f)
                notes[key] = max(notes.get(key, 0.0), m)
                if len(notes) >= params.max_polyphony:
                    break
            for key, m in notes.items():
                roll[fi, key - MIDI_MIN] = m

    active = roll > 0
    k = max(1, int(params.smoothing_frames) | 1)  # force odd
    if k > 1:
        active = median_filter(active.astype(np.uint8), size=(k, 1), mode="constant") > 0

    events = _extract_events(active, roll, times, hop / sr, params.min_note_ms / 1000.0)
    return AnalysisResult(events=events, roll=roll * active, times=times, duration=duration)


def _extract_events(active, roll, times, frame_dt, min_dur) -> list[NoteEvent]:
    peak = roll.max() if roll.size and roll.max() > 0 else 1.0
    events: list[NoteEvent] = []
    for col in range(active.shape[1]):
        a = np.concatenate([[0], active[:, col].astype(np.int8), [0]])
        diff = np.diff(a)
        starts, ends = np.flatnonzero(diff == 1), np.flatnonzero(diff == -1)
        for s, e in zip(starts, ends):
            start = max(0.0, times[s] - frame_dt / 2)
            end = times[e - 1] + frame_dt / 2
            if end - start < min_dur:
                continue
            mags = roll[s:e, col]
            mags = mags[mags > 0]
            level_db = 20 * np.log10((mags.mean() if mags.size else peak * 0.1) / peak)
            velocity = float(np.clip(1 + level_db / 40.0, 0.15, 1.0))  # 40 dB range
            events.append(NoteEvent(MIDI_MIN + col, float(start), float(end), velocity))
    events.sort(key=lambda ev: (ev.start, ev.midi))
    return events
