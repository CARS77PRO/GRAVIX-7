"""Dual-core cinematic HUD widget (PyQt6 QPainter):

- style='singularity': Interstellar-style Gargantua black hole with warped
  gravitational lensing halos, blazing tilted accretion disk, photon ring,
  and twinkling deep-space starfield.
- style='solar': Fiery molten plasma sphere with 440 3D-projected swirling
  ember particles and delicate telemetry rings.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import QWidget

STATE_PALETTES: dict[str, Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int], float]] = {
    "STANDBY": ((255, 76, 30), (255, 240, 200), (140, 22, 8), 0.72),
    "IDLE": ((255, 76, 30), (255, 240, 200), (140, 22, 8), 0.72),
    "LISTENING": ((255, 118, 36), (255, 248, 214), (176, 34, 10), 1.45),
    "THINKING": ((255, 58, 24), (255, 228, 170), (168, 16, 12), 2.45),
    "SPEAKING": ((255, 88, 32), (255, 248, 220), (196, 26, 8), 1.85),
    "APPROVAL": ((255, 178, 38), (255, 248, 210), (168, 76, 6), 1.15),
}


@dataclass
class _EmberParticle:
    theta: float
    phi: float
    radius_mul: float
    speed_phi: float
    speed_theta: float
    size: float
    heat: float
    twinkle_phase: float


@dataclass
class _DiskStream:
    angle: float
    rx_mul: float
    ry_mul: float
    speed: float
    thickness: float
    brightness: float
    warmth: float  # 0=ivory white, 1=amber bronze


class NeuralOrbWidget(QWidget):
    """Switchable 60fps Singularity Black Hole or Solar Plasma Sphere core."""

    def __init__(self, style: str = "singularity", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(360, 320)
        self._style = style if style in {"singularity", "solar"} else "singularity"
        self._state = "STANDBY"
        self._phase = 0.0
        self._target_level = 0.0
        self._smooth_level = 0.0

        rng = random.Random(42)

        # Stars for deep-space Singularity backdrop.
        self._stars: List[Tuple[float, float, float, float]] = [
            (rng.random(), rng.random(), rng.uniform(0.6, 1.8), rng.uniform(0.0, 6.28))
            for _ in range(150)
        ]

        # Swirling accretion disk filaments for Singularity.
        self._streams: List[_DiskStream] = []
        for i in range(68):
            t = i / 67.0
            self._streams.append(
                _DiskStream(
                    angle=rng.uniform(0.0, 2.0 * math.pi),
                    rx_mul=1.08 + t * 1.48 + rng.uniform(-0.08, 0.08),
                    ry_mul=0.14 + t * 0.21 + rng.uniform(-0.02, 0.02),
                    speed=rng.uniform(0.45, 1.45) * (1.3 - 0.5 * t),
                    thickness=rng.uniform(1.1, 4.2),
                    brightness=rng.uniform(0.35, 1.0) * (1.15 - 0.55 * t),
                    warmth=min(1.0, max(0.0, t * 0.9 + rng.uniform(-0.15, 0.25))),
                )
            )

        # 3D ember particles for Solar Core mode.
        self._particles: List[_EmberParticle] = []
        for i in range(440):
            if i < 230:
                u = rng.uniform(-1.0, 1.0)
                theta = math.acos(max(-1.0, min(1.0, u)))
                phi = rng.uniform(0.0, 2.0 * math.pi)
                r_mul = abs(rng.gauss(0.36, 0.22))
                size = rng.uniform(0.9, 2.3)
                heat = rng.uniform(0.45, 1.0)
            elif i < 360:
                theta = math.acos(max(-1.0, min(1.0, rng.uniform(-1.0, 1.0))))
                phi = rng.uniform(0.0, 2.0 * math.pi)
                r_mul = rng.uniform(0.58, 0.96)
                size = rng.uniform(0.7, 1.9)
                heat = rng.uniform(0.18, 0.72)
            else:
                theta = math.acos(max(-1.0, min(1.0, rng.uniform(-1.0, 1.0))))
                phi = rng.uniform(0.0, 2.0 * math.pi)
                r_mul = rng.uniform(0.96, 1.32)
                size = rng.uniform(0.6, 1.4)
                heat = rng.uniform(0.15, 0.75)

            self._particles.append(
                _EmberParticle(
                    theta=theta,
                    phi=phi,
                    radius_mul=max(0.18, r_mul),
                    speed_phi=rng.uniform(0.14, 0.55) * rng.choice((-1.0, 1.0)),
                    speed_theta=rng.uniform(-0.18, 0.18),
                    size=size,
                    heat=heat,
                    twinkle_phase=rng.uniform(0.0, 2.0 * math.pi),
                )
            )

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_style(self, style: str) -> None:
        if style in {"singularity", "solar"}:
            self._style = style
            self.update()

    def style_name(self) -> str:
        return self._style

    def set_state(self, state: str) -> None:
        norm = state.upper()
        if norm in STATE_PALETTES:
            self._state = norm
            self.update()

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        _, _, _, speed = STATE_PALETTES[self._state]
        self._phase += 0.022 * speed
        self._smooth_level += (self._target_level - self._smooth_level) * 0.25
        if self._state in {"STANDBY", "IDLE"}:
            self._target_level *= 0.90
        self.update()

    def _color_from_heat(self, heat: float, alpha: int, pr: int, pg: int, pb: int, hr: int, hg: int, hb: int) -> QColor:
        t = max(0.0, min(1.0, heat))
        return QColor(
            int(pr + (hr - pr) * t),
            int(pg + (hg - pg) * t),
            int(pb + (hb - pb) * t),
            max(0, min(255, alpha)),
        )

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._style == "singularity":
            self._paint_singularity(painter)
        else:
            self._paint_solar(painter)
        painter.end()

    # ---------------------------------------------------- SINGULARITY CORE --
    def _paint_singularity(self, p: QPainter) -> None:
        w, h = float(self.width()), float(self.height())
        cx, cy = w * 0.5, h * 0.5
        bh_r = min(w, h) * 0.165  # Event horizon radius

        breath = 0.5 + 0.5 * math.sin(self._phase * 1.1)
        energy = min(1.0, self._smooth_level + 0.08 * breath)
        if self._state == "THINKING":
            energy = max(energy, 0.36 + 0.18 * breath)
        elif self._state == "LISTENING":
            energy = max(energy, 0.32 + 0.18 * math.sin(self._phase * 2.6))
        elif self._state == "SPEAKING":
            energy = max(energy, 0.44 + 0.20 * breath)

        # Subtle tint shift for states while preserving the iconic ivory-gold Gargantua look.
        if self._state == "APPROVAL":
            tint_r, tint_g, tint_b = 255, 194, 72
        elif self._state in {"LISTENING", "SPEAKING"}:
            tint_r, tint_g, tint_b = 255, 186, 128
        elif self._state == "THINKING":
            tint_r, tint_g, tint_b = 255, 148, 92
        else:
            tint_r, tint_g, tint_b = 238, 196, 152

        # 1. Twinkling deep-space starfield around the black hole.
        p.setPen(Qt.PenStyle.NoPen)
        for sx, sy, sz, tw in self._stars:
            px, py = sx * w, sy * h
            dist = math.hypot(px - cx, py - cy)
            if dist < bh_r * 1.35:
                continue
            alpha = int((60 + 135 * (0.5 + 0.5 * math.sin(self._phase * 1.4 + tw))))
            p.setBrush(QColor(246, 238, 224, alpha))
            p.drawEllipse(QPointF(px, py), sz, sz)

        # 2. Wide soft gravitational dust halo.
        halo_r = bh_r * (3.1 + 0.35 * energy)
        halo = QRadialGradient(QPointF(cx, cy), halo_r)
        halo.setColorAt(0.0, QColor(tint_r, tint_g, tint_b, int(92 + 52 * energy)))
        halo.setColorAt(0.32, QColor(148, 96, 62, int(68 + 38 * energy)))
        halo.setColorAt(0.65, QColor(42, 26, 18, 28))
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        p.save()
        p.translate(cx, cy)
        p.rotate(9.5)  # Iconic subtle Interstellar diagonal tilt

        # 3. Smooth volumetric Einstein gravitational lensing halos (no ring banding!).
        for y_sign, rx_mul, ry_mul, bright in ((-1.0, 1.88, 1.62, 1.0), (1.0, 1.72, 1.44, 0.58)):
            p.save()
            p.translate(0.0, y_sign * bh_r * 0.24)
            p.scale(rx_mul / max(0.01, ry_mul), 1.0)
            gr = bh_r * ry_mul * (1.0 + 0.08 * energy)
            lg = QRadialGradient(QPointF(0, 0), gr)
            lg.setColorAt(0.0, QColor(0, 0, 0, 0))
            lg.setColorAt(0.56, QColor(255, 250, 232, int(215 * bright)))
            lg.setColorAt(0.67, QColor(tint_r, tint_g, tint_b, int(148 * bright)))
            lg.setColorAt(0.84, QColor(122, 82, 52, int(52 * bright)))
            lg.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(lg)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(0, 0), gr, gr)
            p.restore()

        # Soft asymmetric wispy gas arcs over top & under bottom (painterly Interstellar texture).
        for idx in range(28):
            frac = idx / 27.0
            y_sign = -1.0 if idx < 18 else 1.0
            local_f = (idx / 17.0) if y_sign < 0 else ((idx - 18) / 9.0)
            rx = bh_r * (1.16 + local_f * 0.72 + 0.06 * math.sin(self._phase + idx))
            ry = bh_r * (1.08 + local_f * 0.52) * (0.98 if y_sign < 0 else 0.84)
            rect = QRectF(-rx, -ry + y_sign * bh_r * 0.08, rx * 2.0, ry * 2.0)
            alpha = int((52 * (1.0 - local_f) + 10) * (0.85 if y_sign < 0 else 0.55) * (0.85 + 0.3 * energy))
            col = QColor(
                int(255 - local_f * 55),
                int(244 - local_f * 86),
                int(222 - local_f * 130),
                min(255, alpha),
            )
            pen = QPen(col, 6.0 - local_f * 2.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            start = (8 + (idx * 7) % 18) if y_sign < 0 else (188 + (idx * 9) % 20)
            span = 148 - (idx * 11) % 38
            p.drawArc(rect, int((start + math.sin(self._phase * 0.6 + idx) * 4.0) * 16), span * 16)

        # 4. Pitch-black Event Horizon Sphere + Soft Blazing Photon Ring.
        photon_r = bh_r * (1.18 + 0.05 * energy)
        photon_grad = QRadialGradient(QPointF(0, 0), photon_r)
        photon_grad.setColorAt(0.0, QColor(0, 0, 0, 255))
        photon_grad.setColorAt(0.76, QColor(0, 0, 0, 255))
        photon_grad.setColorAt(0.84, QColor(255, 252, 238, 245))
        photon_grad.setColorAt(0.92, QColor(tint_r, tint_g, tint_b, 145))
        photon_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(photon_grad)
        p.drawEllipse(QPointF(0, 0), photon_r, photon_r)

        p.setBrush(QColor(2, 2, 3, 255))
        p.drawEllipse(QPointF(0, 0), bh_r * 0.96, bh_r * 0.96)

        # 5. Soft feathered Accretion Disk crossing the front of the event horizon (tapered wings!).
        disk_w = bh_r * (3.25 + 0.24 * energy)
        disk_h = bh_r * (0.48 + 0.09 * energy)
        # Wide smoky outer nebula belt (soft radial-like stacked ellipses fading out smoothly).
        for layer, h_mul, w_mul, alpha_m in (
            (0, 1.35, 1.05, 0.28),
            (1, 0.92, 0.96, 0.45),
            (2, 0.56, 0.88, 0.72),
            (3, 0.26, 0.78, 0.95),
        ):
            dw = disk_w * w_mul
            dh = disk_h * h_mul
            grad = QLinearGradient(-dw, 0, dw, 0)
            grad.setColorAt(0.0, QColor(0, 0, 0, 0))
            grad.setColorAt(0.16, QColor(128, 76, 44, int(115 * alpha_m)))
            grad.setColorAt(0.38, QColor(232, 168, 104, int(205 * alpha_m)))
            grad.setColorAt(0.50, QColor(255, 250, 232, int(248 * alpha_m)))
            grad.setColorAt(0.62, QColor(232, 168, 104, int(205 * alpha_m)))
            grad.setColorAt(0.84, QColor(128, 76, 44, int(115 * alpha_m)))
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(grad)
            p.drawEllipse(QPointF(0, bh_r * (0.14 - layer * 0.025)), dw, dh)

        # Animated wispy glowing plasma filaments sweeping across the accretion belt.
        for s in self._streams:
            a0 = s.angle + self._phase * s.speed
            sin_a = math.sin(a0)
            if sin_a < -0.10:
                continue
            rx = bh_r * s.rx_mul * (1.06 + 0.06 * energy)
            ry = bh_r * s.ry_mul * (1.0 + 0.14 * energy)
            rect = QRectF(-rx, -ry + bh_r * 0.12, rx * 2.0, ry * 2.0)
            vis = max(0.0, min(1.0, (sin_a + 0.10) / 1.10))
            alpha = int(s.brightness * vis * (95 + 65 * energy))
            col = QColor(
                int(255 - s.warmth * 78),
                int(246 - s.warmth * 116),
                int(224 - s.warmth * 150),
                min(255, alpha),
            )
            pen = QPen(col, s.thickness * (1.1 + 0.3 * energy))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            start_deg = int((math.degrees(a0) % 360.0) * 16)
            p.drawArc(rect, start_deg, int(44 * 16))

        p.restore()

    # ----------------------------------------------------------- SOLAR CORE --
    def _paint_solar(self, painter: QPainter) -> None:
        w, h = float(self.width()), float(self.height())
        cx, cy = w * 0.5, h * 0.5
        base_r = min(w, h) * 0.37

        (pr, pg, pb), (hr, hg, hb), (dr, dg, db), speed = STATE_PALETTES[self._state]
        breath = 0.5 + 0.5 * math.sin(self._phase * 1.4)
        energy = min(1.0, self._smooth_level + 0.09 * breath)
        if self._state == "THINKING":
            energy = max(energy, 0.34 + 0.16 * breath)
        elif self._state == "LISTENING":
            energy = max(energy, 0.38 + 0.18 * math.sin(self._phase * 2.8))
        elif self._state == "SPEAKING":
            energy = max(energy, 0.42 + 0.18 * breath)

        nebula_r = base_r * (1.72 + 0.24 * energy)
        nebula = QRadialGradient(QPointF(cx, cy), nebula_r)
        nebula.setColorAt(0.0, QColor(pr, pg, pb, int(135 + 65 * energy)))
        nebula.setColorAt(0.28, QColor(dr + 30, dg + 8, db + 4, int(110 + 45 * energy)))
        nebula.setColorAt(0.62, QColor(58, 12, 6, 48))
        nebula.setColorAt(1.0, QColor(4, 2, 2, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(nebula)
        painter.drawEllipse(QPointF(cx, cy), nebula_r, nebula_r)

        for mul, alpha, lw in ((1.22, 48, 0.9), (1.09, 76, 1.0), (0.97, 56, 0.9)):
            rr = base_r * mul
            painter.setPen(QPen(QColor(215, 92, 48, alpha), lw))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), rr, rr)

        tick_r = base_r * 1.13
        rot_deg = (self._phase * 14.0) % 360.0
        for i in range(60):
            ang = math.radians(rot_deg + i * 6.0)
            major = (i % 10 == 0)
            t_in = tick_r - (7.0 if major else 3.2)
            t_out = tick_r + (2.5 if major else 0.0)
            painter.setPen(QPen(QColor(255, 118, 62, 130 if major else 42), 1.3 if major else 0.8))
            painter.drawLine(
                QPointF(cx + math.cos(ang) * t_in, cy + math.sin(ang) * t_in),
                QPointF(cx + math.cos(ang) * t_out, cy + math.sin(ang) * t_out),
            )

        arc_r = base_r * 1.09
        arc_rect = QRectF(cx - arc_r, cy - arc_r, arc_r * 2.0, arc_r * 2.0)
        arc_pen = QPen(QColor(255, 98, 46, 175), 1.8)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        a_rot = int(self._phase * 28.0 * 16)
        for start, span in ((15, 62), (145, 48), (245, 76)):
            painter.drawArc(arc_rect, a_rot + start * 16, span * 16)

        core_outer_r = base_r * (0.76 + 0.08 * energy)
        shell = QRadialGradient(QPointF(cx - core_outer_r * 0.08, cy - core_outer_r * 0.06), core_outer_r)
        shell.setColorAt(0.0, QColor(pr, min(255, pg + 35), pb + 18, 220))
        shell.setColorAt(0.45, QColor(dr + 55, dg + 14, db + 4, 185))
        shell.setColorAt(0.82, QColor(78, 12, 6, 110))
        shell.setColorAt(1.0, QColor(12, 2, 2, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shell)
        painter.drawEllipse(QPointF(cx, cy), core_outer_r, core_outer_r)

        cloud_defs = [
            (-0.10, -0.10, 0.56, 0.72, 0.55),
            (0.14, 0.08, 0.52, 0.65, 0.42),
            (-0.04, 0.16, 0.46, 0.55, 0.35),
            (-0.12, -0.06, 0.34, 0.92, 0.95),
            (0.04, -0.14, 0.28, 0.85, 0.88),
            (0.06, 0.04, 0.24, 0.78, 0.92),
        ]
        for idx, (dx_m, dy_m, r_m, a_s, hot) in enumerate(cloud_defs):
            ox = cx + (dx_m + 0.07 * math.sin(self._phase * (0.9 + idx * 0.21) + idx * 1.4)) * base_r
            oy = cy + (dy_m + 0.07 * math.cos(self._phase * (0.8 + idx * 0.17) + idx * 1.9)) * base_r
            cr = base_r * r_m * (1.0 + 0.14 * energy + 0.06 * math.sin(self._phase * 2.1 + idx))
            g = QRadialGradient(QPointF(ox, oy), cr)
            if hot > 0.8:
                g.setColorAt(0.0, QColor(255, 252, 232, int(230 * a_s)))
                g.setColorAt(0.32, QColor(255, 208, 120, int(195 * a_s)))
                g.setColorAt(0.68, QColor(pr, pg, pb, int(105 * a_s)))
                g.setColorAt(1.0, QColor(dr, dg, db, 0))
            else:
                g.setColorAt(0.0, QColor(255, 148, 56, int(185 * a_s)))
                g.setColorAt(0.45, QColor(pr, max(0, pg - 10), pb, int(125 * a_s)))
                g.setColorAt(1.0, QColor(dr, dg, db, 0))
            painter.setBrush(g)
            painter.drawEllipse(QPointF(ox, oy), cr, cr)

        for idx in range(7):
            wisp = QPainterPath()
            start_a = self._phase * (0.55 + 0.08 * idx) + idx * 0.92
            rad_w = base_r * (0.28 + 0.07 * idx)
            p0 = QPointF(cx + math.cos(start_a) * rad_w * 0.45, cy + math.sin(start_a) * rad_w * 0.45)
            c1 = QPointF(cx + math.cos(start_a + 1.1) * rad_w * 1.15, cy + math.sin(start_a + 1.1) * rad_w * 0.85)
            c2 = QPointF(cx + math.cos(start_a + 2.2) * rad_w * 0.72, cy + math.sin(start_a + 2.2) * rad_w * 1.18)
            p1 = QPointF(cx + math.cos(start_a + 3.0) * rad_w * 0.65, cy + math.sin(start_a + 3.0) * rad_w * 0.55)
            wisp.moveTo(p0)
            wisp.cubicTo(c1, c2, p1)
            alpha_w = int((42 + 48 * energy) * (0.7 + 0.3 * math.sin(self._phase * 2.0 + idx)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 198, 118, alpha_w), 1.6))
            painter.drawPath(wisp)
        painter.setPen(Qt.PenStyle.NoPen)

        projected = []
        tilt = 0.42 + 0.14 * math.sin(self._phase * 0.4)
        cos_t, sin_t = math.cos(tilt), math.sin(tilt)
        for p in self._particles:
            phi = p.phi + self._phase * p.speed_phi * (1.0 + 0.7 * energy)
            theta = p.theta + math.sin(self._phase * 0.8 + p.twinkle_phase) * 0.14 + self._phase * p.speed_theta * 0.18
            pulse = 1.0 + energy * 0.24 * math.sin(self._phase * 3.5 + p.twinkle_phase)
            rad = base_r * p.radius_mul * pulse
            x = rad * math.sin(theta) * math.cos(phi)
            y = rad * math.cos(theta)
            z = rad * math.sin(theta) * math.sin(phi)
            y2 = y * cos_t - z * sin_t
            z2 = y * sin_t + z * cos_t
            depth = (z2 / max(1.0, base_r * 1.4)) * 0.5 + 0.5
            persp = 0.78 + 0.42 * depth
            sx = cx + x * persp
            sy = cy + y2 * persp
            twinkle = 0.55 + 0.45 * math.sin(self._phase * 3.8 + p.twinkle_phase)
            projected.append((z2, sx, sy, p.size * persp, p.heat, depth, twinkle))

        projected.sort(key=lambda item: item[0])
        for _z, sx, sy, sz, heat, depth, twinkle in projected:
            alpha = int((40 + 195 * depth) * twinkle * (0.85 + 0.25 * energy))
            col = self._color_from_heat(heat * (0.65 + 0.35 * depth), alpha, pr, pg, pb, hr, hg, hb)
            if depth > 0.62 and sz > 1.7:
                painter.setBrush(QColor(col.red(), col.green(), col.blue(), max(12, alpha // 4)))
                painter.drawEllipse(QPointF(sx, sy), sz * 2.4, sz * 2.4)
            painter.setBrush(col)
            painter.drawEllipse(QPointF(sx, sy), sz, sz)
