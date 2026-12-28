"""Cross-platform offline TTS engine with metallic DSP and live amplitude callbacks."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable, List, Optional

import numpy as np

from gravix.config import VoiceConfig, get_os_name
from gravix.voice.dsp import apply_cybernetic_effect, read_wav_mono_float, write_wav_mono_int16

PREFERRED_MAC_VOICES = ("Daniel", "Oliver", "Alex", "Nathan", "Reed", "Eddy", "Fred")
PREFERRED_WIN_VOICES = ("David", "Mark", "George", "Zira")


def list_system_voices() -> List[str]:
    """Return available OS speech synthesis voice names."""
    os_name = get_os_name()
    if os_name == "macos" and shutil.which("say"):
        try:
            proc = subprocess.run(
                ["say", "-v", "?"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            voices = []
            for line in proc.stdout.splitlines():
                if not line.strip():
                    continue
                name = line.split("  ", 1)[0].strip()
                if name and ("en_" in line or "en-" in line):
                    voices.append(name)
            return sorted(set(voices))
        except Exception:
            return []

    try:
        import pyttsx3  # type: ignore

        co_init = False
        if get_os_name() == "windows":
            try:
                import pythoncom  # type: ignore

                pythoncom.CoInitialize()
                co_init = True
            except Exception:
                pass
        try:
            engine = pyttsx3.init()
            return [v.name for v in engine.getProperty("voices")]
        finally:
            if co_init:
                try:
                    import pythoncom  # type: ignore

                    pythoncom.CoUninitialize()
                except Exception:
                    pass
    except Exception:
        return []


def pick_default_voice(preferred: str = "") -> str:
    available = list_system_voices()
    if preferred and preferred in available:
        return preferred
    candidates = PREFERRED_MAC_VOICES if get_os_name() == "macos" else PREFERRED_WIN_VOICES
    for cand in candidates:
        for avail in available:
            if cand.lower() in avail.lower():
                return avail
    return available[0] if available else ""


class GravixVoiceEngine:
    """Synthesizes speech offline, applies metallic DSP, and streams with orb reactivity."""

    def __init__(self, config: VoiceConfig) -> None:
        self.config = config
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._speaking = False

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    def stop(self) -> None:
        """Immediately stop ongoing playback."""
        self._stop_event.set()
        try:
            import sounddevice as sd  # type: ignore

            sd.stop()
        except Exception:
            pass

    def synthesize_to_wav(self, text: str, output_wav: Path) -> tuple[np.ndarray, int]:
        """Synthesize text to a processed cybernetic WAV file."""
        clean_text = " ".join(text.strip().split())
        if not clean_text:
            raise ValueError("Cannot synthesize empty text")

        with tempfile.TemporaryDirectory(prefix="gravix_tts_") as tmpdir:
            raw_wav = Path(tmpdir) / "raw.wav"
            self._synthesize_raw(clean_text, raw_wav)
            samples, sr = read_wav_mono_float(raw_wav)

        processed = apply_cybernetic_effect(
            samples,
            sr,
            intensity=self.config.effect_intensity,
            pitch_semitones=self.config.pitch_semitones,
        )
        write_wav_mono_int16(output_wav, processed, sr)
        return processed, sr

    def _synthesize_raw(self, text: str, out_wav: Path) -> None:
        os_name = get_os_name()
        voice_name = pick_default_voice(self.config.preferred_voice)
        rate = int(self.config.rate_wpm)

        if os_name == "macos" and shutil.which("say"):
            cmd = [
                "say",
                "-o",
                str(out_wav),
                "--file-format=WAVE",
                "--data-format=LEI16@24000",
                "-r",
                str(rate),
            ]
            if voice_name:
                cmd.extend(["-v", voice_name])
            cmd.append(text)
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
            if proc.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 4096:
                return

        # Cross-platform fallback via pyttsx3 (Windows SAPI5, Linux eSpeak, or macOS NSSpeech).
        import pyttsx3  # type: ignore

        co_init = False
        if os_name == "windows":
            # Required on Windows worker threads to prevent COM error -2147221008.
            try:
                import pythoncom  # type: ignore

                pythoncom.CoInitialize()
                co_init = True
            except Exception:
                pass
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", rate)
            if voice_name:
                for v in engine.getProperty("voices"):
                    if voice_name.lower() in v.name.lower():
                        engine.setProperty("voice", v.id)
                        break
            engine.save_to_file(text, str(out_wav))
            engine.runAndWait()
        finally:
            if co_init:
                try:
                    import pythoncom  # type: ignore

                    pythoncom.CoUninitialize()
                except Exception:
                    pass
        if not out_wav.exists():
            raise RuntimeError("TTS engine did not produce audio output")

    def speak(
        self,
        text: str,
        on_level: Optional[Callable[[float], None]] = None,
        on_done: Optional[Callable[[], None]] = None,
    ) -> None:
        """Synthesize and play speech (blocking — call from a worker thread for GUI)."""
        if not self.config.enabled or not text.strip():
            if on_done:
                on_done()
            return

        with self._lock:
            self._stop_event.clear()
            self._speaking = True
            try:
                with tempfile.TemporaryDirectory(prefix="gravix_play_") as tmpdir:
                    wav_path = Path(tmpdir) / "gravix.wav"
                    samples, sr = self.synthesize_to_wav(text, wav_path)
                    if not self._stop_event.is_set():
                        self._play_samples(samples, sr, wav_path, on_level)
            finally:
                self._speaking = False
                if on_level:
                    try:
                        on_level(0.0)
                    except Exception:
                        pass
                if on_done:
                    try:
                        on_done()
                    except Exception:
                        pass

    def _play_samples(
        self,
        samples: np.ndarray,
        sample_rate: int,
        wav_path: Path,
        on_level: Optional[Callable[[float], None]] = None,
    ) -> None:
        # Primary: sounddevice for smooth low-latency playback + live RMS orb pulses.
        try:
            import sounddevice as sd  # type: ignore

            block_size = max(256, int(sample_rate * 0.04))  # ~40 ms chunks
            idx = 0
            total = len(samples)
            with sd.OutputStream(samplerate=sample_rate, channels=1, dtype="float32") as stream:
                while idx < total and not self._stop_event.is_set():
                    chunk = samples[idx : idx + block_size]
                    idx += block_size
                    if on_level:
                        rms = float(np.sqrt(np.mean(chunk * chunk))) if len(chunk) else 0.0
                        on_level(min(1.0, rms * 3.4))
                    stream.write(chunk.reshape(-1, 1))
            return
        except Exception:
            pass

        # Fallback: OS native WAV player (macOS afplay / Windows winsound).
        os_name = get_os_name()
        if os_name == "macos" and shutil.which("afplay"):
            proc = subprocess.Popen(["afplay", str(wav_path)])
            while proc.poll() is None:
                if self._stop_event.is_set():
                    proc.terminate()
                    break
                self._stop_event.wait(0.05)
            return

        if os_name == "windows":
            import winsound  # type: ignore

            winsound.PlaySound(str(wav_path), winsound.SND_FILENAME | winsound.SND_ASYNC)
            est_sec = len(samples) / float(max(1, sample_rate))
            waited = 0.0
            while waited < est_sec + 0.15:
                if self._stop_event.is_set():
                    winsound.PlaySound(None, winsound.SND_PURGE)
                    break
                self._stop_event.wait(0.05)
                waited += 0.05
            return

        if shutil.which("aplay"):
            subprocess.run(["aplay", "-q", str(wav_path)], check=False)
