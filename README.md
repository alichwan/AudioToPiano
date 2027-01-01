# 🎹 AudioToPiano

Record or upload any audio. AudioToPiano uses the Fourier transform to find the
main frequencies, snaps each one to the nearest piano key between **C1 (32.7 Hz)
and C7 (2093 Hz)** (73 keys), and plays the audio back using only those notes.

![Piano view](docs/piano.png)

## Features

- **Record** from your microphone or **upload** a file (WAV, MP3, FLAC, OGG, AIFF.
  M4A, AAC, WebM and Opus also work if `ffmpeg` is installed).
- **Animated piano**: notes fall toward a keyboard and keys light up while they play.
  You can switch between the piano version and the original at the same position,
  and click any key to hear it.
- **Export** the piano-only audio as **MP3** (or WAV), and the notes as a **MIDI** file.
- Analysis settings you can change: polyphony, thresholds, minimum note length,
  harmonic suppression, octave folding and FFT window/hop.
- A **command-line interface** for batch conversion.

## Installation

Requires Python 3.13 (set up with [pyenv](https://github.com/pyenv/pyenv)).

```bash
git clone git@github.com:alichwan/AudioToPiano.git
cd AudioToPiano

pyenv local 3.13.1
python -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

You don't need `ffmpeg` for MP3 or WAV: MP3 reading and writing comes with
`soundfile`/libsndfile. Install it only if you need other formats:

```bash
brew install ffmpeg      # macOS
```

## Usage

### Web app

```bash
source venv/bin/activate
streamlit run app.py
```

Your browser opens at <http://localhost:8501>.

1. **Upload a file** tab: drag in an audio file, or
   **Record** tab: click the microphone, speak, sing, whistle or play, then stop.
   (The browser asks for microphone permission the first time.)
2. The app analyzes the audio right away and shows:
   - summary metrics (duration, number of notes, keys used, range),
   - the **piano**: press ▶ to play. Use **Piano / Original** to compare the two,
   - the full **note list** (start, duration, note, velocity).
3. **Save**: download the piano audio as **MP3** or WAV, or the notes as **MIDI**.

If you upload a file and also record, the uploaded file is used. Remove it
(✕) to use the recording.

#### Settings (sidebar)

| Setting | What it does | Tip |
|---|---|---|
| Max simultaneous notes | Number of strongest frequencies kept per frame | 1–20. Use 1 for a solo voice or whistle, 4–6 for chords, 12–20 to follow the original more closely (turn off "Suppress harmonics" too) |
| Peak threshold (dB) | Ignores peaks this much weaker than the strongest peak in the frame | Raise it (e.g. −20) if you get too many notes |
| Silence gate (dB) | Frames this much quieter than the loudest frame stay silent | Raise it (e.g. −35) to cut background noise |
| Minimum note length (ms) | Drops very short notes | 100–150 ms for cleaner melodies |
| Suppress harmonics | Ignores overtones (2×, 3×, … of a stronger peak) | Turn off to keep more timbre |
| Fold out-of-range pitches | Moves pitches outside C1–C7 by octaves into the range instead of dropping them | Keep on for whistles and low voices |
| FFT window / hop | Frequency vs. time resolution trade-off | 8192–16384 for low bass notes (C1–C2 are only ~2–4 Hz apart), 2048 for fast passages |

### Command line

```bash
python -m audiotopiano song.mp3                       # -> song_piano.mp3
python -m audiotopiano song.wav -o out.mp3 --midi out.mid
python -m audiotopiano voice.wav --polyphony 1 --min-note-ms 120 --list-notes
```

Options:

```
-o, --output PATH      output .mp3 or .wav (default: <input>_piano.mp3)
--midi PATH            also write a MIDI file
--polyphony N          max simultaneous notes (default 4)
--threshold DB         peak threshold relative to frame max (default -30)
--silence DB           silence gate relative to loudest frame (default -45)
--min-note-ms MS       minimum note duration (default 70)
--window N / --hop N   FFT window and hop size in samples at 22.05 kHz
--keep-harmonics       disable harmonic suppression
--no-fold              drop pitches outside C1–C7 instead of folding them
--list-notes           print every detected note
```

### As a library

```python
from audiotopiano import convert, AnalysisParams

conv = convert("song.mp3", params=AnalysisParams(max_polyphony=2))
for note in conv.analysis.events[:10]:
    print(note.midi, note.start, note.end, note.velocity)
open("song_piano.mp3", "wb").write(conv.piano_mp3())
open("song.mid", "wb").write(conv.midi())
```

## How it works

1. **Decode and resample**: the input is mixed down to mono and resampled to 22.05 kHz.
2. **Short-time Fourier transform**: 4096-sample Hann-windowed frames (≈186 ms)
   with 2× zero padding, every 512 samples (≈23 ms).
3. **Peak picking**: spectral peaks above the threshold are found in each frame,
   and parabolic interpolation refines their frequency.
4. **Harmonic suppression** (optional): peaks close to an integer multiple of a
   stronger peak are treated as overtones and skipped.
5. **Quantization**: each frequency becomes `midi = 69 + 12·log2(f / 440)`,
   rounded to the nearest key and folded into C1–C7 (MIDI 24–96). The strongest
   *N* keys per frame are kept.
6. **Note tracking**: a median filter over time removes flicker, runs of active
   frames become notes, and short notes are dropped. Velocity comes from the
   average peak level.
7. **Synthesis**: each note is rendered with a small additive "piano" model
   (slightly inharmonic partials, a fast attack, a two-stage decay and a release),
   then everything is mixed and normalized and encoded as MP3 at 44.1 kHz.

## Project layout

```
app.py                     Streamlit web app
audiotopiano/
  notes.py                 note names, MIDI <-> Hz, quantization to C1–C7
  audio_io.py              decoding (soundfile, ffmpeg fallback) and MP3/WAV encoding
  analysis.py              STFT, peak picking, quantization, note tracking
  synth.py                 piano synthesizer and MIDI writer
  pipeline.py              end-to-end convert()
  piano_view.py            HTML/JS piano visualizer
  __main__.py              command-line interface
tests/                     pytest suite
```

## Running the tests

```bash
source venv/bin/activate
python -m pytest
```

## Troubleshooting

- **"Could not decode …"**: the format needs ffmpeg (`brew install ffmpeg`), or the
  file is damaged.
- **Too many or random notes**: raise the peak threshold and the silence gate, lower
  the polyphony, and increase the minimum note length.
- **Missing or wrong low notes**: use a larger FFT window (8192 or 16384). Below C2,
  neighbouring keys are only a few Hz apart, so the default window can't always tell them apart.
- **Recording doesn't start**: allow microphone access for `localhost` in your browser.
