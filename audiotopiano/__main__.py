"""Command line interface: python -m audiotopiano input.mp3 -o piano.mp3"""

from __future__ import annotations

import argparse
from pathlib import Path

from .analysis import AnalysisParams
from .notes import midi_to_name
from .pipeline import convert


def main(argv: list[str] | None = None) -> None:
    d = AnalysisParams()
    p = argparse.ArgumentParser(prog="audiotopiano",
                                description="Convert audio into piano notes (A2–G6).")
    p.add_argument("input", type=Path, help="input audio file (wav, mp3, flac, ogg, aiff, ...)")
    p.add_argument("-o", "--output", type=Path, help="output audio (.mp3 or .wav); "
                   "default: <input>_piano.mp3")
    p.add_argument("--midi", type=Path, help="also write a .mid file")
    p.add_argument("--polyphony", type=int, default=d.max_polyphony)
    p.add_argument("--threshold", type=float, default=d.peak_threshold_db,
                   help="peak threshold in dB relative to each frame's max")
    p.add_argument("--silence", type=float, default=d.silence_threshold_db,
                   help="silence gate in dB relative to the loudest frame")
    p.add_argument("--min-note-ms", type=float, default=d.min_note_ms)
    p.add_argument("--window", type=int, default=d.window_size)
    p.add_argument("--hop", type=int, default=d.hop_size)
    p.add_argument("--keep-harmonics", action="store_true", help="disable harmonic suppression")
    p.add_argument("--no-fold", action="store_true",
                   help="drop pitches outside A2–G6 instead of folding them by octaves")
    p.add_argument("--list-notes", action="store_true", help="print every detected note")
    a = p.parse_args(argv)

    params = AnalysisParams(
        window_size=a.window, hop_size=a.hop, max_polyphony=a.polyphony,
        peak_threshold_db=a.threshold, silence_threshold_db=a.silence,
        min_note_ms=a.min_note_ms, suppress_harmonics=not a.keep_harmonics,
        fold_out_of_range=not a.no_fold,
    )
    conv = convert(a.input, params=params)
    out = a.output or a.input.with_name(f"{a.input.stem}_piano.mp3")
    out.write_bytes(conv.piano_wav() if out.suffix.lower() == ".wav" else conv.piano_mp3())
    print(f"{len(conv.analysis.events)} notes -> {out}")
    if a.midi:
        a.midi.write_bytes(conv.midi())
        print(f"MIDI -> {a.midi}")
    if a.list_notes:
        for ev in conv.analysis.events:
            print(f"{ev.start:8.3f}s  {ev.duration:6.3f}s  {midi_to_name(ev.midi):>4}  vel={ev.velocity:.2f}")


if __name__ == "__main__":
    main()
