from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, Signal
from PySide6.QtGui import QPainter, QLinearGradient, QColor, QPen, QGuiApplication
from PySide6.QtWidgets import (
    QSlider, QWidget, QLabel, QHBoxLayout, QVBoxLayout, QPushButton,
    QDialog, QLineEdit, QTextEdit, QGraphicsOpacityEffect
)
from .i18n import tr


class GradientClipboardSlider(QSlider):
    def __init__(self, parent=None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setRange(25, 100)
        self.setValue(25)
        self.setFixedHeight(28)
        self.dark = True

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        groove_h = 6
        margin = 10
        y = (self.height() - groove_h) // 2
        usable_w = self.width() - margin * 2
        ratio = (self.value() - self.minimum()) / max(1, (self.maximum() - self.minimum()))
        thumb_x = margin + int(usable_w * ratio)

        track_bg = QColor("#2c303a") if self.dark else QColor("#dce1eb")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_bg)
        p.drawRoundedRect(margin, y, usable_w, groove_h, 3, 3)

        if self.value() > self.minimum():
            grad = QLinearGradient(margin, 0, thumb_x, 0)
            grad.setColorAt(0.0, QColor("#2e7fff"))
            grad.setColorAt(0.5, QColor("#774aff"))
            grad.setColorAt(1.0, QColor("#be15ff"))
            p.setBrush(grad)
            p.drawRoundedRect(margin, y, max(0, thumb_x - margin), groove_h, 3, 3)

        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(QColor("#774aff"), 2.5))
        p.drawEllipse(thumb_x - 8, self.height() // 2 - 8, 16, 16)


class LayoutToastOSD(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.label = QLabel("")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.addWidget(self.label)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_layout(self, text: str, dark: bool) -> None:
        bg = "#1e2028" if dark else "#ffffff"
        fg = "#f8fafc" if dark else "#0f172a"
        self.label.setText(text)
        self.label.setStyleSheet(
            f"background:{bg}; color:{fg}; border:1.5px solid #774aff; "
            f"border-radius:14px; padding:8px 18px; font:600 11pt 'Segoe UI';"
        )
        self.adjustSize()
        avail = QGuiApplication.primaryScreen().availableGeometry()
        self.move(avail.left() + 14, avail.bottom() - self.height() - 12)
        self.show()
        self._hide_timer.start(2000)


class CaretActionTooltip(QWidget):
    revert_letter_clicked = Signal(str, str)
    convert_selection_clicked = Signal(bool)

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.box = QWidget(self)
        self.lay = QHBoxLayout(self.box)
        self.lay.setContentsMargins(8, 6, 8, 6)
        self.lay.setSpacing(6)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.box)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def _clear(self) -> None:
        while self.lay.count():
            item = self.lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def show_letter_revert(self, new_ch: str, old_ch: str, x: int, y: int, dark: bool) -> None:
        self._clear()
        self._apply_style(dark)
        btn = QPushButton(f"{new_ch} → {old_ch}")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: (self.revert_letter_clicked.emit(new_ch, old_ch), self.hide()))
        self.lay.addWidget(btn)
        self.adjustSize()
        self.move(x, max(10, y - self.height() - 12))
        self.show()
        self._timer.start(3500)

    def show_selection_actions(self, lang: str, x: int, y: int, dark: bool) -> None:
        self._clear()
        self._apply_style(dark)
        b_new = QPushButton(tr(lang, "to_new"))
        b_old = QPushButton(tr(lang, "to_old"))
        for b, flag in ((b_new, True), (b_old, False)):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, f=flag: (self.convert_selection_clicked.emit(f), self.hide()))
            self.lay.addWidget(b)
        self.adjustSize()
        self.move(x, max(10, y - self.height() - 14))
        self.show()
        self._timer.start(5000)

    def _apply_style(self, dark: bool) -> None:
        bg = "#1e212b" if dark else "#ffffff"
        fg = "#f8fafc" if dark else "#111827"
        btn_bg = "#2b3040" if dark else "#f1f5f9"
        self.box.setStyleSheet(
            f"QWidget {{ background:{bg}; border:1px solid #774aff; border-radius:10px; }}"
            f"QPushButton {{ background:{btn_bg}; color:{fg}; border:none; border-radius:7px; padding:5px 10px; font:600 9pt 'Segoe UI'; }}"
            f"QPushButton:hover {{ background:#2e7fff; color:#ffffff; }}"
        )


class PastePreviewDialog(QDialog):
    def __init__(self, lang: str, orig_text: str, converted_text: str, dark: bool, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(lang, "paste_title"))
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(610, 420)
        self.choice = "cancel"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        lay.addWidget(QLabel(tr(lang, "paste_subtitle")))
        lay.addWidget(QLabel(f"<b>{tr(lang, 'paste_orig')}</b>"))
        self.orig_edit = QLineEdit(orig_text)
        self.orig_edit.setReadOnly(True)
        lay.addWidget(self.orig_edit)

        lay.addWidget(QLabel(f"<b>{tr(lang, 'paste_res')}</b>"))
        self.res_edit = QLineEdit(converted_text)
        lay.addWidget(self.res_edit)
        lay.addStretch()

        btns = QHBoxLayout()
        self.btn_apply = QPushButton(tr(lang, "paste_apply"))
        self.btn_raw = QPushButton(tr(lang, "paste_raw"))
        self.btn_apply.setMinimumHeight(40)
        self.btn_raw.setMinimumHeight(40)
        self.btn_apply.clicked.connect(lambda: (setattr(self, "choice", "apply"), self.accept()))
        self.btn_raw.clicked.connect(lambda: (setattr(self, "choice", "raw"), self.accept()))
        btns.addWidget(self.btn_apply)
        btns.addWidget(self.btn_raw)
        lay.addLayout(btns)

        bg = "#1b1d24" if dark else "#ffffff"
        fg = "#f1f5f9" if dark else "#111827"
        inp = "#252834" if dark else "#f9fafb"
        brd = "#3b4252" if dark else "#d1d5db"
        self.setStyleSheet(
            f"QDialog {{ background:{bg}; color:{fg}; font-family:'Segoe UI'; }}"
            f"QLabel {{ color:{fg}; font-size:10pt; }}"
            f"QLineEdit {{ background:{inp}; color:{fg}; border:1px solid {brd}; border-radius:8px; padding:10px; font-size:10.5pt; }}"
            f"QPushButton {{ background:{inp}; color:{fg}; border:1px solid {brd}; border-radius:8px; font-weight:600; }}"
            f"QPushButton:hover {{ border-color:#2e7fff; }}"
        )


class FullTextModal(QDialog):
    def __init__(self, lang: str, text: str, dark: bool, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.resize(560, 380)

        eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(eff)
        self._anim = QPropertyAnimation(eff, b"opacity", self)
        self._anim.setDuration(200)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.start()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)

        edit = QTextEdit()
        edit.setReadOnly(True)
        edit.setPlainText(text)
        lay.addWidget(edit)

        row = QHBoxLayout()
        btn_copy = QPushButton(tr(lang, "copy_all"))
        btn_close = QPushButton(tr(lang, "close"))
        btn_copy.clicked.connect(lambda: (QGuiApplication.clipboard().setText(text), btn_copy.setText(tr(lang, "copied"))))
        btn_close.clicked.connect(self.accept)
        row.addStretch()
        row.addWidget(btn_copy)
        row.addWidget(btn_close)
        lay.addLayout(row)

        bg = "#1c1e26" if dark else "#ffffff"
        fg = "#f8fafc" if dark else "#0f172a"
        card = "#252834" if dark else "#f8fafc"
        self.setStyleSheet(
            f"QDialog {{ background:{bg}; border:1px solid #774aff; border-radius:14px; }}"
            f"QTextEdit {{ background:{card}; color:{fg}; border:1px solid #3f4454; border-radius:10px; padding:10px; font:10pt 'Segoe UI'; }}"
            f"QPushButton {{ background:#2e7fff; color:#ffffff; border:none; border-radius:8px; padding:8px 16px; font:600 9.5pt 'Segoe UI'; }}"
            f"QPushButton:hover {{ background:#774aff; }}"
        )
