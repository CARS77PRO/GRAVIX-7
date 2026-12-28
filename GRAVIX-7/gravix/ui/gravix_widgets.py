"""High-craft GRAVIX-7 HUD widgets: Radial Arc Gauges, Signal Bars, and Dot-Matrix Eclipse Renderer."""

from __future__ import annotations

import math
import random
from typing import List, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QWidget


class RadialArcGauge(QWidget):
    """Sleek crimson-amber circular telemetry arc gauge inspired by GRAVIX-7 HUD."""

    def __init__(self, label: str, value: float = 0.0, size: int = 44, fmt: str = "{:.1f}", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._value = max(0.0, min(100.0, value))
        self._size = size
        self._fmt = fmt
        self.setFixedSize(size + 48, size + 2)

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(self._size)
        r = s * 0.40
        cx = s * 0.5
        cy = float(self.height()) * 0.5
        rect = QRectF(cx - r, cy - r, r * 2.0, r * 2.0)

        # Dim background ring.
        p.setPen(QPen(QColor(96, 30, 20, 145), 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(rect)

        # Glowing active arc.
        span_deg = int((self._value / 100.0) * 320.0 * 16)
        arc_pen = QPen(QColor(255, 118, 52, 235), 2.8)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(arc_pen)
        p.drawArc(rect, 90 * 16, -span_deg)

        # Crisp center readout value.
        p.setPen(QColor(255, 226, 198, 235))
        f = p.font()
        f.setPointSize(7)
        f.setBold(True)
        import sys as _sys
        f.setFamily("Consolas" if _sys.platform == "win32" else "Menlo")
        p.setFont(f)
        p.drawText(QRectF(0, cy - 7, s, 14), Qt.AlignmentFlag.AlignCenter, self._fmt.format(self._value))

        # Side label.
        p.setPen(QColor(218, 126, 86, 205))
        f2 = p.font()
        f2.setPointSize(7)
        f2.setBold(True)
        p.setFont(f2)
        p.drawText(
            QRectF(s + 2, cy - 8, float(self.width()) - s - 2, 16),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label,
        )
        p.end()


class MiniArcRow(QWidget):
    """Compact horizontal row of 4 mini circular gauges (bottom-right GRAVIX-7 panel)."""

    def __init__(self, labels: Tuple[str, str, str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._labels = labels
        self._values = [14.0, 41.0, 79.0, 28.0]
        self.setFixedSize(236, 48)

    def set_values(self, vals: List[float]) -> None:
        self._values = [max(0.0, min(100.0, float(v))) for v in vals[:4]]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        step = w / 4.0
        for i, (lbl, val) in enumerate(zip(self._labels, self._values)):
            cx = step * i + step * 0.5
            cy = 18.0
            r = 12.0
            rect = QRectF(cx - r, cy - r, r * 2.0, r * 2.0)
            p.setPen(QPen(QColor(92, 28, 18, 145), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(rect)
            pen = QPen(QColor(255, 114, 48, 235), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, 90 * 16, -int((val / 100.0) * 330.0 * 16))
            p.setPen(QColor(255, 224, 194, 215))
            f = p.font()
            f.setPointSize(6)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(cx - 14, cy - 6, 28, 12), Qt.AlignmentFlag.AlignCenter, f"{val:.0f}")
            p.setPen(QColor(186, 108, 72, 185))
            p.drawText(QRectF(step * i, 33, step, 12), Qt.AlignmentFlag.AlignCenter, lbl)
        p.end()


class EclipseRenderer:
    """Renders the fiery dot-matrix GRAVIX-7 Event Horizon Eclipse scaled live by hand movement."""

    def __init__(self) -> None:
        rng = random.Random(707)
        # Precomputed golden/amber/crimson ring spark particles around the eclipse.
        self._ring_sparks: List[Tuple[float, float, float, float, float]] = [
            # (angle, r_offset_mul, size, heat, twinkle_phase)
            (rng.uniform(0.0, 2.0 * math.pi), rng.uniform(0.92, 1.85), rng.uniform(0.9, 2.4), rng.uniform(0.0, 1.0), rng.uniform(0.0, 6.28))
            for _ in range(320)
        ]
        # Precomputed horizontal wavy particle accretion jet points.
        self._jet_pts: List[Tuple[float, float, float, float, float]] = []
        for _ in range(340):
            side = rng.choice((-1.0, 1.0))
            dist = rng.uniform(0.16, 0.54)  # normalized screen width fraction from center
            spread_y = rng.gauss(0.0, 0.032 + (dist - 0.16) * 0.045)
            phase = rng.uniform(0.0, 6.28)
            heat = max(0.0, min(1.0, 1.0 - (dist - 0.14) * 1.9 + rng.uniform(-0.2, 0.2)))
            self._jet_pts.append((side, dist, spread_y, phase, heat))

    def paint(
        self,
        p: QPainter,
        w: float,
        h: float,
        phase: float,
        scale: float = 1.0,
        energy: float = 0.0,
        hand_verified: bool = False,
    ) -> None:
        cx, cy = w * 0.5, h * 0.49
        bh_r = min(w, h) * 0.205 * max(0.50, min(1.90, scale))
        pulse = 0.5 + 0.5 * math.sin(phase * 1.4)

        # 1. Deep obsidian-crimson background fill + fiery central halo.
        p.fillRect(QRectF(0, 0, w, h), QColor(6, 1, 1))
        aura_r = max(bh_r * 2.55, min(w, h) * 0.44)
        aura = QRadialGradient(QPointF(cx, cy), aura_r)
        aura.setColorAt(0.0, QColor(255, 168, 52, int(115 + 35 * pulse + 35 * energy)))
        aura.setColorAt(0.32, QColor(208, 62, 18, int(135 + 30 * energy)))
        aura.setColorAt(0.62, QColor(88, 14, 8, 92))
        aura.setColorAt(1.0, QColor(6, 1, 1, 0))
        p.fillRect(QRectF(0, 0, w, h), aura)

        # 2. Horizontal wavy fiery particle accretion jets streaming left & right!
        p.setPen(Qt.PenStyle.NoPen)
        for side, dist, sy_base, ph, heat in self._jet_pts:
            px = cx + side * (bh_r * 0.96 + dist * w * 0.62)
            if px < -10 or px > w + 10:
                continue
            wave_y = math.sin(dist * 16.0 - phase * 1.6 + side * 0.8) * h * 0.036
            py = cy + wave_y + sy_base * h
            tw = 0.5 + 0.5 * math.sin(phase * 2.8 + ph)
            alpha = int((45 + 150 * heat) * tw * (0.85 + 0.28 * energy))
            col = QColor(
                int(255),
                int(78 + 148 * heat),
                int(16 + 78 * heat),
                min(255, alpha),
            )
            sz = 1.1 + 1.8 * heat
            p.setBrush(col)
            p.drawRect(QRectF(px - sz * 0.5, py - sz * 0.5, sz, sz))

        # 3. Blazing multi-band dot-matrix / halftone photon ring!
        # Soft luminous core glow bands.
        ring_outer = bh_r * (1.46 + 0.05 * pulse + 0.08 * energy)
        ring_grad = QRadialGradient(QPointF(cx, cy), ring_outer)
        ring_grad.setColorAt(0.0, QColor(0, 0, 0, 0))
        ring_grad.setColorAt(0.64, QColor(0, 0, 0, 0))
        ring_grad.setColorAt(0.70, QColor(255, 232, 138, 250))
        ring_grad.setColorAt(0.75, QColor(255, 168, 42, 235))
        ring_grad.setColorAt(0.83, QColor(225, 68, 16, 175))
        ring_grad.setColorAt(0.94, QColor(120, 22, 8, 65))
        ring_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(ring_grad)
        p.drawEllipse(QPointF(cx, cy), ring_outer, ring_outer)

        # Crisp concentric pixel-like glowing arcs for that authentic sci-fi Eclipse ring.
        for r_mul, color, lw in (
            (1.02, QColor(255, 246, 188, 245), 3.4),
            (1.06, QColor(255, 178, 48, 220), 2.4),
            (1.11, QColor(255, 96, 24, 180), 2.0),
            (1.16, QColor(200, 46, 16, 115), 1.4),
        ):
            p.setBrush(Qt.BrushStyle.NoBrush)
            pen = QPen(color, lw)
            p.setPen(pen)
            rr = bh_r * r_mul
            p.drawEllipse(QPointF(cx, cy), rr, rr)

        # 4. Pitch-black Event Horizon Sphere.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(2, 1, 1, 255))
        p.drawEllipse(QPointF(cx, cy), bh_r, bh_r)

        # 5. Subtle dot-matrix halftone overlay across the glowing ring & screen (signature texture!).
        step = 10
        p.setPen(Qt.PenStyle.NoPen)
        for gy in range(0, int(h), step):
            dy = gy - cy
            if abs(dy) > ring_outer * 1.15:
                continue
            for gx in range(0, int(w), step):
                dx = gx - cx
                dist = math.hypot(dx, dy)
                if bh_r * 0.99 < dist < ring_outer * 1.12:
                    t = (dist - bh_r) / max(1.0, ring_outer - bh_r)
                    # Bright golden-white near inner edge fading to fiery crimson outward!
                    if t < 0.25:
                        col = QColor(255, 250, 198, int(195 * (1.0 - t * 2.0)))
                    elif t < 0.65:
                        col = QColor(255, 138, 32, int(155 * (1.0 - (t - 0.25))))
                    else:
                        col = QColor(210, 48, 16, int(110 * (1.0 - (t - 0.65) / 0.48)))
                    p.setBrush(col)
                    p.drawRect(QRectF(gx - 2.0, gy - 2.0, 4.0, 4.0))

        # Subtle faint technical grid dots across dark outer space.
        p.setBrush(QColor(210, 68, 34, 34))
        grid_step = 32
        for gy in range(grid_step, int(h), grid_step):
            for gx in range(grid_step, int(w), grid_step):
                p.drawRect(QRectF(gx, gy, 1.5, 1.5))

        # 6. Orbiting fiery pixel sparks drifting out from the photon ring.
        for ang, r_mul, sz, heat, tw in self._ring_sparks:
            a = ang + phase * (0.14 + 0.16 * heat)
            rr = bh_r * (r_mul + 0.06 * math.sin(phase * 1.8 + tw))
            sx = cx + math.cos(a) * rr
            sy = cy + math.sin(a) * rr
            alpha = int((65 + 165 * (0.5 + 0.5 * math.sin(phase * 3.0 + tw))) * (0.85 + 0.25 * energy))
            col = QColor(255, int(110 + 135 * heat), int(28 + 100 * heat), min(255, alpha))
            p.setBrush(col)
            p.drawRect(QRectF(sx - sz * 0.5, sy - sz * 0.5, sz, sz))

        # 7. Crisp inner hand-verified indicator hairline when right hand is locked!
        if hand_verified:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 224, 138, 115), 1.2, Qt.PenStyle.DashLine))
            p.drawEllipse(QPointF(cx, cy), bh_r * 1.28, bh_r * 1.28)

        # 8. Precision top & bottom technical telemetry rails matching reference.
        p.setPen(QPen(QColor(225, 82, 38, 86), 1.0))
        p.drawLine(QPointF(24, 62), QPointF(w - 24, 62))
        p.drawLine(QPointF(24, h - 78), QPointF(w - 24, h - 78))

        # Subtle mini frequency tick bars centered in the open top rail.
        start_x = int(w * 0.30)
        end_x = int(w * 0.66)
        for idx, tx in enumerate(range(start_x, end_x, 12)):
            th = 3 + int(11 * abs(math.sin(phase * 1.5 + idx * 0.42)))
            p.setPen(QPen(QColor(235, 92, 42, 92), 2.0))
            p.drawLine(QPointF(tx, 16), QPointF(tx, 16 + th))

        # Subtle targeting circle on bottom rail.
        p.setPen(QPen(QColor(225, 92, 46, 120), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(w * 0.27, h - 78), 16, 16)
        p.drawLine(QPointF(w * 0.27 - 22, h - 78), QPointF(w * 0.27 + 22, h - 78))
