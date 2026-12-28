"""Cinematic molten-obsidian neural interface HUD for GRAVIX-7 (PyQt6)."""

from __future__ import annotations

import datetime
import html
import math
import random
import re
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from gravix import __version__
from gravix.brain.agent import GravixAgent, prepare_for_speech
from gravix.config import AppConfig, get_os_name
from gravix.logger import AuditEntry, AuditLogger
from gravix.permissions import CAPABILITY_METADATA, get_os_permissions, open_os_permission_settings
from gravix.tools.device_tools import register_device_tools
from gravix.tools.registry import ToolRegistry
from gravix.tools.system_tools import (
    register_default_tools,
    set_config_getter,
    set_cursor_notifier,
    set_gui_allowed_check,
)
from gravix.ui.ai_cursor import GravixAICursorOverlay
from gravix.ui.dialogs import ApprovalDialog, ConsentDialog, SettingsDialog
from gravix.ui.gravix_widgets import EclipseRenderer, MiniArcRow, RadialArcGauge
from gravix.ui.orb_widget import NeuralOrbWidget
from gravix.ui.video_bg import LoopingVideoWallpaper
from gravix.vision.hand_tracker import HandTelemetry, RightHandController
from gravix.voice.stt import SpeechListener
from gravix.voice.tts import GravixVoiceEngine

HUD_STYLESHEET = """
QMainWindow {
    background-color: #050202;
    color: #F4ECE7;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif;
}
QFrame#glassCard {
    background-color: rgba(10, 10, 14, 178);
    border: 1px solid rgba(196, 178, 168, 72);
    border-radius: 12px;
}
QFrame#commandBar {
    background-color: rgba(10, 10, 14, 205);
    border: 1px solid rgba(212, 188, 170, 88);
    border-radius: 14px;
}
QFrame#drawer {
    background-color: rgba(11, 6, 6, 242);
    border: 1px solid #52251A;
    border-radius: 12px;
}
QLabel {
    color: #EFE4DE;
    background: transparent;
}
QLabel#brandTitle {
    font-size: 20px;
    font-weight: 800;
    color: #FF824A;
    letter-spacing: 5px;
}
QLabel#brandSub {
    font-size: 10px;
    font-weight: 700;
    color: #B4785E;
    letter-spacing: 2px;
}
QLabel#brandMeta {
    font-size: 10px;
    color: #7D5B4E;
}
QLabel#cardHeader {
    font-size: 10px;
    font-weight: 800;
    color: #DF9E7E;
    letter-spacing: 2px;
}
QLabel#clockTime {
    font-size: 18px;
    font-weight: 700;
    color: #FBF1EB;
    font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
QLabel#clockDate {
    font-size: 10px;
    font-weight: 600;
    color: #9C7869;
    letter-spacing: 1px;
}
QPushButton {
    background-color: #180C0A;
    color: #F1E5DE;
    border: 1px solid #4B2318;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton:hover {
    border-color: #FF6E30;
    background-color: #2A130D;
}
QPushButton#iconCircle {
    background-color: rgba(20, 10, 8, 210);
    border: 1px solid #4E2419;
    border-radius: 17px;
    min-width: 34px;
    max-width: 34px;
    min-height: 34px;
    max-height: 34px;
    padding: 0px;
    font-size: 14px;
    color: #EBCAB9;
}
QPushButton#iconCircle:hover {
    border-color: #FF7838;
    background-color: #30150E;
    color: #FFFFFF;
}
QPushButton#iconCircleStop:hover {
    border-color: #FF3B24;
    background-color: #46120B;
}
QPushButton#modePill {
    background-color: rgba(16, 8, 7, 220);
    border: 1px solid #57281C;
    border-radius: 16px;
    min-height: 32px;
    max-height: 32px;
    padding: 0px 16px;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.5px;
    color: #D8BCA9;
}
QPushButton#modePill:hover {
    border-color: #FF7838;
    color: #FFF3EC;
}
QPushButton#modePill:checked {
    background-color: rgba(224, 68, 24, 66);
    border-color: #FF7C38;
    color: #FFF6EE;
}
QPushButton#collapseBtn {
    background: transparent;
    border: none;
    color: #B48A78;
    padding: 0px 4px;
    font-size: 12px;
}
QPushButton#collapseBtn:hover { color: #FF945E; }
QPushButton#barIconBtn {
    background-color: transparent;
    border: 1px solid #3F1E16;
    border-radius: 8px;
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
    padding: 0px;
    color: #D8B4A3;
    font-size: 14px;
}
QPushButton#barIconBtn:hover {
    border-color: #FF7838;
    background-color: rgba(255, 108, 42, 32);
    color: #FFFFFF;
}
QPushButton#barIconBtn:checked {
    border-color: #FF7838;
    background-color: rgba(255, 92, 30, 58);
    color: #FFF4EC;
}
QLineEdit#cmdInput {
    background: transparent;
    border: none;
    color: #F7ECE6;
    font-size: 13px;
    padding: 6px 8px;
    selection-background-color: #D84318;
}
QTextBrowser {
    background: transparent;
    border: none;
    color: #ECE0D9;
    font-size: 12px;
}
QCheckBox { color: #EFE2DB; spacing: 8px; font-weight: 600; font-size: 12px; }
QCheckBox::indicator {
    width: 15px; height: 15px;
    border: 1px solid #5E2B1E;
    border-radius: 3px;
    background: #140907;
}
QCheckBox::indicator:checked { background: #E84418; border-color: #FF8A4C; }
QTabWidget::pane { border: 1px solid #3B1B13; border-radius: 8px; background: #0E0706; }
QTabBar::tab {
    background: #120807; color: #9E8175; padding: 7px 12px; border: 1px solid #341710;
    border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 3px; font-weight: 600; font-size: 11px;
}
QTabBar::tab:selected { background: #220F0B; color: #FFF1E9; border-color: #FF7034; }
QScrollArea, QScrollArea > QWidget > QWidget, QWidget#permContainer {
    background-color: #0E0706;
    color: #F4EAE4;
    border: none;
}
QScrollBar:vertical { background: #0B0505; width: 6px; border-radius: 3px; }
QScrollBar::handle:vertical { background: #522419; min-height: 24px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background: #FF6E30; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
"""


class _HudBackdropWidget(QWidget):
    """60fps live animated wallpaper + tactical sci-fi HUD framing layer.

    - 'singularity': multi-layer parallax drifting starfield, subtle nebula,
      occasional shooting stars, fine corner reticle brackets & scanlines.
    - 'solar': rising glowing ember particles, pulsing molten heatwave aura,
      tactical HUD crosshairs & subtle scanlines.
    """

    def __init__(self, style: str = "singularity", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._style = style
        self._phase = 0.0
        self._energy = 0.0
        rng = random.Random(108)

        # Parallax deep-space stars: (x, y, speed, size, twinkle_phase, layer 0..2)
        self._stars: List[List[float]] = [
            [rng.random(), rng.random(), rng.uniform(0.00018, 0.00095), rng.uniform(0.7, 2.2), rng.uniform(0.0, 6.28), rng.randint(0, 2)]
            for _ in range(180)
        ]
        # Rising molten ember sparks for Solar live wallpaper.
        self._embers: List[List[float]] = [
            [rng.random(), rng.random(), rng.uniform(0.0006, 0.0024), rng.uniform(1.0, 2.8), rng.uniform(0.0, 6.28)]
            for _ in range(85)
        ]
        # Active shooting star: [x, y, vx, vy, life]
        self._meteor: List[float] | None = None
        self._rng = rng

        # Real 1080p looping black hole video wallpaper (used in 'singularity' mode when present).
        self._eclipse = EclipseRenderer()
        self._eclipse_scale = 1.0
        self._target_eclipse_scale = 1.0
        self._video_speed = 1.0
        self._hand_verified = False

        self._video = LoopingVideoWallpaper()
        self._video_active = False
        if self._style == "singularity" and self._video.available:
            self._video.grab_first_frame_sync()
            self._video.start()
            self._video_active = True

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # Smooth 30fps matching 1080p30 video wallpaper!
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    @property
    def has_live_video(self) -> bool:
        return self._style == "singularity" and self._video_active and self._video.available

    def set_eclipse_scale(self, scale: float) -> None:
        self._target_eclipse_scale = max(0.85, min(2.40, float(scale)))

    def set_video_speed(self, speed: float) -> None:
        spd = max(0.45, min(4.4, float(speed)))
        self._video_speed = spd
        self._video.set_speed(spd)

    def set_hand_verified(self, verified: bool) -> None:
        self._hand_verified = bool(verified)

    def shutdown(self) -> None:
        self._video.stop()

    def set_style(self, style: str) -> None:
        self._style = style
        if style == "singularity" and self._video.available:
            self._video.set_paused(False)
            self._video.start()
            self._video_active = True
        else:
            self._video.set_paused(True)
            self._video_active = False
        self.update()

    def set_energy(self, level: float) -> None:
        self._energy = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        self._phase += 0.045 * max(0.5, min(4.0, self._video_speed))
        self._eclipse_scale += (self._target_eclipse_scale - self._eclipse_scale) * 0.25
        for st in self._stars:
            st[0] = (st[0] - st[2] * (0.4 + 0.35 * st[5])) % 1.0
            st[1] = (st[1] + st[2] * 0.14) % 1.0
        for em in self._embers:
            em[1] -= em[2] * (1.0 + 0.6 * self._energy)
            em[0] = (em[0] + math.sin(self._phase * 0.7 + em[4]) * 0.00035) % 1.0
            if em[1] < -0.02:
                em[1] = 1.02
                em[0] = self._rng.random()

        # Occasional cinematic shooting star in Singularity mode.
        if self._style == "singularity":
            if self._meteor is None and self._rng.random() < 0.012:
                self._meteor = [self._rng.uniform(0.25, 0.95), self._rng.uniform(0.03, 0.42), -0.018, 0.009, 1.0]
            elif self._meteor is not None:
                self._meteor[0] += self._meteor[2]
                self._meteor[1] += self._meteor[3]
                self._meteor[4] -= 0.045
                if self._meteor[4] <= 0.0:
                    self._meteor = None
        else:
            self._meteor = None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        pulse = 0.5 + 0.5 * math.sin(self._phase * 0.8)

        if self._style == "eclipse":
            self._eclipse.paint(
                p,
                w,
                h,
                phase=self._phase,
                scale=self._eclipse_scale,
                energy=self._energy,
                hand_verified=self._hand_verified,
            )
            hud_rgb = (255, 118, 48)
        elif self._style == "singularity":
            frame = self._video.current_frame() if self._video_active else None
            if frame is not None and not frame.isNull():
                # Cover-scale AND apply live hand-controlled zoom centered directly on the black hole!
                fw, fh = float(frame.width()), float(frame.height())
                base_scale = max(w / fw, h / fh)
                zoom = max(1.0, min(2.40, self._eclipse_scale))
                scale = base_scale * zoom
                dw, dh = fw * scale, fh * scale
                # Anchor zoom toward the event horizon center (~62% across, ~42% down).
                anchor_x, anchor_y = 0.62, 0.42
                dx = (w * anchor_x) - (dw * anchor_x)
                dy = (h * anchor_y) - (dh * anchor_y)
                # Clamp edges cleanly so zero black bars ever appear!
                dx = min(0.0, max(w - dw, dx))
                dy = min(0.0, max(h - dh, dy))
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                p.drawImage(QRectF(dx, dy, dw, dh), frame)
                # Subtle dark cinematic edge vignette so floating glass cards pop crisply.
                vig = QRadialGradient(QPointF(w * 0.52, h * 0.45), max(w, h) * 0.62)
                vig.setColorAt(0.0, QColor(0, 0, 0, 0))
                vig.setColorAt(0.58, QColor(2, 4, 10, 48))
                vig.setColorAt(1.0, QColor(2, 2, 6, 168))
                p.fillRect(self.rect(), vig)

                # Subtle voice-reactive icy halo flare when speaking/listening!
                if self._energy > 0.08:
                    er = min(w, h) * (0.28 + 0.08 * self._energy)
                    eg = QRadialGradient(QPointF(w * 0.56, h * 0.42), er)
                    eg.setColorAt(0.0, QColor(180, 215, 255, int(45 * self._energy)))
                    eg.setColorAt(1.0, QColor(0, 0, 0, 0))
                    p.fillRect(self.rect(), eg)
                hud_rgb = (210, 224, 244)
            else:
                p.fillRect(self.rect(), QColor(2, 2, 5))
                nx1 = w * (0.50 + 0.03 * math.sin(self._phase * 0.25))
                ny1 = h * (0.45 + 0.02 * math.cos(self._phase * 0.2))
                neb = QRadialGradient(QPointF(nx1, ny1), max(w, h) * 0.54)
                neb.setColorAt(0.0, QColor(68, 42, 26, int(86 + 24 * pulse + 30 * self._energy)))
                neb.setColorAt(0.38, QColor(24, 18, 28, 66))
                neb.setColorAt(0.72, QColor(8, 10, 18, 42))
                neb.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.fillRect(self.rect(), neb)

                p.setPen(Qt.PenStyle.NoPen)
                for sx, sy, _sp, sz, tw, layer in self._stars:
                    alpha = int((45 + 140 * (0.5 + 0.5 * math.sin(self._phase * 1.1 + tw))) * (0.55 + 0.22 * layer))
                    col = QColor(255, 244, 226, alpha) if layer == 2 else (QColor(218, 224, 255, alpha) if layer == 1 else QColor(180, 190, 210, alpha))
                    p.setBrush(col)
                    p.drawEllipse(QPointF(sx * w, sy * h), sz, sz)

                if self._meteor is not None:
                    mx, my, mvx, mvy, life = self._meteor
                    x1, y1 = mx * w, my * h
                    x2, y2 = (mx - mvx * 5.2) * w, (my - mvy * 5.2) * h
                    grad = QLinearGradient(x1, y1, x2, y2)
                    grad.setColorAt(0.0, QColor(255, 250, 232, int(220 * life)))
                    grad.setColorAt(1.0, QColor(255, 190, 120, 0))
                    p.setPen(QPen(grad, 1.8))
                    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
                hud_rgb = (232, 162, 108)
        else:
            p.fillRect(self.rect(), QColor(6, 2, 2))
            glow = QRadialGradient(QPointF(w * 0.5, h * 0.46), max(w, h) * 0.56)
            glow.setColorAt(0.0, QColor(108, 22, 10, int(112 + 30 * pulse + 45 * self._energy)))
            glow.setColorAt(0.42, QColor(42, 8, 6, 86))
            glow.setColorAt(1.0, QColor(4, 2, 2, 0))
            p.fillRect(self.rect(), glow)

            # Floating rising molten embers across entire wallpaper!
            p.setPen(Qt.PenStyle.NoPen)
            for ex, ey, _sp, sz, tw in self._embers:
                alpha = int((55 + 145 * (0.5 + 0.5 * math.sin(self._phase * 2.0 + tw))) * min(1.0, (1.05 - ey) * 1.3))
                p.setBrush(QColor(255, 118, 42, max(10, alpha // 3)))
                p.drawEllipse(QPointF(ex * w, ey * h), sz * 2.3, sz * 2.3)
                p.setBrush(QColor(255, 188, 92, alpha))
                p.drawEllipse(QPointF(ex * w, ey * h), sz * 0.75, sz * 0.75)

            hud_rgb = (255, 102, 48)

        # Subtle tactical micro-grid dot matrix along edges (real HUD feel).
        r, g, b = hud_rgb
        p.setPen(QPen(QColor(r, g, b, 18), 1.0))
        step = 48
        for x in range(step, int(w), step):
            p.drawLine(QPointF(x, 0), QPointF(x, 8))
            p.drawLine(QPointF(x, h - 8), QPointF(x, h))
        for y in range(step, int(h), step):
            p.drawLine(QPointF(0, y), QPointF(6, y))
            p.drawLine(QPointF(w - 6, y), QPointF(w, y))

        # Ultra-faint horizontal CRT/HUD scanlines.
        p.setPen(QPen(QColor(255, 255, 255, 5), 1.0))
        for y in range(0, int(h), 4):
            p.drawLine(0, y, int(w), y)

        # Razor-sharp tactical HUD viewport corner brackets.
        pad = 10.0
        blen = 28.0
        p.setPen(QPen(QColor(r, g, b, 125), 1.5))
        # Top-left
        p.drawLine(QPointF(pad, pad), QPointF(pad + blen, pad))
        p.drawLine(QPointF(pad, pad), QPointF(pad, pad + blen))
        # Top-right
        p.drawLine(QPointF(w - pad, pad), QPointF(w - pad - blen, pad))
        p.drawLine(QPointF(w - pad, pad), QPointF(w - pad, pad + blen))
        # Bottom-left
        p.drawLine(QPointF(pad, h - pad), QPointF(pad + blen, h - pad))
        p.drawLine(QPointF(pad, h - pad), QPointF(pad, h - pad - blen))
        # Bottom-right
        p.drawLine(QPointF(w - pad, h - pad), QPointF(w - pad - blen, h - pad))
        p.drawLine(QPointF(w - pad, h - pad), QPointF(w - pad, h - pad - blen))

        # Subtle center horizon targeting hairlines.
        p.setPen(QPen(QColor(r, g, b, 32), 1.0))
        p.drawLine(QPointF(w * 0.25, h * 0.45), QPointF(w * 0.30, h * 0.45))
        p.drawLine(QPointF(w * 0.70, h * 0.45), QPointF(w * 0.75, h * 0.45))

        p.end()


class _WaveformStripWidget(QWidget):
    """Compact live audio-reactive HUD equalizer bar beneath the status indicator."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(210, 20)
        self._phase = 0.0
        self._level = 0.0
        self._active = False
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))
        self._active = self._level > 0.06

    def _tick(self) -> None:
        self._phase += 0.24 if self._active else 0.07
        if not self._active:
            self._level *= 0.9
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        bars = 28
        bw = 3.0
        gap = (w - bars * bw) / float(bars - 1)
        cy = h * 0.5
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(bars):
            dist_c = 1.0 - abs((i / float(bars - 1)) - 0.5) * 1.75
            dist_c = max(0.18, dist_c)
            wave = abs(math.sin(self._phase + i * 0.48))
            amp = (2.0 + (h * 0.42 * self._level + 2.5) * wave) * dist_c if self._active else (1.8 + 3.2 * wave * dist_c)
            alpha = int((110 + 135 * self._level) * dist_c)
            p.setBrush(QColor(255, 168, 92, min(255, alpha)))
            x = i * (bw + gap)
            p.drawRoundedRect(int(x), int(cy - amp), int(bw), int(amp * 2.0), 1, 1)
        p.end()


class _SparklineWidget(QWidget):
    """Minimal glowing fiery CPU sparkline graph."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(26)
        self._values: Deque[float] = deque([4.0] * 24, maxlen=24)

    def push(self, val: float) -> None:
        self._values.append(max(0.0, min(100.0, val)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        # Baseline track.
        p.setPen(QPen(QColor(72, 32, 22, 160), 1.0))
        p.drawLine(QPointF(0, h - 2), QPointF(w, h - 2))

        vals = list(self._values)
        if len(vals) < 2:
            p.end()
            return
        step = w / float(len(vals) - 1)
        path = QPainterPath()
        fill_path = QPainterPath()
        fill_path.moveTo(0, h - 2)
        for i, v in enumerate(vals):
            x = i * step
            y = (h - 3) - (v / 100.0) * (h - 7)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
            fill_path.lineTo(x, y)
        fill_path.lineTo(w, h - 2)
        fill_path.closeSubpath()

        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor(255, 92, 34, 95))
        grad.setColorAt(1.0, QColor(255, 92, 34, 0))
        p.fillPath(fill_path, grad)
        p.setPen(QPen(QColor(255, 118, 52, 220), 1.5))
        p.drawPath(path)
        p.end()


class _GradientBarWidget(QWidget):
    """Sleek molten amber-to-crimson RAM usage bar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(6)
        self._pct = 0.0

    def set_percent(self, pct: float) -> None:
        self._pct = max(0.0, min(100.0, pct))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(52, 22, 16, 200))
        p.drawRoundedRect(0, 0, int(w), int(h), 3, 3)

        fw = max(6.0, w * (self._pct / 100.0)) if self._pct > 0 else 0.0
        if fw > 0:
            grad = QLinearGradient(0, 0, fw, 0)
            grad.setColorAt(0.0, QColor(186, 42, 14))
            grad.setColorAt(0.65, QColor(255, 102, 36))
            grad.setColorAt(1.0, QColor(255, 208, 120))
            p.setBrush(grad)
            p.drawRoundedRect(0, 0, int(fw), int(h), 3, 3)
        p.end()


def _render_markdown_html(text: str) -> str:
    """Lightweight safe Markdown -> dark-HUD HTML converter for AI chat bubbles."""
    # Extract fenced code blocks first so their contents stay literal.
    code_blocks: List[str] = []

    def _stash_code(m: re.Match[str]) -> str:
        code = html.escape(m.group(2).strip("\n"))
        lang = html.escape((m.group(1) or "").strip())
        label = f"<div style='color:#9FB4CE;font-size:9px;margin-bottom:3px;'>{lang.upper()}</div>" if lang else ""
        block = (
            f"<div style='background-color:rgba(6,8,14,225);border:1px solid rgba(180,195,220,55);"
            f"border-radius:6px;padding:7px 9px;margin:5px 0;font-family:ui-monospace,Menlo,Consolas,monospace;"
            f"font-size:11px;color:#E6EEF8;white-space:pre-wrap;'>{label}{code}</div>"
        )
        idx = len(code_blocks)
        code_blocks.append(block)
        return f"\x00CODEBLOCK{idx}\x00"

    raw = re.sub(r"```([a-zA-Z0-9_+-]*)\n?([\s\S]*?)```", _stash_code, text)
    lines = html.escape(raw).splitlines()
    out: List[str] = []
    in_list = False

    def _inline(s: str) -> str:
        s = re.sub(r"`([^`]+)`", r"<code style='background-color:rgba(255,255,255,26);padding:1px 4px;border-radius:3px;font-family:ui-monospace,Menlo,monospace;font-size:11px;color:#FFD6A8;'>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<b style='color:#FFF7F0;'>\1</b>", s)
        s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", s)
        s = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"<a href='\2' style='color:#8AC4FF;'>\1</a>", s)
        return s

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("\x00CODEBLOCK") and stripped.endswith("\x00"):
            if in_list:
                out.append("</ul>")
                in_list = False
            idx = int(stripped.strip("\x00").replace("CODEBLOCK", ""))
            out.append(code_blocks[idx])
            continue
        if not stripped:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append("<div style='height:5px;'></div>")
            continue
        h_match = re.match(r"^#{1,3}\s+(.+)$", stripped)
        if h_match:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<div style='color:#FFB584;font-weight:800;font-size:12px;margin-top:5px;'>{_inline(h_match.group(1))}</div>")
            continue
        b_match = re.match(r"^[-*•]\s+(.+)$", stripped)
        if b_match:
            if not in_list:
                out.append("<ul style='margin:3px 0 3px 16px;padding:0;'>")
                in_list = True
            out.append(f"<li style='margin-bottom:3px;'>{_inline(b_match.group(1))}</li>")
            continue
        n_match = re.match(r"^(\d+)\.\s+(.+)$", stripped)
        if n_match:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<div style='margin:2px 0 2px 4px;'><b style='color:#FFA06B;'>{n_match.group(1)}.</b> {_inline(n_match.group(2))}</div>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        out.append(f"<div style='margin:2px 0;'>{_inline(stripped)}</div>")

    if in_list:
        out.append("</ul>")
    return "".join(out)


class GravixMainWindow(QMainWindow):
    sig_status = pyqtSignal(str, str)       # (orb_state, status_label)
    sig_level = pyqtSignal(float)           # audio RMS 0..1
    sig_message = pyqtSignal(str, str)      # (sender, text)
    sig_stream = pyqtSignal(str)            # live partial GRAVIX-7 reply
    sig_audit = pyqtSignal(object)          # AuditEntry
    sig_confirm_req = pyqtSignal(str, str, object, str)
    sig_busy = pyqtSignal(bool)
    sig_speed = pyqtSignal(str)
    sig_handsfree_stopped = pyqtSignal()
    sig_hand_telemetry = pyqtSignal(object)   # HandTelemetry
    sig_hand_enrolled = pyqtSignal(bool, str)
    sig_ai_cursor = pyqtSignal(int, int, str, bool)  # (x, y, label, click_ripple)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config
        self.abort_event = threading.Event()
        self.audit = AuditLogger()
        self.voice = GravixVoiceEngine(self.config.voice)
        self.listener = SpeechListener()
        self.registry = ToolRegistry(
            config=self.config,
            audit_logger=self.audit,
            confirm_callback=self._confirm_from_worker,
            abort_event=self.abort_event,
        )
        register_default_tools(self.registry)
        register_device_tools(self.registry)
        self.agent = GravixAgent(self.config, self.registry, abort_event=self.abort_event)

        self._confirm_event = threading.Event()
        self._confirm_result = False
        self._busy = False
        self._hands_free = False
        self._vision_mode = False
        self._start_time = time.monotonic()
        self._cap_checks: Dict[str, QCheckBox] = {}
        self._last_speed = "no reply yet"
        self._messages: List[Tuple[str, str]] = []
        self._chat_expanded = False
        self._streaming_active = False
        self._run_id = 0
        self._run_lock = threading.Lock()
        self._hand_scale = 1.0
        self._hand_speed = 1.0
        self._hand_match = 0.0

        self.hand_tracker = RightHandController(
            on_telemetry=lambda t: self.sig_hand_telemetry.emit(t),
            can_pilot_click=lambda: self.config.consent_accepted and self.config.capabilities.get("gui", False),
            on_enroll_done=lambda ok, msg: self.sig_hand_enrolled.emit(ok, msg),
        )
        self.ai_cursor = GravixAICursorOverlay()
        set_cursor_notifier(lambda x, y, lbl, ripple: self.sig_ai_cursor.emit(x, y, lbl, ripple))
        set_gui_allowed_check(lambda: self.config.consent_accepted and self.config.capabilities.get("gui", False))
        set_config_getter(lambda: self.config)

        self.setWindowTitle(f"GRAVIX-7 v{__version__} — Gesture & Voice Neural Interface")
        self.resize(1320, 780)
        self.setMinimumSize(1080, 680)
        self.setStyleSheet(HUD_STYLESHEET)

        self._build_ui()
        self._connect_signals()

        stop_sc = QShortcut(QKeySequence("Escape"), self)
        stop_sc.activated.connect(self.emergency_stop)

        fs_sc = QShortcut(QKeySequence("F11"), self)
        fs_sc.activated.connect(self._toggle_fullscreen)

        self._hud_timer = QTimer(self)
        self._hud_timer.setInterval(1000)
        self._hud_timer.timeout.connect(self._update_telemetry)
        self._hud_timer.start()
        self._update_telemetry()

        self.audit.add_listener(lambda entry: self.sig_audit.emit(entry))
        self.audit.record("startup", f"GRAVIX-7 v{__version__} neural interface online ({get_os_name()})", status="info")

        if not self.config.consent_accepted:
            QTimer.singleShot(280, self._show_consent_dialog)
        else:
            self._append_chat("GRAVIX-7", "All systems online. Toggle **HAND CAM** to scale the singularity with your right hand, or **Ask anything** below.")

    # ------------------------------------------------------------------ UI --
    def _build_ui(self) -> None:
        self._backdrop = _HudBackdropWidget(style=self.config.orb_style)
        self.setCentralWidget(self._backdrop)

        outer = QVBoxLayout(self._backdrop)
        outer.setContentsMargins(24, 18, 24, 18)
        outer.setSpacing(12)

        # 1. Minimal Floating Top Header
        header = QHBoxLayout()
        header.setSpacing(10)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        title = QLabel("G·R·A·V·I·X·7")
        title.setObjectName("brandTitle")
        brand_col.addWidget(title)
        sub = QLabel("NEURAL INTERFACE  ·  SYS:001  ·  SECTOR 58042")
        sub.setObjectName("brandSub")
        brand_col.addWidget(sub)
        meta = QLabel(f"Right-Hand Biometric HUD  ·  {get_os_name().upper()}  ·  v{__version__}")
        meta.setObjectName("brandMeta")
        brand_col.addWidget(meta)
        header.addLayout(brand_col)
        header.addStretch()

        clock_col = QVBoxLayout()
        clock_col.setSpacing(0)
        self.clock_time = QLabel("12:00 AM")
        self.clock_time.setObjectName("clockTime")
        self.clock_time.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.clock_date = QLabel("SAT, DEC 26")
        self.clock_date.setObjectName("clockDate")
        self.clock_date.setAlignment(Qt.AlignmentFlag.AlignRight)
        clock_col.addWidget(self.clock_time)
        clock_col.addWidget(self.clock_date)
        header.addLayout(clock_col)

        header.addSpacing(8)
        self.fs_icon_btn = self._make_circle_btn("⛶", "Fullscreen Live HUD (F11)", self._toggle_fullscreen)
        self.style_icon_btn = self._make_circle_btn("◐", "Switch Core: Eclipse / Singularity Video / Solar", self._toggle_orb_style)
        self.perm_icon_btn = self._make_circle_btn("◎", "Permissions & OS Privacy", lambda: self._toggle_drawer(0))
        self.hist_icon_btn = self._make_circle_btn("↺", "Audit Log", lambda: self._toggle_drawer(1))
        self.gear_icon_btn = self._make_circle_btn("⚙", "Settings", self._open_settings)
        self.stop_icon_btn = self._make_circle_btn("✕", "Emergency Stop (Esc)", self.emergency_stop, stop=True)
        for btn in (self.fs_icon_btn, self.style_icon_btn, self.perm_icon_btn, self.hist_icon_btn, self.gear_icon_btn, self.stop_icon_btn):
            header.addWidget(btn)

        outer.addLayout(header)

        # 2. Main 3-Column Floating Stage
        stage = QHBoxLayout()
        stage.setSpacing(16)

        # Left Floating Column: GRAVIX-7 Chat + Radial Arc Telemetry Gauges
        left_col = QVBoxLayout()
        left_col.setSpacing(10)
        self.transcript_card = self._build_transcript_card()
        left_col.addWidget(self.transcript_card)

        self.gauge_card = QFrame()
        self.gauge_card.setObjectName("glassCard")
        self.gauge_card.setFixedWidth(180)
        gl = QVBoxLayout(self.gauge_card)
        gl.setContentsMargins(10, 8, 10, 8)
        gl.setSpacing(2)
        g_head = QLabel("DATA · ANALYSIS")
        g_head.setStyleSheet("color: #DF8E64; font-size: 9px; font-weight: 800; letter-spacing: 1.5px;")
        gl.addWidget(g_head)
        self.gauge_cpu = RadialArcGauge("CPU %", 12.0, fmt="{:.1f}")
        self.gauge_ram = RadialArcGauge("RAM %", 38.0, fmt="{:.1f}")
        self.gauge_hand = RadialArcGauge("HAND ID", 0.0, fmt="{:.0f}%")
        self.gauge_ring = RadialArcGauge("SCALE", 50.0, fmt="{:.0f}%")
        for g in (self.gauge_cpu, self.gauge_ram, self.gauge_hand, self.gauge_ring):
            gl.addWidget(g)
        left_col.addWidget(self.gauge_card)
        left_col.addStretch()
        stage.addLayout(left_col, stretch=0)

        # Center Hero Orb Stage
        center_col = QVBoxLayout()
        center_col.setSpacing(7)
        center_col.addStretch(1)

        self.orb = NeuralOrbWidget(style=self.config.orb_style)
        self.orb.setMinimumSize(460, 390)
        # Only display NeuralOrbWidget in 'solar' or video-less 'singularity' mode!
        self.orb.setVisible(self.config.orb_style == "solar" or (self.config.orb_style == "singularity" and not self._backdrop.has_live_video))
        center_col.addWidget(self.orb, alignment=Qt.AlignmentFlag.AlignCenter)

        self.status_lbl = QLabel("●  STANDBY")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setStyleSheet(
            "color: #F4ECE6; font-size: 10px; font-weight: 800; letter-spacing: 3px;"
        )
        center_col.addWidget(self.status_lbl)

        self.wave_strip = _WaveformStripWidget()
        center_col.addWidget(self.wave_strip, alignment=Qt.AlignmentFlag.AlignCenter)

        # 5 Sleek Mode Pill Buttons (including HAND CAM & HAND ID right-hand calibration!)
        pills = QHBoxLayout()
        pills.setSpacing(8)
        pills.addStretch()

        self.handcam_btn = QPushButton("◈  HAND CAM")
        self.handcam_btn.setObjectName("modePill")
        self.handcam_btn.setCheckable(True)
        self.handcam_btn.setToolTip("Track BOTH hands via webcam to zoom & speed up the black hole")
        self.handcam_btn.toggled.connect(self._on_toggle_handcam)
        pills.addWidget(self.handcam_btn)

        self.enroll_btn = QPushButton("⌖  HAND ID")
        self.enroll_btn.setObjectName("modePill")
        self.enroll_btn.setToolTip("Enroll your right-hand geometry signature locally for Pilot air-click")
        self.enroll_btn.clicked.connect(self._on_start_enroll)
        pills.addWidget(self.enroll_btn)

        self.handsfree_btn = QPushButton("●  HANDS-FREE")
        self.handsfree_btn.setObjectName("modePill")
        self.handsfree_btn.setCheckable(True)
        self.handsfree_btn.toggled.connect(self._on_toggle_handsfree)
        pills.addWidget(self.handsfree_btn)

        self.vision_btn = QPushButton("◉  VISION")
        self.vision_btn.setObjectName("modePill")
        self.vision_btn.setCheckable(True)
        self.vision_btn.toggled.connect(self._on_toggle_vision)
        pills.addWidget(self.vision_btn)

        self.pilot_btn = QPushButton("◎  PILOT MODE")
        self.pilot_btn.setObjectName("modePill")
        self.pilot_btn.setCheckable(True)
        self.pilot_btn.setChecked(self.config.capabilities.get("gui", False))
        self.pilot_btn.toggled.connect(self._on_toggle_pilot)
        pills.addWidget(self.pilot_btn)

        pills.addStretch()
        center_col.addLayout(pills)
        center_col.addSpacing(10)
        stage.addLayout(center_col, stretch=1)

        # Right Floating Telemetry Stack (SYSTEM + NOW + Camera PiP + Mini Arc Row)
        right_col = QVBoxLayout()
        right_col.setSpacing(10)
        self.system_card = self._build_system_card()
        self.now_card = self._build_now_card()
        right_col.addWidget(self.system_card)
        right_col.addWidget(self.now_card)

        self.cam_card = QFrame()
        self.cam_card.setObjectName("glassCard")
        self.cam_card.setFixedWidth(258)
        c_lay = QVBoxLayout(self.cam_card)
        c_lay.setContentsMargins(12, 9, 12, 9)
        c_lay.setSpacing(5)
        self.cam_header = QLabel("DUAL-HAND · BIOMETRIC FEED")
        self.cam_header.setStyleSheet("color: #FF8C4C; font-size: 9px; font-weight: 800; letter-spacing: 1.4px;")
        c_lay.addWidget(self.cam_header)
        self.cam_preview = QLabel("Initializing camera…")
        self.cam_preview.setFixedSize(224, 126)
        self.cam_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cam_preview.setStyleSheet("background-color: #080404; border: 1px solid #4A2218; border-radius: 6px; color: #9C7869; font-size: 10px;")
        c_lay.addWidget(self.cam_preview, alignment=Qt.AlignmentFlag.AlignCenter)
        self.cam_status_lbl = QLabel("Standby")
        self.cam_status_lbl.setStyleSheet("color: #E2C6B8; font-size: 10px; font-family: ui-monospace, Menlo, monospace;")
        c_lay.addWidget(self.cam_status_lbl)
        self.cam_card.setVisible(False)
        right_col.addWidget(self.cam_card)

        self.mini_card = QFrame()
        self.mini_card.setObjectName("glassCard")
        self.mini_card.setFixedWidth(258)
        m_lay = QVBoxLayout(self.mini_card)
        m_lay.setContentsMargins(10, 7, 10, 7)
        self.mini_arcs = MiniArcRow(("AAM", "ACS", "GTA", "SEC70"))
        m_lay.addWidget(self.mini_arcs)
        right_col.addWidget(self.mini_card)

        right_col.addStretch()
        stage.addLayout(right_col, stretch=0)

        # Toggleable Slide-Over Permissions / Audit Drawer (hidden by default for clean look)
        self.drawer = self._build_drawer()
        self.drawer.setVisible(False)
        stage.addWidget(self.drawer, stretch=0)

        outer.addLayout(stage, stretch=1)

        # 3. Bottom Centered Floating Command Bar
        bar_row = QHBoxLayout()
        left_tag = QLabel("SECTOR: 82 · 79 · 93  ·  DUAL-HAND TRACKING")
        left_tag.setStyleSheet("color: #A06D58; font-size: 9px; font-weight: 700; letter-spacing: 2px;")
        bar_row.addWidget(left_tag)
        bar_row.addStretch(1)

        cmd_bar = QFrame()
        cmd_bar.setObjectName("commandBar")
        cmd_bar.setFixedWidth(560)
        bl = QHBoxLayout(cmd_bar)
        bl.setContentsMargins(10, 7, 10, 7)
        bl.setSpacing(8)

        self.mic_btn = QPushButton("♪")
        self.mic_btn.setObjectName("barIconBtn")
        self.mic_btn.setToolTip("Speak a command (push-to-talk)")
        self.mic_btn.clicked.connect(self._start_voice_listen)
        bl.addWidget(self.mic_btn)

        self.grid_btn = QPushButton("⊞")
        self.grid_btn.setObjectName("barIconBtn")
        self.grid_btn.setToolTip("Toggle Permissions & Audit Drawer")
        self.grid_btn.clicked.connect(lambda: self._toggle_drawer(0))
        bl.addWidget(self.grid_btn)

        self.cmd_input = QLineEdit()
        self.cmd_input.setObjectName("cmdInput")
        self.cmd_input.setPlaceholderText("Ask anything, or give a command...")
        self.cmd_input.returnPressed.connect(self._on_send_text)
        bl.addWidget(self.cmd_input, stretch=1)

        self.send_btn = QPushButton("➤")
        self.send_btn.setObjectName("barIconBtn")
        self.send_btn.setToolTip("Send command")
        self.send_btn.clicked.connect(self._on_send_text)
        bl.addWidget(self.send_btn)

        bar_row.addWidget(cmd_bar)
        bar_row.addStretch(1)
        self.core_tag = QLabel(f"CORE: {self.config.orb_style.upper()}  ·  F11 LIVE HUD")
        self.core_tag.setStyleSheet("color: #7D5E50; font-size: 9px; font-weight: 700; letter-spacing: 2px;")
        bar_row.addWidget(self.core_tag)
        outer.addLayout(bar_row)

        self._refresh_telemetry_labels()

    def _make_circle_btn(self, symbol: str, tooltip: str, slot, stop: bool = False) -> QPushButton:
        btn = QPushButton(symbol)
        btn.setObjectName("iconCircleStop" if stop else "iconCircle")
        btn.setToolTip(tooltip)
        btn.clicked.connect(slot)
        return btn

    def _build_transcript_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("glassCard")
        card.setFixedWidth(332)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        lbl = QLabel("GRAVIX-7 CHAT")
        lbl.setObjectName("cardHeader")
        head.addWidget(lbl)
        head.addStretch()

        new_btn = QPushButton("✎")
        new_btn.setObjectName("collapseBtn")
        new_btn.setToolTip("New Chat (clear memory)")
        new_btn.clicked.connect(self._new_chat)
        head.addWidget(new_btn)

        expand_btn = QPushButton("⤢")
        expand_btn.setObjectName("collapseBtn")
        expand_btn.setToolTip("Expand / shrink chat panel")
        head.addWidget(expand_btn)

        toggle = QPushButton("⌄")
        toggle.setObjectName("collapseBtn")
        head.addWidget(toggle)
        lay.addLayout(head)

        self.chat_view = QTextBrowser()
        self.chat_view.setMinimumHeight(140)
        self.chat_view.setMaximumHeight(285)
        self.chat_view.setOpenExternalLinks(True)
        lay.addWidget(self.chat_view)

        def _toggle_expand() -> None:
            self._chat_expanded = not self._chat_expanded
            card.setFixedWidth(560 if self._chat_expanded else 332)
            self.chat_view.setMaximumHeight(540 if self._chat_expanded else 460)
            expand_btn.setText("⤡" if self._chat_expanded else "⤢")

        def _toggle_body() -> None:
            vis = not self.chat_view.isVisible()
            self.chat_view.setVisible(vis)
            toggle.setText("⌄" if vis else "›")

        expand_btn.clicked.connect(_toggle_expand)
        toggle.clicked.connect(_toggle_body)
        return card

    def _build_system_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("glassCard")
        card.setFixedWidth(258)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(7)

        head = QHBoxLayout()
        lbl = QLabel("SYSTEM")
        lbl.setObjectName("cardHeader")
        head.addWidget(lbl)
        head.addStretch()
        toggle = QPushButton("⌄")
        toggle.setObjectName("collapseBtn")
        head.addWidget(toggle)
        lay.addLayout(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(6)

        cpu_row = QHBoxLayout()
        cpu_tag = QLabel("CPU")
        cpu_tag.setStyleSheet("color: #A88778; font-size: 10px; font-weight: 700; letter-spacing: 1px;")
        self.cpu_val_lbl = QLabel("0%")
        self.cpu_val_lbl.setStyleSheet("color: #F6E6DC; font-size: 10px; font-family: ui-monospace, Menlo, monospace;")
        cpu_row.addWidget(cpu_tag)
        cpu_row.addStretch()
        cpu_row.addWidget(self.cpu_val_lbl)
        bl.addLayout(cpu_row)

        self.cpu_spark = _SparklineWidget()
        bl.addWidget(self.cpu_spark)

        ram_row = QHBoxLayout()
        ram_tag = QLabel("RAM")
        ram_tag.setStyleSheet("color: #A88778; font-size: 10px; font-weight: 700; letter-spacing: 1px;")
        self.ram_val_lbl = QLabel("0 / 0 GB")
        self.ram_val_lbl.setStyleSheet("color: #F6E6DC; font-size: 10px; font-family: ui-monospace, Menlo, monospace;")
        ram_row.addWidget(ram_tag)
        ram_row.addStretch()
        ram_row.addWidget(self.ram_val_lbl)
        bl.addLayout(ram_row)

        self.ram_bar = _GradientBarWidget()
        bl.addWidget(self.ram_bar)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #3A1B13; max-height: 1px; border: none; margin: 4px 0px;")
        bl.addWidget(sep)

        self.model_lbl = self._add_stat_row(bl, "MODEL", "Offline Parser")
        self.speed_lbl = self._add_stat_row(bl, "SPEED", "no reply yet")
        self.ears_lbl = self._add_stat_row(bl, "EARS", "Mic · Ready")
        self.voice_lbl = self._add_stat_row(bl, "VOICE", "GRAVIX-7 · DSP")
        self.scale_lbl = self._add_stat_row(bl, "SCALE", "1.00x")
        self.uptime_lbl = self._add_stat_row(bl, "UPTIME", "0s")

        lay.addWidget(body)

        def _toggle_body() -> None:
            vis = not body.isVisible()
            body.setVisible(vis)
            toggle.setText("⌄" if vis else "›")

        toggle.clicked.connect(_toggle_body)
        return card

    def _add_stat_row(self, parent_layout: QVBoxLayout, key: str, value: str) -> QLabel:
        row = QHBoxLayout()
        k = QLabel(key)
        k.setStyleSheet("color: #9A796B; font-size: 10px; font-weight: 700; letter-spacing: 1px;")
        v = QLabel(value)
        v.setStyleSheet("color: #F0DFD6; font-size: 10px; font-family: ui-monospace, Menlo, monospace;")
        v.setAlignment(Qt.AlignmentFlag.AlignRight)
        row.addWidget(k)
        row.addStretch()
        row.addWidget(v)
        parent_layout.addLayout(row)
        return v

    def _build_now_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("glassCard")
        card.setFixedWidth(258)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)

        head = QHBoxLayout()
        self.now_header = QLabel("NOW  ·  Standby")
        self.now_header.setObjectName("cardHeader")
        head.addWidget(self.now_header)
        head.addStretch()
        toggle = QPushButton("⌄")
        toggle.setObjectName("collapseBtn")
        head.addWidget(toggle)
        lay.addLayout(head)

        self.now_body = QLabel("Nothing yet. Ask me to do something.")
        self.now_body.setWordWrap(True)
        self.now_body.setStyleSheet("color: #C4ADA2; font-size: 11px;")
        lay.addWidget(self.now_body)

        def _toggle_body() -> None:
            vis = not self.now_body.isVisible()
            self.now_body.setVisible(vis)
            toggle.setText("⌄" if vis else "›")

        toggle.clicked.connect(_toggle_body)
        return card

    def _build_drawer(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("drawer")
        frame.setFixedWidth(308)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        d_head = QHBoxLayout()
        title = QLabel("CONTROL PANEL")
        title.setObjectName("cardHeader")
        d_head.addWidget(title)
        d_head.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setObjectName("collapseBtn")
        close_btn.clicked.connect(lambda: frame.setVisible(False))
        d_head.addWidget(close_btn)
        lay.addLayout(d_head)

        self.drawer_tabs = QTabWidget()
        self.drawer_tabs.addTab(self._build_permissions_tab(), "Permissions")
        self.drawer_tabs.addTab(self._build_audit_tab(), "Audit Log")
        lay.addWidget(self.drawer_tabs, stretch=1)
        return frame

    def _build_permissions_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("permContainer")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(7)

        consent_btn = QPushButton("Review Consent Agreement")
        consent_btn.clicked.connect(self._show_consent_dialog)
        layout.addWidget(consent_btn)

        sec1 = QLabel("CAPABILITY TOGGLES")
        sec1.setStyleSheet("color: #FF783C; font-size: 10px; font-weight: 800; letter-spacing: 1px; margin-top: 6px;")
        layout.addWidget(sec1)

        for key, meta in CAPABILITY_METADATA.items():
            safe_label = meta["label"].replace("&", "&&")
            cb = QCheckBox(f"{safe_label} ({meta['risk'].upper()})")
            cb.setChecked(self.config.capabilities.get(key, False))
            cb.toggled.connect(lambda checked, k=key: self._on_toggle_capability(k, checked))
            self._cap_checks[key] = cb
            layout.addWidget(cb)

            d = QLabel(meta["description"])
            d.setWordWrap(True)
            d.setStyleSheet("color: #9A8176; font-size: 10px; margin-left: 22px; margin-bottom: 2px;")
            layout.addWidget(d)

        sec2 = QLabel("OS PRIVACY PERMISSIONS")
        sec2.setStyleSheet("color: #FF783C; font-size: 10px; font-weight: 800; letter-spacing: 1px; margin-top: 8px;")
        layout.addWidget(sec2)

        for perm in get_os_permissions():
            row = QFrame()
            row.setStyleSheet("background-color: #160B09; border: 1px solid #442016; border-radius: 6px;")
            rl = QVBoxLayout(row)
            rl.setContentsMargins(9, 7, 9, 7)
            rl.setSpacing(3)
            badge = "GRANTED" if perm.granted is True else ("NEEDS ACCESS" if perm.granted is False else "CHECK MANUALLY")
            color = "#34D399" if perm.granted is True else ("#FF6842" if perm.granted is False else "#FFB63E")
            t = QLabel(
                f"<span style='color:#F7EAE2; font-weight:700;'>{perm.title}</span>  "
                f"<span style='color:{color}; font-size:9px; font-weight:700;'>{badge}</span>"
            )
            t.setStyleSheet("border: none; background: transparent;")
            rl.addWidget(t)
            h = QLabel(perm.hint)
            h.setWordWrap(True)
            h.setStyleSheet("color: #A68D82; font-size: 10px; border: none; background: transparent;")
            rl.addWidget(h)
            if perm.settings_uri:
                b = QPushButton(f"Open {perm.title} Settings")
                b.setStyleSheet("padding: 4px 8px; font-size: 10px;")
                b.clicked.connect(lambda _=False, uri=perm.settings_uri: open_os_permission_settings(uri))
                rl.addWidget(b)
            layout.addWidget(row)

        layout.addStretch()
        scroll.setWidget(container)
        return scroll

    def _build_audit_tab(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        self.audit_view = QTextBrowser()
        self.audit_view.setStyleSheet("font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 10px;")
        layout.addWidget(self.audit_view)
        return panel

    # ------------------------------------------------------------- Signals --
    def _connect_signals(self) -> None:
        self.sig_status.connect(self._apply_status)
        self.sig_level.connect(self.orb.set_level)
        self.sig_level.connect(self._backdrop.set_energy)
        self.sig_level.connect(self.wave_strip.set_level)
        self.sig_message.connect(self._append_chat)
        self.sig_stream.connect(self._update_stream_bubble)
        self.sig_audit.connect(self._append_audit)
        self.sig_confirm_req.connect(self._handle_confirm_on_ui_thread)
        self.sig_busy.connect(self._set_busy)
        self.sig_speed.connect(self._set_speed_label)
        self.sig_handsfree_stopped.connect(self._reset_handsfree_btn)
        self.sig_hand_telemetry.connect(self._on_hand_telemetry)
        self.sig_hand_enrolled.connect(self._on_hand_enrolled)
        self.sig_ai_cursor.connect(
            lambda x, y, lbl, ripple: self.ai_cursor.show_action(x, y, lbl, click_ripple=ripple, keep_alive=True)
        )

    def _toggle_drawer(self, tab_index: int) -> None:
        if self.drawer.isVisible() and self.drawer_tabs.currentIndex() == tab_index:
            self.drawer.setVisible(False)
        else:
            self.drawer_tabs.setCurrentIndex(tab_index)
            self.drawer.setVisible(True)

    # ----------------------------------------------------------- Telemetry --
    def _update_telemetry(self) -> None:
        now = datetime.datetime.now()
        self.clock_time.setText(now.strftime("%I:%M %p"))
        self.clock_date.setText(now.strftime("%a, %b %d").upper())

        elapsed = int(time.monotonic() - self._start_time)
        if elapsed < 60:
            self.uptime_lbl.setText(f"{elapsed}s")
        elif elapsed < 3600:
            self.uptime_lbl.setText(f"{elapsed // 60}m {elapsed % 60:02d}s")
        else:
            self.uptime_lbl.setText(f"{elapsed // 3600}h {(elapsed % 3600) // 60:02d}m")

        try:
            import psutil  # type: ignore

            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            self.cpu_val_lbl.setText(f"{cpu:.0f}%")
            self.cpu_spark.push(cpu)
            used_gb = mem.used / (1024 ** 3)
            total_gb = mem.total / (1024 ** 3)
            self.ram_val_lbl.setText(f"{used_gb:.1f} / {total_gb:.0f} GB")
            self.ram_bar.set_percent(mem.percent)
            self.gauge_cpu.set_value(cpu)
            self.gauge_ram.set_value(mem.percent)
            scale_pct = max(0.0, min(100.0, ((self._hand_scale - 1.00) / 1.40) * 100.0))
            self.gauge_ring.set_value(scale_pct)
            self.gauge_hand.set_value(self._hand_match * 100.0)
            self.mini_arcs.set_values([cpu, mem.percent, self._hand_match * 100.0, scale_pct])
        except Exception:
            pass

    def _refresh_telemetry_labels(self) -> None:
        eff = self.config.effective_provider()
        if eff == "gemini":
            self.model_lbl.setText(self.config.brain.gemini_model)
        elif eff == "openai_compatible":
            self.model_lbl.setText(self.config.brain.openai_model)
        else:
            self.model_lbl.setText("Offline Parser")
        self.voice_lbl.setText("GRAVIX-7 · DSP" if self.config.voice.enabled else "Muted")
        self.speed_lbl.setText(self._last_speed)

    def _set_speed_label(self, txt: str) -> None:
        self._last_speed = txt
        self.speed_lbl.setText(txt)
        self._refresh_telemetry_labels()

    # --------------------------------------------------------- Mode Pills ---
    def _on_toggle_handsfree(self, enabled: bool) -> None:
        self._hands_free = enabled
        if enabled:
            self.ears_lbl.setText("Hands-Free · ON")
            self.now_body.setText("Continuous listening active. Speak any command.")
            self.audit.record("mode", "Hands-Free mode enabled", status="info")
            if not self._busy:
                self._start_handsfree_loop()
        else:
            self.ears_lbl.setText("Mic · Ready")
            self.audit.record("mode", "Hands-Free mode disabled", status="info")

    def _reset_handsfree_btn(self) -> None:
        self._hands_free = False
        self.handsfree_btn.blockSignals(True)
        self.handsfree_btn.setChecked(False)
        self.handsfree_btn.blockSignals(False)
        self.ears_lbl.setText("Mic · Ready")

    def _on_toggle_vision(self, enabled: bool) -> None:
        if enabled and not self.config.capabilities.get("system", False):
            self.vision_btn.blockSignals(True)
            self.vision_btn.setChecked(False)
            self.vision_btn.blockSignals(False)
            self._append_chat("GRAVIX-7", "Enable 'System Controls' in Permissions before turning on Vision Mode.")
            return
        self._vision_mode = enabled
        self.audit.record("mode", f"Vision Mode {'ON' if enabled else 'OFF'}", status="info")
        if enabled:
            self.now_body.setText("Vision Mode ready — say 'take a screenshot' anytime.")

    def _on_toggle_handcam(self, enabled: bool) -> None:
        if enabled:
            ok, msg = self.hand_tracker.start()
            if not ok:
                self.handcam_btn.blockSignals(True)
                self.handcam_btn.setChecked(False)
                self.handcam_btn.blockSignals(False)
                self._append_chat("GRAVIX-7", msg)
                return
            self.cam_card.setVisible(True)
            self.audit.record("vision", "Right-hand camera tracking enabled", status="info")
            if not self.hand_tracker.is_enrolled:
                self.now_body.setText("Camera active. Click HAND ID to lock your right hand!")
        else:
            self.hand_tracker.stop()
            self.cam_card.setVisible(False)
            self._backdrop.set_eclipse_scale(1.0)
            self._backdrop.set_video_speed(1.0)
            self._backdrop.set_hand_verified(False)
            self.scale_lbl.setText("1.00x · 1.0x")
            self.audit.record("vision", "Right-hand camera tracking disabled", status="info")

    def _on_start_enroll(self) -> None:
        if not self.handcam_btn.isChecked():
            self.handcam_btn.setChecked(True)
        self.cam_card.setVisible(True)
        self.hand_tracker.start_enrollment()
        self._append_chat(
            "GRAVIX-7",
            "Hold your **right hand** open in front of the camera for 2 seconds while I calibrate your geometric hand signature (saved locally only).",
        )
        self.audit.record("vision", "Started right-hand geometry enrollment", status="info")

    def _on_hand_enrolled(self, ok: bool, msg: str) -> None:
        self._append_chat("GRAVIX-7", f"**Hand ID locked.** {msg}" if ok else msg)
        self.audit.record("vision", msg, status="ok" if ok else "error")

    def _on_hand_telemetry(self, tele: HandTelemetry) -> None:
        self._hand_scale = tele.scale
        self._hand_speed = tele.speed
        self._hand_match = tele.match_score
        self.scale_lbl.setText(f"{tele.scale:.2f}x · {tele.speed:.1f}x")
        self._backdrop.set_eclipse_scale(tele.scale)
        self._backdrop.set_video_speed(tele.speed)
        self._backdrop.set_hand_verified(tele.verified)
        self.cam_status_lbl.setText(tele.status)
        if tele.preview is not None:
            self.cam_preview.setPixmap(QPixmap.fromImage(tele.preview))
        if tele.clicked:
            self.now_body.setText("Air-click triggered via verified right hand!")
            self.audit.record("pilot_click", "Right-hand air-pinch click", status="ok")

    def _on_toggle_pilot(self, enabled: bool) -> None:
        if enabled and not self.config.consent_accepted:
            self.pilot_btn.blockSignals(True)
            self.pilot_btn.setChecked(False)
            self.pilot_btn.blockSignals(False)
            self._show_consent_dialog()
            return
        self.config.capabilities["gui"] = enabled
        self.config.save()
        self.hand_tracker.set_pilot_enabled(enabled)
        self._sync_capability_checkboxes()
        self.audit.record("mode", f"Pilot Mode (right-hand air-click) -> {'ON' if enabled else 'OFF'}", status="info")
        if enabled:
            if not self.handcam_btn.isChecked():
                self.handcam_btn.setChecked(True)
            if not self.hand_tracker.is_enrolled:
                self.now_body.setText("Pilot armed. Click HAND ID to enroll your right hand first!")
            else:
                self.now_body.setText("Pilot armed. Move right index finger & pinch to click!")

    # --------------------------------------------------------- Permissions --
    def _sync_capability_checkboxes(self) -> None:
        for key, cb in self._cap_checks.items():
            cb.blockSignals(True)
            cb.setChecked(self.config.capabilities.get(key, False))
            cb.blockSignals(False)
        self.pilot_btn.blockSignals(True)
        self.pilot_btn.setChecked(self.config.capabilities.get("gui", False))
        self.pilot_btn.blockSignals(False)

    def _on_toggle_capability(self, key: str, checked: bool) -> None:
        self.config.capabilities[key] = checked
        self.config.save()
        if key == "gui":
            self.pilot_btn.blockSignals(True)
            self.pilot_btn.setChecked(checked)
            self.pilot_btn.blockSignals(False)
        self.audit.record("permission_toggle", f"{key} -> {'ON' if checked else 'OFF'}", status="info")

    def _show_consent_dialog(self) -> None:
        dlg = ConsentDialog(self.config, self)
        accepted = dlg.exec() == ConsentDialog.DialogCode.Accepted
        self._sync_capability_checkboxes()
        if accepted:
            self.audit.record("consent", "User accepted opt-in permissions", status="ok")
            self._append_chat("GRAVIX-7", "I am here. Authorized systems are online.")
        else:
            self.audit.record("consent", "User chose chat-only mode", status="info")
            self._append_chat("GRAVIX-7", "Chat-only mode active. Enable permissions anytime via ◎.")

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _sync_orb_visibility(self) -> None:
        style = self.config.orb_style
        show_orb = (style == "solar") or (style == "singularity" and not self._backdrop.has_live_video)
        self.orb.setVisible(show_orb)

    def _toggle_orb_style(self) -> None:
        order = ("eclipse", "singularity", "solar")
        cur = self.config.orb_style if self.config.orb_style in order else "eclipse"
        new_style = order[(order.index(cur) + 1) % len(order)]
        self.config.orb_style = new_style
        self.config.save()
        self.orb.set_style(new_style if new_style != "eclipse" else "solar")
        self._backdrop.set_style(new_style)
        self._sync_orb_visibility()
        self.core_tag.setText(f"CORE: {new_style.upper()}  ·  F11 LIVE HUD")
        self.audit.record("ui", f"Core visual switched to {new_style}", status="info")

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.config, self.voice, self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            st = self.config.orb_style
            self.orb.set_style(st if st != "eclipse" else "solar")
            self._backdrop.set_style(st)
            self._sync_orb_visibility()
            self.core_tag.setText(f"CORE: {st.upper()}  ·  F11 LIVE HUD")
            self._refresh_telemetry_labels()
            self.audit.record("settings", f"Settings updated (provider={self.config.effective_provider()}, model={self.config.brain.gemini_model})", status="info")

    def closeEvent(self, event) -> None:  # noqa: N802
        set_cursor_notifier(None)
        set_gui_allowed_check(None)
        set_config_getter(None)
        self.ai_cursor.hide_immediately()
        self.hand_tracker.stop()
        self._backdrop.shutdown()
        super().closeEvent(event)

    # ------------------------------------------------------------- Chat/UI --
    def _apply_status(self, orb_state: str, text: str) -> None:
        norm = orb_state.upper()
        self.orb.set_state(norm)
        dot_col = "#FFB43A" if norm == "APPROVAL" else ("#FF944C" if norm in {"LISTENING", "SPEAKING"} else "#FF6830")
        display = norm if text.upper() == norm else f"{norm}"
        self.status_lbl.setText(f"<span style='color:{dot_col};'>●</span>  {display}")
        self.now_header.setText(f"NOW  ·  {text.title()}")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        # Keep mic, input, and Send ALWAYS enabled so the user can interrupt GRAVIX-7 mid-sentence!
        self.mic_btn.setEnabled(True)
        self.send_btn.setEnabled(True)
        self.cmd_input.setEnabled(True)
        self.mic_btn.setToolTip("Interrupt & speak a new command" if busy else "Speak a command (push-to-talk)")

    def _new_chat(self) -> None:
        self.agent.reset_history()
        self._messages.clear()
        self._streaming_active = False
        self.chat_view.clear()
        self._append_chat("GRAVIX-7", "Fresh session started. What are we working on?")
        self.audit.record("chat", "Conversation memory cleared", status="info")

    def _render_chat(self) -> None:
        chunks: List[str] = []
        for sender, message in self._messages:
            is_ai = sender in {"GRAVIX-7"}
            tag_color = "#FF8B52" if is_ai else "#9EC5F8"
            body_html = _render_markdown_html(message) if is_ai else html.escape(message).replace("\n", "<br>")
            bg = "#160B09" if is_ai else "#0C121C"
            border = "#FF7838" if is_ai else "#68A8FF"
            chunks.append(
                f"<table width='100%' cellspacing='0' cellpadding='0' style='margin-bottom:8px;border-collapse:collapse;'>"
                f"<tr>"
                f"<td width='3' bgcolor='{border}'></td>"
                f"<td bgcolor='{bg}' style='padding:6px 10px;'>"
                f"<div style='font-size:9px;font-weight:800;color:{tag_color};letter-spacing:1.3px;margin-bottom:2px;'>{sender.upper()}</div>"
                f"<div style='color:#F3EAE4;font-size:12px;'>{body_html}</div>"
                f"</td>"
                f"</tr></table>"
            )
        self.chat_view.setHtml("".join(chunks))
        sb = self.chat_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _append_chat(self, sender: str, message: str) -> None:
        if sender in {"GRAVIX-7"} and self._streaming_active and self._messages and self._messages[-1][0] in {"GRAVIX-7"}:
            self._messages[-1] = ("GRAVIX-7", message)
            self._streaming_active = False
        else:
            if sender == "You":
                self._streaming_active = False
            self._messages.append((sender, message))
        self._render_chat()
        if sender in {"GRAVIX-7"}:
            spoken_preview = prepare_for_speech(message, max_chars=120)
            self.now_body.setText(spoken_preview)

    def _update_stream_bubble(self, partial_text: str) -> None:
        if self._streaming_active and self._messages and self._messages[-1][0] in {"GRAVIX-7"}:
            self._messages[-1] = ("GRAVIX-7", partial_text)
        else:
            self._streaming_active = True
            self._messages.append(("GRAVIX-7", partial_text))
        self._render_chat()

    def _append_audit(self, entry: AuditEntry) -> None:
        color = {"ok": "#34D399", "denied": "#FFB63E", "error": "#FF6842", "info": "#E5A07D"}.get(entry.status, "#D4C0B6")
        ts = entry.timestamp.split("T")[-1].replace("Z", "")
        safe = entry.summary.replace("<", "&lt;").replace(">", "&gt;")
        self.audit_view.append(
            f"<span style='color:#85685C;'>[{ts}]</span> <b style='color:{color};'>{entry.event}</b>: {safe}"
        )

    def emergency_stop(self) -> None:
        with self._run_lock:
            self._run_id += 1
        self._hands_free = False
        self.hand_tracker.set_pilot_enabled(False)
        self.sig_handsfree_stopped.emit()
        self.abort_event.set()
        self.voice.stop()
        self.ai_cursor.hide_immediately()
        self._confirm_result = False
        self._confirm_event.set()
        self._streaming_active = False
        self.sig_level.emit(0.0)
        self.sig_status.emit("STANDBY", "Stopped")
        self.now_body.setText("Emergency stop triggered. Standing by.")
        self.audit.record("emergency_stop", "User triggered emergency stop", status="denied")

    # ------------------------------------------------------- Command Flow ---
    def _on_send_text(self) -> None:
        text = self.cmd_input.text().strip()
        if not text:
            return
        self.cmd_input.clear()
        self._submit_command(text, source="text")

    def _interrupt_current_turn(self, reason: str = "User interrupted") -> int:
        """Immediately halt ongoing speech/response and return a fresh run ID."""
        with self._run_lock:
            self._run_id += 1
            new_id = self._run_id
        if self._busy or self.voice.is_speaking:
            self.abort_event.set()
            self.voice.stop()
            self._confirm_result = False
            self._confirm_event.set()
            self.sig_level.emit(0.0)
            self._streaming_active = False
            self.audit.record("barge_in", reason, status="info")
        self.abort_event.clear()
        return new_id

    def _start_voice_listen(self) -> None:
        run_id = self._interrupt_current_turn("Voice button pressed while speaking")
        self.sig_busy.emit(True)

        def worker() -> None:
            try:
                res = self.listener.listen_once(
                    on_status=lambda s: self.sig_status.emit("LISTENING", s) if self._is_current(run_id) else None
                )
                if not self._is_current(run_id):
                    return
                if not res.ok:
                    self.sig_message.emit("GRAVIX-7", res.error)
                    self.sig_status.emit("STANDBY", "Standby")
                    return
                self._process_command_worker(res.text, source="voice", run_id=run_id)
            finally:
                if self._is_current(run_id):
                    self.sig_busy.emit(False)

        threading.Thread(target=worker, daemon=True).start()

    def _is_current(self, run_id: int) -> bool:
        with self._run_lock:
            return run_id == self._run_id

    def _start_handsfree_loop(self) -> None:
        self.abort_event.clear()

        def loop() -> None:
            while self._hands_free:
                if self._busy or self.voice.is_speaking:
                    time.sleep(0.12)
                    continue
                run_id = self._interrupt_current_turn("Hands-Free listen cycle")
                self.sig_busy.emit(True)
                try:
                    res = self.listener.listen_once(
                        timeout=8.0,
                        on_status=lambda s: self.sig_status.emit("LISTENING", s) if self._is_current(run_id) else None,
                    )
                    if not self._is_current(run_id) or not self._hands_free:
                        break
                    if not res.ok:
                        if "Unavailable" in res.error or "unavailable" in res.error or "not installed" in res.error:
                            self.sig_message.emit("GRAVIX-7", res.error)
                            self.sig_handsfree_stopped.emit()
                            break
                        continue
                    self._process_command_worker(res.text, source="hands-free", run_id=run_id)
                finally:
                    if self._is_current(run_id):
                        self.sig_busy.emit(False)
            if not self.abort_event.is_set():
                self.sig_status.emit("STANDBY", "Standby")

        threading.Thread(target=loop, daemon=True).start()

    def _submit_command(self, text: str, source: str = "text") -> None:
        # Typing/sending a new prompt immediately interrupts ongoing speech or generation!
        run_id = self._interrupt_current_turn(f"New {source} prompt interrupted speech")
        self.sig_busy.emit(True)

        def worker() -> None:
            try:
                self._process_command_worker(text, source=source, run_id=run_id)
            finally:
                if self._is_current(run_id):
                    self.sig_busy.emit(False)

        threading.Thread(target=worker, daemon=True).start()

    def _process_command_worker(self, text: str, source: str, run_id: int) -> None:
        self.sig_message.emit("You", text)
        self.audit.record("command", f"[{source}] {text}", status="info")
        self.sig_status.emit("THINKING", "Processing")

        t0 = time.monotonic()
        reply = self.agent.respond(
            text,
            on_status=lambda s: self.sig_status.emit("THINKING", s) if self._is_current(run_id) else None,
            on_stream=lambda partial: self.sig_stream.emit(partial) if self._is_current(run_id) else None,
            vision_enabled=self._vision_mode,
        )
        if not self._is_current(run_id):
            return

        dt = time.monotonic() - t0
        self.sig_speed.emit(f"{dt:.2f}s")
        self.sig_message.emit("GRAVIX-7", reply)

        if self.config.voice.enabled and self._is_current(run_id) and not self.abort_event.is_set():
            spoken = prepare_for_speech(reply)
            if spoken and self._is_current(run_id):
                self.sig_status.emit("SPEAKING", "Speaking")
                self.voice.speak(
                    spoken,
                    on_level=lambda lvl: self.sig_level.emit(lvl) if self._is_current(run_id) else None,
                )

        if self._is_current(run_id) and not self.abort_event.is_set():
            self.ai_cursor.set_busy_visible(False)
            self.sig_status.emit("STANDBY", "Standby")

    def _confirm_from_worker(self, tool_name: str, description: str, args: Dict[str, Any], risk: str) -> bool:
        self._confirm_event.clear()
        self._confirm_result = False
        self.sig_status.emit("APPROVAL", f"Confirm {tool_name}")
        self.sig_confirm_req.emit(tool_name, description, args, risk)
        self._confirm_event.wait(timeout=120.0)
        return self._confirm_result

    def _handle_confirm_on_ui_thread(self, tool_name: str, description: str, args: object, risk: str) -> None:
        dlg = ApprovalDialog(tool_name, description, dict(args) if isinstance(args, dict) else {}, risk, self)
        self._confirm_result = dlg.exec() == ApprovalDialog.DialogCode.Accepted
        self._confirm_event.set()
