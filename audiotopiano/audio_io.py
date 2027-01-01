"""Loading and encoding audio (WAV, MP3, FLAC, OGG, AIFF; more with ffmpeg)."""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

# Natively handled by libsndfile (bundled with the `soundfile` wheel).
NATIVE_EXTENSIONS = ["wav", "mp3", "flac", "ogg", "oga", "aiff", "aif"]
# Only decodable when ffmpeg is installed.
FFMPEG_EXTENSIONS = ["m4a", "aac", "webm", "opus", "wma", "mp4"]


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def supported_extensions() -> list[str]:
    return NATIVE_EXTENSIONS + (FFMPEG_EXTENSIONS if has_ffmpeg() else [])


def _to_mono(data: np.ndarray) -> np.ndarray:
    if data.ndim == 2:
        data = data.mean(axis=1)
    return data.astype(np.float32)


def _decode_with_ffmpeg(raw: bytes, suffix: str) -> tuple[np.ndarray, int]:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"input{suffix}"
        dst = Path(tmp) / "decoded.wav"
        src.write_bytes(raw)
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", str(dst)],
            check=True,
        )
        data, sr = sf.read(dst, dtype="float32", always_2d=False)
    return _to_mono(data), sr


def load_audio(source: str | Path | bytes, filename: str | None = None) -> tuple[np.ndarray, int]:
    """Decode an audio file (path or raw bytes) into a mono float32 signal.

    Returns ``(samples, sample_rate)``.
    """
    if isinstance(source, (str, Path)):
        filename = filename or str(source)
        raw = Path(source).read_bytes()
    else:
        raw = source
    suffix = Path(filename).suffix.lower() if filename else ""

    try:
        data, sr = sf.read(io.BytesIO(raw), dtype="float32", always_2d=False)
        return _to_mono(data), sr
    except Exception as native_err:  # noqa: BLE001 - fall back to ffmpeg
        if has_ffmpeg():
            return _decode_with_ffmpeg(raw, suffix or ".bin")
        raise ValueError(
            f"Could not decode '{filename or 'audio'}'. Natively supported formats: "
            f"{', '.join(NATIVE_EXTENSIONS)}. Install ffmpeg (`brew install ffmpeg`) "
            f"for {', '.join(FFMPEG_EXTENSIONS)}."
        ) from native_err


def resample(y: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out:
        return y
    g = np.gcd(sr_in, sr_out)
    return resample_poly(y, sr_out // g, sr_in // g).astype(np.float32)


def encode_audio(y: np.ndarray, sr: int, fmt: str = "mp3") -> bytes:
    """Encode a mono float signal as MP3 or WAV bytes."""
    fmt = fmt.lower()
    buf = io.BytesIO()
    y = np.clip(np.asarray(y, dtype=np.float32), -1.0, 1.0)
    if fmt == "mp3":
        sf.write(buf, y, sr, format="MP3", subtype="MPEG_LAYER_III")
    elif fmt == "wav":
        sf.write(buf, y, sr, format="WAV", subtype="PCM_16")
    else:
        raise ValueError(f"Unsupported output format: {fmt}")
    return buf.getvalue()
