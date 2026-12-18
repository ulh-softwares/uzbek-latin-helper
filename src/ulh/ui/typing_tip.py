"""Small non-activating tooltip shown above the caret after a live replacement."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .. import winapi
from . import theme


class TypingTip(QWidget):
    revert_clicked = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setFocusPolicy(Qt.NoFocus)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 5, 5)
        lay.setSpacing(8)
        self.lbl = QLabel()
        self.btn = QPushButton()
        self.btn.setFocusPolicy(Qt.NoFocus)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(self._clicked)
        lay.addWidget(self.lbl)
        lay.addWidget(self.btn)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.hide)
        self.seconds = 3.0
        self.apply_theme("dark")
        winapi.make_noactivate(int(self.winId()))

    def apply_theme(self, mode: str) -> None:
        p = theme.PALETTES[mode]
        self.setStyleSheet(f"""
            TypingTip {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 10px; }}
            QLabel {{ background: transparent; color: {p['text']}; font-size: 15px; font-weight: 700; }}
            QPushButton {{ background: {theme.ACCENT}; color: white; border: none; border-radius: 8px;
                           padding: 4px 10px; font-weight: 600; }}
            QPushButton:hover {{ background: #3bb8f6; }}""")

    def show_for(self, x: int, y: int, caret_h: int, new: str, old: str) -> None:
        self.lbl.setText(new)
        self.btn.setText(f"→ {old}")
        self.adjustSize()
        screen = QGuiApplication.screenAt(QPoint(x, y)) or QGuiApplication.primaryScreen()
        r = screen.devicePixelRatio()
        lx, ly = int(x / r), int(y / r)
        pos = QPoint(lx - 6, ly - self.height() - 6)
        geo = screen.availableGeometry()
        if pos.y() < geo.top():
            pos.setY(ly + int(caret_h / r) + 6)
        pos.setX(max(geo.left(), min(pos.x(), geo.right() - self.width())))
        self.move(pos)
        self.show()
        self.raise_()
        self.timer.start(int(self.seconds * 1000))

    def physical_rect(self):
        g = self.geometry()
        r = self.screen().devicePixelRatio() if self.screen() else 1.0
        return (int(g.left() * r), int(g.top() * r), int(g.right() * r), int(g.bottom() * r))

    def _clicked(self):
        self.hide()
        self.revert_clicked.emit()
