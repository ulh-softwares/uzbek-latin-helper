"""Animated mascot: breathing, blinking/winking, eyes following the cursor, a waving hand."""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "mascot"


class MascotWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.L = json.loads((ASSETS / "layout.json").read_text())
        self.frames = [QPixmap(str(ASSETS / f"body_{i:03d}.png")) for i in range(self.L["frames"] + 1)]
        self.eye_open = QPixmap(str(ASSETS / "eye_open.png"))
        self.eye_wink = QPixmap(str(ASSETS / "eye_wink.png"))
        cw, ch = self.L["canvas"]
        self.setFixedSize(int(cw * 0.78), int(ch * 0.78))
        self.dark = True
        self.animated = True
        self._t = 0.0
        self._wave = -1                 # -1 = idle, else index into frames (1..N)
        self._tick_n = 0
        self._left_closed = 0           # ticks left with the left eye shut
        self._right_open = 0            # ticks left with both eyes open
        self._next_blink = 60
        self._next_wave = 200
        self._timer = QTimer(self, interval=33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ---- control
    def set_dark(self, dark: bool) -> None:
        self.dark = dark
        self.update()

    def set_animated(self, on: bool) -> None:
        self.animated = on
        if on:
            self._timer.start()
        else:
            self._timer.stop()
            self._wave, self._left_closed, self._right_open = -1, 0, 0
            self.update()

    def wave(self) -> None:
        if self._wave < 0:
            self._wave = 1

    def mousePressEvent(self, e):
        self.wave()
        self._right_open = 28
        super().mousePressEvent(e)

    def enterEvent(self, e):
        self.wave()
        super().enterEvent(e)

    # ---- animation
    def _tick(self) -> None:
        self._tick_n += 1
        self._t += 0.033
        if self._wave > 0 and self._tick_n % 3 == 0:        # ~10 fps for the hand
            self._wave += 1
            if self._wave > self.L["frames"]:
                self._wave = -1
        if self._left_closed:
            self._left_closed -= 1
        if self._right_open:
            self._right_open -= 1
        self._next_blink -= 1
        if self._next_blink <= 0:
            self._left_closed = 5
            if random.random() < 0.3:
                self._right_open = 36
            self._next_blink = random.randint(70, 170)
        self._next_wave -= 1
        if self._next_wave <= 0:
            self.wave()
            self._next_wave = random.randint(330, 560)
        self.update()

    # ---- painting
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        W, H = self.width(), self.height()
        cw, ch = self.L["canvas"]
        s = min(W / cw, H / ch)
        ox, oy = (W - cw * s) / 2, H - ch * s
        # soft glow so the white fur reads on light themes too
        g = QRadialGradient(QPointF(W * 0.52, H * 0.55), W * 0.55)
        c = QColor("#6d63f0" if self.dark else "#8f86ff")
        c.setAlpha(70 if self.dark else 60)
        g.setColorAt(0, c)
        c.setAlpha(0)
        g.setColorAt(1, c)
        p.fillRect(self.rect(), g)

        breath = math.sin(self._t * 2.0) * 0.012 if self.animated else 0.0
        feet = self.L["feet_y"]
        p.translate(ox, oy)
        p.scale(s, s)
        p.translate(0, feet)
        p.scale(1.0 - breath / 2, 1.0 + breath)           # breathe, anchored at the feet
        p.translate(0, -feet)

        idx = self._wave if self._wave > 0 else 0
        p.drawPixmap(0, 0, self.frames[idx])

        # eyes follow the cursor a little
        gp = self.mapToGlobal(QPointF(W / 2, H / 3).toPoint())
        cur = QCursor.pos()
        dx, dy = cur.x() - gp.x(), cur.y() - gp.y()
        d = math.hypot(dx, dy) or 1
        k = min(d / 150.0, 1.0) * 3.0
        off = (dx / d * k, dy / d * k * 0.7) if self.animated else (0, 0)
        ew, eh = self.L["eye_size"]
        bob = math.sin(self._t * 2.0 - 0.5) * 1.2 if self.animated else 0
        for (cx, cy), open_ in ((self.L["eye1"], self._left_closed == 0),
                                (self.L["eye2"], self._right_open > 0)):
            pm = self.eye_open if open_ else self.eye_wink
            p.drawPixmap(QRectF(cx - ew / 2 + off[0], cy - eh / 2 + off[1] + bob, ew, eh), pm, QRectF(pm.rect()))
        p.end()
