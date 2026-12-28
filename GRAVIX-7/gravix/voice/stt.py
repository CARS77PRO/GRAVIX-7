"""Cross-platform microphone listener (PyAudio primary + sounddevice fallback for Windows)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class ListenResult:
    ok: bool
    text: str = ""
    error: str = ""


class SpeechListener:
    """Captures a single spoken utterance using SpeechRecognition (with sounddevice fallback)."""

    def __init__(self, energy_threshold: int = 300) -> None:
        self.energy_threshold = energy_threshold

    def _record_with_sounddevice(
        self,
        sr_mod,
        max_seconds: float = 6.0,
        sample_rate: int = 16000,
        on_status: Optional[Callable[[str], None]] = None,
    ):
        """Record mono 16-bit PCM via sounddevice (works on Windows with ZERO PyAudio wheel issues)."""
        import numpy as np  # type: ignore
        import sounddevice as sd  # type: ignore

        if on_status:
            on_status("Listening…")

        chunk_s = 0.15
        chunk_frames = int(sample_rate * chunk_s)
        total_chunks = max(4, int(max_seconds / chunk_s))
        frames = []
        speech_started = False
        silent_chunks = 0

        with sd.InputStream(samplerate=sample_rate, channels=1, dtype="int16") as stream:
            for _ in range(total_chunks):
                data, _ = stream.read(chunk_frames)
                rms = float(np.sqrt(np.mean(data.astype(np.float32) ** 2)))
                if rms > max(180.0, float(self.energy_threshold)):
                    speech_started = True
                    silent_chunks = 0
                elif speech_started:
                    silent_chunks += 1
                frames.append(data.copy())
                if speech_started and silent_chunks >= 7:  # ~1.0s pause ends utterance
                    break

        pcm = np.concatenate(frames, axis=0).tobytes()
        return sr_mod.AudioData(pcm, sample_rate, 2)

    def listen_once(
        self,
        timeout: float = 6.0,
        phrase_time_limit: float = 12.0,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> ListenResult:
        try:
            import speech_recognition as sr  # type: ignore
        except ImportError:
            return ListenResult(
                ok=False,
                error="SpeechRecognition is not installed. Run: pip install SpeechRecognition sounddevice",
            )

        recognizer = sr.Recognizer()
        recognizer.energy_threshold = self.energy_threshold
        recognizer.dynamic_energy_threshold = True

        audio = None
        # Try PyAudio Microphone first; fall back cleanly to sounddevice (Windows friendly!).
        try:
            with sr.Microphone() as source:
                if on_status:
                    on_status("Calibrating mic…")
                recognizer.adjust_for_ambient_noise(source, duration=0.35)
                if on_status:
                    on_status("Listening…")
                audio = recognizer.listen(
                    source,
                    timeout=timeout,
                    phrase_time_limit=phrase_time_limit,
                )
        except sr.WaitTimeoutError:
            return ListenResult(ok=False, error="No speech detected before timeout.")
        except (OSError, AttributeError, ImportError):
            try:
                audio = self._record_with_sounddevice(
                    sr,
                    max_seconds=min(phrase_time_limit, 8.0),
                    on_status=on_status,
                )
            except Exception as exc:
                return ListenResult(
                    ok=False,
                    error=f"Microphone unavailable ({exc}). Check OS Microphone privacy settings.",
                )
        except Exception as exc:
            return ListenResult(ok=False, error=f"Mic error: {exc}")

        if on_status:
            on_status("Transcribing…")

        try:
            text = recognizer.recognize_google(audio)
            return ListenResult(ok=True, text=text.strip())
        except sr.UnknownValueError:
            return ListenResult(ok=False, error="Could not understand audio. Please try again.")
        except sr.RequestError as exc:
            return ListenResult(
                ok=False,
                error=f"Online speech recognition unavailable ({exc}). Type commands or check internet.",
            )
