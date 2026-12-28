"""Original cybernetic/metallic voice DSP processor (pure NumPy, cross-platform).

Transforms a clean offline OS voice into a deep, calm, resonant metallic voice
without cloning any copyrighted actor's voice.
"""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Tuple

import numpy as np


def read_wav_mono_float(path: Path) -> Tuple[np.ndarray, int]:
    """Read a PCM WAV file into a mono float32 array in [-1.0, 1.0]."""
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())

    if sampwidth == 2:
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        data = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sampwidth == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")

    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data, sample_rate


def write_wav_mono_int16(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    """Write a mono float array in [-1.0, 1.0] to a 16-bit PCM WAV file."""
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


def _pitch_shift_resample(samples: np.ndarray, semitones: float) -> np.ndarray:
    """Simple, artifact-light downward/upward pitch shift via resampling."""
    if abs(semitones) < 0.05 or len(samples) < 16:
        return samples
    factor = 2.0 ** (semitones / 12.0)
    new_len = max(16, int(len(samples) / factor))
    x_old = np.linspace(0.0, 1.0, num=len(samples), dtype=np.float64)
    x_new = np.linspace(0.0, 1.0, num=new_len, dtype=np.float64)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def _moving_lowpass(samples: np.ndarray, sample_rate: int, cutoff_hz: float = 240.0) -> np.ndarray:
    """Lightweight one-pole low-pass filter for warm chest/bass resonance."""
    dt = 1.0 / float(sample_rate)
    rc = 1.0 / (2.0 * np.pi * cutoff_hz)
    alpha = dt / (rc + dt)
    out = np.empty_like(samples)
    acc = 0.0
    # Use small-step loop only on bass signal? Fast enough for typical TTS clips,
    # and we use scipy.signal.lfilter automatically if available.
    try:
        from scipy.signal import lfilter  # type: ignore

        return lfilter([alpha], [1.0, -(1.0 - alpha)], samples).astype(np.float32)
    except Exception:
        for i in range(len(samples)):
            acc += alpha * (float(samples[i]) - acc)
            out[i] = acc
        return out


def _add_delay(samples: np.ndarray, delay_samples: int, gain: float) -> np.ndarray:
    if delay_samples <= 0 or delay_samples >= len(samples) or gain <= 0.0:
        return np.zeros_like(samples)
    delayed = np.zeros_like(samples)
    delayed[delay_samples:] = samples[:-delay_samples] * gain
    return delayed


def apply_cybernetic_effect(
    samples: np.ndarray,
    sample_rate: int,
    intensity: float = 0.65,
    pitch_semitones: float = -2.8,
) -> np.ndarray:
    """Apply deep pitch, metallic chassis comb resonance, subtle ring-mod, and chamber echo."""
    if len(samples) == 0:
        return samples

    amt = float(np.clip(intensity, 0.0, 1.0))

    # 1. Remove tiny DC offset & pitch drop for deeper commanding timbre.
    x = samples.astype(np.float32) - float(np.mean(samples))
    if amt > 0.01:
        x = _pitch_shift_resample(x, pitch_semitones * (0.35 + 0.65 * amt))
    else:
        return _normalize(x)

    # Pad tail so chamber echo rings out smoothly instead of cutting off.
    tail = int(sample_rate * 0.24)
    padded = np.pad(x, (0, tail), mode="constant")

    # 2. Warm sub-bass body boost.
    bass = _moving_lowpass(padded, sample_rate, cutoff_hz=230.0)
    body = padded + bass * (0.48 * amt)

    # 3. Short metallic chassis comb-filter reflections (4.1 ms & 6.8 ms).
    c1 = _add_delay(body, int(sample_rate * 0.0041), 0.20 * amt)
    c2 = _add_delay(body, int(sample_rate * 0.0068), 0.14 * amt)
    metallic = body + c1 + c2

    # 4. Very subtle low-frequency ring modulation for synthetic shimmer.
    t = np.arange(len(metallic), dtype=np.float32) / float(sample_rate)
    carrier = 0.85 + 0.15 * np.sin(2.0 * np.pi * 46.0 * t)
    ring_mix = 0.30 * amt
    modulated = metallic * ((1.0 - ring_mix) + ring_mix * carrier)

    # 5. Subtle dual-tap chamber echo (78 ms & 148 ms).
    e1 = _add_delay(modulated, int(sample_rate * 0.078), 0.16 * amt)
    e2 = _add_delay(modulated, int(sample_rate * 0.148), 0.08 * amt)
    wet = modulated + e1 + e2

    # 6. Soft analog-style saturation + peak normalization.
    driven = np.tanh(wet * (1.0 + 0.35 * amt))
    return _normalize(driven, target_peak=0.86)


def _normalize(samples: np.ndarray, target_peak: float = 0.86) -> np.ndarray:
    peak = float(np.max(np.abs(samples))) if len(samples) else 0.0
    if peak < 1e-5:
        return samples.astype(np.float32)
    return (samples * (target_peak / peak)).astype(np.float32)


def process_wav_file(
    input_path: Path,
    output_path: Path,
    intensity: float = 0.65,
    pitch_semitones: float = -2.8,
) -> Tuple[np.ndarray, int]:
    """Read input WAV, apply cybernetic DSP, write output WAV, and return samples."""
    samples, sr = read_wav_mono_float(input_path)
    processed = apply_cybernetic_effect(
        samples, sr, intensity=intensity, pitch_semitones=pitch_semitones
    )
    write_wav_mono_int16(output_path, processed, sr)
    return processed, sr
