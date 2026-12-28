"""Smooth looping 1080p MP4 live wallpaper decoder backed by OpenCV (cross-platform)."""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Optional

from PyQt6.QtGui import QImage


def resolve_video_asset(filename: str = "black_hole_bg.mp4") -> Optional[Path]:
    """Locate bundled video wallpaper both in source tree and PyInstaller bundles."""
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "assets" / filename)
        candidates.append(Path(sys.executable).resolve().parent / "assets" / filename)
    project_root = Path(__file__).resolve().parent.parent.parent
    candidates.append(project_root / "assets" / filename)
    candidates.append(Path.cwd() / "assets" / filename)

    for path in candidates:
        if path.exists() and path.is_file():
            return path
    return None


class LoopingVideoWallpaper:
    """Decodes an MP4 continuously on a daemon thread and exposes the latest QImage."""

    def __init__(self, video_path: Path | None = None) -> None:
        self.path = video_path or resolve_video_asset()
        self._lock = threading.Lock()
        self._latest: Optional[QImage] = None
        self._stop = threading.Event()
        self._paused = False
        self._speed = 1.0  # 0.4x slow drift .. 4.5x warp speed
        self._thread: Optional[threading.Thread] = None
        self._available = False

        if self.path is not None:
            try:
                import cv2  # noqa: F401

                self._available = True
            except ImportError:
                self._available = False

    @property
    def available(self) -> bool:
        return self._available and self.path is not None

    def set_paused(self, paused: bool) -> None:
        self._paused = paused

    def set_speed(self, speed: float) -> None:
        self._speed = max(0.35, min(4.5, float(speed)))

    def get_speed(self) -> float:
        return self._speed

    def start(self) -> bool:
        if not self.available:
            return False
        if self._thread and self._thread.is_alive():
            return True
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="gravix-video-bg", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def current_frame(self) -> Optional[QImage]:
        with self._lock:
            return self._latest

    def grab_first_frame_sync(self) -> Optional[QImage]:
        """Synchronously decode frame 0 (useful for instant startup and tests)."""
        if not self.available or self.path is None:
            return None
        try:
            import cv2  # type: ignore

            cap = cv2.VideoCapture(str(self.path))
            ok, frame = cap.read()
            cap.release()
            if not ok or frame is None:
                return None
            img = self._to_qimage(frame)
            with self._lock:
                self._latest = img
            return img
        except Exception:
            return None

    @staticmethod
    def _to_qimage(frame_bgr) -> QImage:
        import cv2  # type: ignore

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        bytes_per_line = ch * w
        # .copy() detaches QImage memory safely from OpenCV's buffer.
        return QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888).copy()

    def _run(self) -> None:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(str(self.path))
        if not cap.isOpened():
            self._available = False
            return

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        if fps <= 1.0 or fps > 120.0:
            fps = 30.0
        frame_interval = 1.0 / fps
        frame_accum = 0.0

        try:
            while not self._stop.is_set():
                if self._paused:
                    time.sleep(0.1)
                    continue
                t0 = time.monotonic()
                spd = self._speed

                # Fast forward smoothly by grabbing/skipping frames when speed > 1.0!
                frame_accum += spd
                steps = max(0, int(frame_accum))
                frame_accum -= steps
                if steps == 0:
                    # Slow-motion hold frame briefly.
                    self._stop.wait(frame_interval)
                    continue

                for _ in range(steps - 1):
                    if not cap.grab():
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        cap.grab()

                ok, frame = cap.read()
                if not ok or frame is None:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                img = self._to_qimage(frame)
                with self._lock:
                    self._latest = img
                elapsed = time.monotonic() - t0
                sleep_time = frame_interval - elapsed
                if sleep_time > 0.002:
                    self._stop.wait(sleep_time)
        finally:
            cap.release()
