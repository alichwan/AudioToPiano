"""A small additive 'piano' synthesizer plus a minimal MIDI file writer."""

from __future__ import annotations

import struct

import numpy as np

from .analysis import NoteEvent
from .notes import midi_to_freq

OUTPUT_SR = 44100
RELEASE_S = 0.12
INHARMONICITY = 0.0004
MAX_HARMONICS = 12


def piano_tone(midi: int, duration: float, velocity: float, sr: int = OUTPUT_SR) -> np.ndarray:
    """Synthesize one piano-like note: slightly inharmonic partials with a fast
    attack, a two-stage exponential decay and a short release at note-off."""
    f0 = float(midi_to_freq(midi))
    total = duration + RELEASE_S
    t = np.arange(int(total * sr), dtype=np.float32) / sr

    n = np.arange(1, MAX_HARMONICS + 1, dtype=np.float32)
    fn = n * f0 * np.sqrt(1 + INHARMONICITY * n**2)
    keep = fn < sr * 0.45
    n, fn = n[keep], fn[keep]
    # Louder notes are brighter: higher partials roll off slower.
    rolloff = 2.2 - 0.9 * velocity
    amps = 1.0 / n**rolloff
    # Lower notes ring longer; higher partials die faster.
    tau = 1.8 * (261.63 / f0) ** 0.6
    taus = tau / (1 + 0.6 * (n - 1))

    env = 0.65 * np.exp(-t[:, None] / (taus * 0.15)) + 0.35 * np.exp(-t[:, None] / taus)
    partials = np.sin(2 * np.pi * fn * t[:, None] + n) * amps * env
    tone = partials.sum(axis=1)

    attack = 1 - np.exp(-t / 0.0025)
    release = np.where(t > duration, np.exp(-(t - duration) / (RELEASE_S / 4)), 1.0)
    tone *= attack * release
    tone /= amps.sum()
    return (tone * velocity).astype(np.float32)


def render(events: list[NoteEvent], duration: float, sr: int = OUTPUT_SR) -> np.ndarray:
    """Mix all note events into a single mono signal normalized to -1 dBFS."""
    out = np.zeros(int((duration + RELEASE_S) * sr) + 1, dtype=np.float32)
    for ev in events:
        tone = piano_tone(ev.midi, ev.duration, ev.velocity, sr)
        i = int(ev.start * sr)
        seg = out[i:i + len(tone)]
        seg += tone[: len(seg)]
    peak = np.abs(out).max()
    if peak > 0:
        out = np.tanh(out / peak * 1.2) / np.tanh(1.2) * 0.89
    return out


def to_midi_bytes(events: list[NoteEvent], ticks_per_beat: int = 480, bpm: float = 120.0) -> bytes:
    """Encode note events as a Standard MIDI File (format 0, acoustic piano)."""
    ticks_per_s = ticks_per_beat * bpm / 60.0

    def varlen(v: int) -> bytes:
        buf = [v & 0x7F]
        v >>= 7
        while v:
            buf.append((v & 0x7F) | 0x80)
            v >>= 7
        return bytes(reversed(buf))

    msgs = []  # (tick, order, bytes) — note-offs before note-ons at the same tick
    for ev in events:
        vel = max(1, min(127, int(round(ev.velocity * 127))))
        msgs.append((int(round(ev.start * ticks_per_s)), 1, bytes([0x90, ev.midi, vel])))
        msgs.append((int(round(ev.end * ticks_per_s)), 0, bytes([0x80, ev.midi, 0])))
    msgs.sort(key=lambda m: (m[0], m[1]))

    tempo = int(round(60_000_000 / bpm))
    track = bytearray(b"\x00\xff\x51\x03" + tempo.to_bytes(3, "big"))
    track += b"\x00\xc0\x00"  # program change: Acoustic Grand Piano
    last = 0
    for tick, _, data in msgs:
        track += varlen(tick - last) + data
        last = tick
    track += b"\x00\xff\x2f\x00"  # end of track

    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, ticks_per_beat)
    return header + b"MTrk" + struct.pack(">I", len(track)) + bytes(track)
