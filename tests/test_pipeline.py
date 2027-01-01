import numpy as np

from audiotopiano.analysis import AnalysisParams, analyze
from audiotopiano.audio_io import encode_audio, load_audio
from audiotopiano.notes import MIDI_MAX, MIDI_MIN, midi_to_freq, midi_to_name, quantize
from audiotopiano.pipeline import convert
from audiotopiano.synth import to_midi_bytes

SR = 44100


def tone(freq, dur, sr=SR, amp=0.5):
    t = np.arange(int(dur * sr)) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_range_names():
    assert midi_to_name(MIDI_MIN) == "A2"
    assert midi_to_name(MIDI_MAX) == "G6"
    assert abs(midi_to_freq(69) - 440) < 1e-9


def test_quantize_fold_and_drop():
    assert quantize(60.3, fold=False) == 60
    assert quantize(30, fold=False) is None
    assert quantize(30, fold=True) == 54          # 30 + 24
    assert quantize(100, fold=True) == 88         # 100 - 12


def test_detects_melody():
    melody = [60, 64, 67, 72]  # C4 E4 G4 C5
    y = np.concatenate([tone(midi_to_freq(m), 0.5) for m in melody])
    events = analyze(y, SR).events
    detected = [e.midi for e in events]
    assert detected == melody
    for ev, expected_start in zip(events, [0, 0.5, 1.0, 1.5]):
        assert abs(ev.start - expected_start) < 0.12


def test_detects_chord():
    y = sum(tone(midi_to_freq(m), 1.0, amp=0.3) for m in (57, 61, 64))  # A3 C#4 E4
    notes = {e.midi for e in analyze(y, SR, AnalysisParams(suppress_harmonics=False)).events}
    assert notes == {57, 61, 64}


def test_silence_gives_no_notes():
    assert analyze(np.zeros(SR, dtype=np.float32), SR).events == []


def test_mp3_roundtrip_and_convert():
    y = np.concatenate([tone(midi_to_freq(m), 0.4) for m in (69, 76)])
    mp3 = encode_audio(y, SR, "mp3")
    decoded, sr = load_audio(mp3, "x.mp3")
    assert sr == SR and abs(len(decoded) - len(y)) < SR * 0.1
    conv = convert(mp3, "x.mp3")
    assert [e.midi for e in conv.analysis.events] == [69, 76]
    piano, psr = load_audio(conv.piano_mp3(), "piano.mp3")
    assert psr == 44100 and np.abs(piano).max() > 0.1
    assert conv.midi().startswith(b"MThd")


def test_midi_bytes_structure():
    from audiotopiano.analysis import NoteEvent
    data = to_midi_bytes([NoteEvent(60, 0.0, 0.5, 0.8)])
    assert data[:4] == b"MThd" and b"MTrk" in data and data.endswith(b"\xff\x2f\x00")
