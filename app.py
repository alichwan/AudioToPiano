"""AudioToPiano — Streamlit web app.

Run with:  streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import streamlit as st

from audiotopiano.analysis import AnalysisParams
from audiotopiano.audio_io import encode_audio, has_ffmpeg, resample, supported_extensions
from audiotopiano.notes import midi_to_name
from audiotopiano.piano_view import component_height, piano_html
from audiotopiano.pipeline import Conversion, convert

st.set_page_config(page_title="AudioToPiano", page_icon="🎹", layout="wide")


@st.cache_data(show_spinner=False, max_entries=8)
def run_conversion(raw: bytes, filename: str, params: dict) -> tuple[Conversion, bytes, bytes]:
    conv = convert(raw, filename, AnalysisParams(**params))
    y, sr = conv.original, conv.original_sr
    if sr > 48000:
        y, sr = resample(y, sr, 44100), 44100
    peak = float(np.abs(y).max()) or 1.0
    original_mp3 = encode_audio(y / peak * 0.95 if peak > 1 else y, sr, "mp3")
    return conv, conv.piano_mp3(), original_mp3


# ---------------------------------------------------------------- sidebar
d = AnalysisParams()
with st.sidebar:
    st.header("Analysis settings")
    polyphony = st.slider("Max simultaneous notes", 1, 20, d.max_polyphony,
                          help="How many of the strongest frequencies are kept per frame.")
    threshold = st.slider("Peak threshold (dB)", -60, -5, int(d.peak_threshold_db),
                          help="Peaks weaker than the frame's strongest peak by more than this are ignored.")
    silence = st.slider("Silence gate (dB)", -80, -10, int(d.silence_threshold_db),
                        help="Frames quieter than the loudest frame by more than this produce no notes.")
    min_note = st.slider("Minimum note length (ms)", 20, 400, int(d.min_note_ms), step=10)
    suppress = st.checkbox("Suppress harmonics", d.suppress_harmonics,
                           help="Ignore peaks that are integer multiples of a stronger peak (overtones).")
    fold = st.checkbox("Fold out-of-range pitches into C1–C7", d.fold_out_of_range,
                       help="If off, frequencies outside the piano range are dropped.")
    with st.expander("FFT"):
        window = st.select_slider("Window size (samples @ 22.05 kHz)", [1024, 2048, 4096, 8192, 16384],
                                  value=d.window_size,
                                  help="Larger = better frequency resolution, worse time resolution. Use 8192–16384 to separate the lowest notes (C1–C2).")
        hop = st.select_slider("Hop size", [128, 256, 512, 1024], value=d.hop_size)
        smoothing = st.slider("Time smoothing (frames)", 1, 9, d.smoothing_frames, step=2)

params = AnalysisParams(
    window_size=window, hop_size=hop, max_polyphony=polyphony,
    peak_threshold_db=float(threshold), silence_threshold_db=float(silence),
    min_note_ms=float(min_note), smoothing_frames=smoothing,
    suppress_harmonics=suppress, fold_out_of_range=fold,
).as_dict()

# ---------------------------------------------------------------- input
st.title("🎹 AudioToPiano")
st.caption("Record or upload audio → Fourier analysis → dominant frequencies quantized "
           "to the piano keys **C1–C7** → re-synthesized with piano notes only.")

tab_upload, tab_record = st.tabs(["📁 Upload a file", "🎙️ Record"])
raw, filename = None, None
with tab_upload:
    exts = supported_extensions()
    up = st.file_uploader("Audio file", type=exts)
    if not has_ffmpeg():
        st.caption("Tip: install ffmpeg to also open m4a / aac / webm / opus files.")
    if up is not None:
        raw, filename = up.getvalue(), up.name
with tab_record:
    rec = st.audio_input("Record from your microphone", sample_rate=44100)
    st.caption("Mic greyed out? Open the app at **http://localhost:8501** in Chrome, Safari "
               "or Firefox (not a Network/IP URL or an embedded preview), allow the microphone "
               "prompt, and check *System Settings → Privacy & Security → Microphone* for "
               "your browser.")
    if rec is not None and raw is None:
        raw, filename = rec.getvalue(), "recording.wav"
    elif rec is not None:
        st.info("A file is uploaded too — remove it to use the recording.")

if raw is None:
    st.info("Upload a file or record something to get started.")
    st.stop()

# ---------------------------------------------------------------- analysis
try:
    with st.spinner("Analyzing frequencies and synthesizing piano…"):
        conv, piano_mp3, original_mp3 = run_conversion(raw, filename, params)
except Exception as err:  # noqa: BLE001
    st.error(f"Could not process the audio: {err}")
    st.stop()

events = conv.analysis.events
c1, c2, c3, c4 = st.columns(4)
c1.metric("Duration", f"{conv.analysis.duration:.1f} s")
c2.metric("Notes played", len(events))
c3.metric("Distinct keys", len({e.midi for e in events}))
if events:
    lo, hi = min(e.midi for e in events), max(e.midi for e in events)
    c4.metric("Range used", f"{midi_to_name(lo)} – {midi_to_name(hi)}")

if not events:
    st.warning("No notes detected. Try lowering the silence gate or the peak threshold.")

st.subheader("Piano")
st.iframe(piano_html(events, piano_mp3, original_mp3), height=component_height())

# ---------------------------------------------------------------- downloads
stem = Path(filename).stem
st.subheader("Save")
b1, b2, b3 = st.columns(3)
b1.download_button("⬇️ Piano audio (MP3)", piano_mp3, f"{stem}_piano.mp3", "audio/mpeg",
                   type="primary", width="stretch")
b2.download_button("⬇️ Piano audio (WAV)", conv.piano_wav(), f"{stem}_piano.wav", "audio/wav",
                   width="stretch")
b3.download_button("⬇️ Notes (MIDI)", conv.midi(), f"{stem}_piano.mid", "audio/midi",
                   width="stretch")

with st.expander(f"Note list ({len(events)})"):
    st.dataframe(
        [{"start (s)": round(e.start, 3), "duration (s)": round(e.duration, 3),
          "note": midi_to_name(e.midi), "midi": e.midi, "velocity": round(e.velocity, 2)}
         for e in events],
        width="stretch", hide_index=True,
    )
