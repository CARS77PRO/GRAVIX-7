"""Glowing always-on-top click-through GRAVIX-7 AI cursor overlay (PyQt6).

Floats above every app on macOS & Windows whenever GRAVIX-7 performs an
automated action (opening apps, searching, moving, clicking, typing, playing
music). Never intercepts real mouse clicks (WindowTransparentForInput).
"""

from __future__ import annotations

import math
import time
from collections import deque
from typing import Deque, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget


class GravixAICursorOverlay(QWidget):
    """Full-screen transparent overlay showing GRAVIX-7's glowing amber-crimson cursor."""

    def __init__(self) -> None:
        super().__init__(None)
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._cur_x = 400.0
        self._cur_y = 300.0
        self._start_x = 400.0
        self._start_y = 300.0
        self._target_x = 400.0
        self._target_y = 300.0
        self._move_t = 1.0
        self._move_dur = 0.95

        self._label = ""
        self._last_active = 0.0
        self._fade_after = 3.2
        self._busy_locked = False  # True while a multi-step task is running -> NEVER disappears!
        self._opacity = 0.0
        self._hover_phase = 0.0

        self._trail: Deque[Tuple[float, float]] = deque(maxlen=40)
        self._ripples: list[list[float]] = []  # [x, y, progress 0..1]

        self._last_tick = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(16)  # ~60fps silky-smooth cursor motion!
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _fit_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geom = screen.virtualGeometry()
            if self.geometry() != geom:
                self.setGeometry(geom)

    def show_action(
        self,
        x: float,
        y: float,
        label: str = "",
        click_ripple: bool = False,
        move_duration: float = 0.95,
        keep_alive: bool = False,
    ) -> None:
        """Glide the independent GRAVIX-7 cursor to (x, y) without touching the user's mouse."""
        self._fit_screen()
        self._busy_locked = keep_alive
        self._start_x, self._start_y = self._cur_x, self._cur_y
        self._target_x, self._target_y = float(x), float(y)
        self._move_t = 0.0
        self._move_dur = max(0.08, float(move_duration))
        if label:
            self._label = label
        self._last_active = time.monotonic()
        self._opacity = 1.0
        if click_ripple:
            self._ripples.append([float(x), float(y), 0.0])
        if not self.isVisible():
            self.show()
        self.raise_()
        self.update()

    def set_busy_visible(self, busy: bool) -> None:
        self._busy_locked = bool(busy)
        if not busy:
            self._last_active = time.monotonic()

    def pulse_at_current(self, label: str = "", click_ripple: bool = True) -> None:
        self.show_action(self._target_x, self._target_y, label=label, click_ripple=click_ripple, move_duration=0.12, keep_alive=self._busy_locked)

    def hide_immediately(self) -> None:
        self._busy_locked = False
        self._opacity = 0.0
        self._trail.clear()
        self._ripples.clear()
        self._label = ""
        self.hide()

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now

        if not self.isVisible() and self._opacity <= 0.01:
            return

        # Smooth gentle breathing hover while waiting for a webpage to load (alive, never frozen!).
        self._hover_phase += dt * 2.4
        if self._move_t < 1.0:
            self._move_t = min(1.0, self._move_t + dt / self._move_dur)
            t = self._move_t
            e = (4.0 * t * t * t) if t < 0.5 else (1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0)
            arc = math.sin(t * math.pi) * min(38.0, math.hypot(self._target_x - self._start_x, self._target_y - self._start_y) * 0.09)
            self._cur_x = self._start_x + (self._target_x - self._start_x) * e
            self._cur_y = self._start_y + (self._target_y - self._start_y) * e - arc
            self._trail.append((self._cur_x, self._cur_y))
        elif self._busy_locked:
            self._cur_x = self._target_x + math.sin(self._hover_phase) * 6.0
            self._cur_y = self._target_y + math.cos(self._hover_phase * 1.3) * 4.0
            self._trail.append((self._cur_x, self._cur_y))
            self._last_active = now

        # Advance click sonar ripples.
        alive: list[list[float]] = []
        for rp in self._ripples:
            rp[2] += dt * 1.9
            if rp[2] < 1.0:
                alive.append(rp)
        self._ripples = alive

        # Only fade out after the task is completely finished!
        idle_s = now - self._last_active
        if not self._busy_locked and idle_s > self._fade_after:
            self._opacity = max(0.0, self._opacity - dt * 1.8)
            if self._opacity <= 0.01:
                self._trail.clear()
                self._ripples.clear()
                self.hide()
                return

        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._opacity <= 0.01:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Convert global screen coords to overlay local coords.
        geom = self.geometry()
        ox, oy = float(geom.x()), float(geom.y())
        cx, cy = self._cur_x - ox, self._cur_y - oy

        # 1. Glowing fading neon trail behind the AI cursor.
        trail_pts = list(self._trail)
        if len(trail_pts) >= 2:
            for i in range(1, len(trail_pts)):
                frac = i / float(len(trail_pts))
                x1, y1 = trail_pts[i - 1][0] - ox, trail_pts[i - 1][1] - oy
                x2, y2 = trail_pts[i][0] - ox, trail_pts[i][1] - oy
                alpha = int(165 * frac * self._opacity)
                pen = QPen(QColor(255, int(92 + 120 * frac), 36, alpha), 1.4 + 3.6 * frac)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # 2. Sonar click ripple rings.
        for rx_g, ry_g, prog in self._ripples:
            rx, ry = rx_g - ox, ry_g - oy
            rad = 8.0 + prog * 48.0
            alpha = int(230 * (1.0 - prog) * self._opacity)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 168, 62, alpha), 2.4 * (1.0 - prog * 0.5)))
            p.drawEllipse(QPointF(rx, ry), rad, rad)
            if prog < 0.6:
                inner_a = int(180 * (1.0 - prog / 0.6) * self._opacity)
                p.setPen(QPen(QColor(255, 244, 198, inner_a), 1.6))
                p.drawEllipse(QPointF(rx, ry), rad * 0.58, rad * 0.58)

        # 3. Soft glowing ambient halo around cursor tip.
        halo = QRadialGradient(QPointF(cx, cy), 34.0)
        halo.setColorAt(0.0, QColor(255, 214, 112, int(155 * self._opacity)))
        halo.setColorAt(0.42, QColor(255, 78, 28, int(96 * self._opacity)))
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 34.0, 34.0)

        # 4. Signature sharp angular GRAVIX-7 AI pointer polygon!
        arrow = QPolygonF([
            QPointF(cx, cy),
            QPointF(cx, cy + 25.0),
            QPointF(cx + 6.8, cy + 19.2),
            QPointF(cx + 12.2, cy + 28.5),
            QPointF(cx + 16.0, cy + 26.2),
            QPointF(cx + 10.6, cy + 17.0),
            QPointF(cx + 18.8, cy + 15.8),
        ])
        fill_grad = QLinearGradient(cx, cy, cx + 18, cy + 28)
        fill_grad.setColorAt(0.0, QColor(255, 250, 215, int(255 * self._opacity)))
        fill_grad.setColorAt(0.45, QColor(255, 138, 36, int(250 * self._opacity)))
        fill_grad.setColorAt(1.0, QColor(220, 38, 24, int(245 * self._opacity)))
        p.setBrush(fill_grad)
        p.setPen(QPen(QColor(255, 255, 255, int(230 * self._opacity)), 1.5))
        p.drawPolygon(arrow)

        # 5. Sleek floating status pill next to cursor!
        if self._label:
            f = p.font()
            f.setPointSize(9)
            f.setBold(True)
            import sys as _sys
            f.setFamily("Consolas" if _sys.platform == "win32" else "Menlo")
            p.setFont(f)
            fm = p.fontMetrics()
            txt = f"GRAVIX-7 · {self._label}"
            tw = fm.horizontalAdvance(txt) + 18
            th = 22
            bx = cx + 24
            by = cy + 8
            # Keep pill inside screen right edge.
            if bx + tw > geom.width() - 10:
                bx = cx - tw - 12
            pill_rect = QRectF(bx, by, tw, th)
            p.setBrush(QColor(12, 5, 5, int(228 * self._opacity)))
            p.setPen(QPen(QColor(255, 118, 48, int(215 * self._opacity)), 1.2))
            p.drawRoundedRect(pill_rect, 7.0, 7.0)
            p.setPen(QColor(255, 232, 206, int(248 * self._opacity)))
            p.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, txt)

        p.end()
