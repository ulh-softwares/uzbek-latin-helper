import math
import random
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF
from PySide6.QtGui import QPainter, QPixmap, QColor, QFont, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

ACTIVE_PHRASES = [
    "Salom! Yaxşimisiz?",
    "Bugun ajoyib kun!",
    "Men Sizga yordam berişga tayyorman!",
    "Men Öşaman!",
    "Matnlarni xatosiz yangi alifboga ögiraman!",
    "Meni Zafar Vaxobov yaratgan!",
    "Pastdagi havolalarga e’tibor bering",
]

SLEEP_PHRASE = "Men uxlayapman!  Uyğotmoqçi bölsangiz - lotin klaviaturaga öting)"


class ChatBubbleOverlay(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.text = ""
        self.fluffy = False
        self.dark = True
        self._target = QPoint(0, 0)
        self._current = QPointF(0, 0)

        self._lerp_timer = QTimer(self)
        self._lerp_timer.timeout.connect(self._step_follow)
        self._lerp_timer.start(16)

    def show_bubble(self, text: str, global_pos: QPoint, fluffy: bool, dark: bool) -> None:
        self.text = text
        self.fluffy = fluffy
        self.dark = dark
        fm = self.fontMetrics()
        rect = fm.boundingRect(0, 0, 240, 200, Qt.TextFlag.TextWordWrap, text)
        self.resize(rect.width() + 34, rect.height() + 28)
        self._target = QPoint(global_pos.x() + 16, global_pos.y() - self.height() - 8)
        if not self.isVisible():
            self._current = QPointF(self._target)
            self.move(self._target)
            self.show()
        self.update()

    def update_cursor(self, global_pos: QPoint) -> None:
        self._target = QPoint(global_pos.x() + 16, global_pos.y() - self.height() - 8)

    def _step_follow(self) -> None:
        if not self.isVisible():
            return
        dx = self._target.x() - self._current.x()
        dy = self._target.y() - self._current.y()
        self._current.setX(self._current.x() + dx * 0.22)
        self._current.setY(self._current.y() + dy * 0.22)
        self.move(int(self._current.x()), int(self._current.y()))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        bg = QColor("#252836") if self.dark else QColor("#ffffff")
        fg = QColor("#f1f5f9") if self.dark else QColor("#111827")
        border = QColor("#774aff") if self.fluffy else QColor("#2e7fff")

        if self.fluffy:
            path = QPainterPath()
            path.addRoundedRect(6, 6, w - 12, h - 12, 14, 14)
            for cx, cy, cr in [(16, 10, 9), (w - 18, 12, 10), (18, h - 12, 9), (w - 16, h - 10, 9), (w / 2, 7, 10)]:
                path.addEllipse(QPointF(cx, cy), cr, cr)
            p.setPen(QPen(border, 2))
            p.setBrush(bg)
            p.drawPath(path.simplified())
        else:
            p.setPen(QPen(border, 1.5))
            p.setBrush(bg)
            p.drawRoundedRect(2, 2, w - 4, h - 4, 14, 14)

        p.setPen(fg)
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        p.drawText(16, 10, w - 32, h - 20, Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignCenter, self.text)


class MascotWidget(QWidget):
    def __init__(self, mascot_path: Path, sleep_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(170, 175)
        self.setMouseTracking(True)
        self.pm_active = QPixmap(str(mascot_path))
        self.pm_sleep = QPixmap(str(sleep_path))
        self.is_sleeping = False
        self.dark_theme = True
        self._phase = 0.0
        self._bounce_t = -1.0
        self._bubble = ChatBubbleOverlay()
        self._zzz_offsets = [0.0, 0.33, 0.66]

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start(30)

        self._bounce_timer = QTimer(self)
        self._bounce_timer.timeout.connect(self._trigger_bounce)
        self._bounce_timer.start(60_000)

    def set_sleeping(self, sleeping: bool) -> None:
        self.is_sleeping = sleeping
        self.update()

    def _trigger_bounce(self) -> None:
        if not self.is_sleeping:
            self._bounce_t = 0.0

    def _tick(self) -> None:
        self._phase += 0.07
        if self._bounce_t >= 0.0:
            self._bounce_t += 0.08
            if self._bounce_t > math.pi:
                self._bounce_t = -1.0
        if self.is_sleeping:
            self._zzz_offsets = [(z + 0.015) % 1.0 for z in self._zzz_offsets]
        self.update()

    def enterEvent(self, event) -> None:
        phrase = SLEEP_PHRASE if self.is_sleeping else random.choice(ACTIVE_PHRASES)
        self._bubble.show_bubble(phrase, self.mapToGlobal(event.position().toPoint()), self.is_sleeping, self.dark_theme)
        super().enterEvent(event)

    def mouseMoveEvent(self, event) -> None:
        self._bubble.update_cursor(self.mapToGlobal(event.position().toPoint()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._bubble.hide()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pm = self.pm_sleep if self.is_sleeping else self.pm_active
        if pm.isNull():
            return

        dy = math.sin(self._phase) * 2.5
        if self._bounce_t >= 0.0:
            dy -= math.sin(self._bounce_t) * 14.0
        angle = math.sin(self._phase * 0.7) * (1.2 if self.is_sleeping else 2.2)

        p.save()
        p.translate(self.width() / 2, self.height() / 2 + 12 + dy)
        p.rotate(angle)
        scaled = pm.scaled(148, 148, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap(-scaled.width() // 2, -scaled.height() // 2, scaled)
        p.restore()

        if self.is_sleeping:
            for idx, prog in enumerate(self._zzz_offsets):
                alpha = int(255 * (1.0 - prog))
                p.setPen(QColor(150, 170, 255, alpha))
                p.setFont(QFont("Segoe UI", 9 + idx * 2, QFont.Weight.Bold))
                x = 112 + idx * 12 + math.sin(prog * 6) * 4
                y = 32 - prog * 28
                p.drawText(int(x), int(y), "Z" if idx % 2 == 0 else "z")
