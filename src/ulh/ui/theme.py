"""Light / dark / follow-system theming."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

PALETTES = {
    "dark": dict(bg="#1b1b1f", card="#25252b", text="#f2f2f5", muted="#9a9aa6", border="#34343c",
                 input="#202026", hover="#2f2f37", glow="#3a3358", ok="#22c37e"),
    "light": dict(bg="#f4f5f9", card="#ffffff", text="#17171c", muted="#6b6b78", border="#dcdfe8",
                  input="#ffffff", hover="#ebedf4", glow="#dcd8f7", ok="#12a066"),
}
ACCENT, ACCENT2 = "#1fa8ee", "#6d63f0"
CHECK = (Path(__file__).resolve().parent.parent / "assets" / "check.png").as_posix()


def resolve(setting: str) -> str:
    if setting in ("light", "dark"):
        return setting
    try:
        return "dark" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
    except Exception:
        return "dark"


def stylesheet(mode: str) -> str:
    p = PALETTES[mode]
    return f"""
* {{ font-family: 'Segoe UI Variable', 'Segoe UI', 'Inter', sans-serif; font-size: 13px; }}
QWidget {{ background: {p['bg']}; color: {p['text']}; }}
QDialog, QMainWindow {{ background: {p['bg']}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 24px; font-weight: 700; }}
QLabel#status {{ color: {p['ok']}; font-weight: 600; font-size: 14px; }}
QLabel#muted {{ color: {p['muted']}; }}
QLabel#h2 {{ font-weight: 600; font-size: 14px; }}
QFrame#card {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 12px; }}
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton {{ background: transparent; }}
QPushButton {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 8px 16px; }}
QPushButton:hover {{ background: {p['hover']}; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border: none; font-weight: 600; padding: 10px 28px; border-radius: 18px; }}
QPushButton#primary:hover {{ background: #3bb8f6; }}
QPushButton#purple {{ background: {ACCENT2}; color: white; border: none; font-weight: 600; border-radius: 16px; padding: 9px 24px; }}
QPushButton#purple:hover {{ background: #8178f5; }}
QPushButton#cyan {{ background: {ACCENT}; color: white; border: none; font-weight: 600; border-radius: 16px; padding: 9px 24px; }}
QPushButton#cyan:hover {{ background: #3bb8f6; }}
QPushButton#pink {{ background: #e1306c; color: white; border: none; font-weight: 600; border-radius: 16px; padding: 9px 20px; }}
QPushButton#pink:hover {{ background: #ee4f84; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: 14px; padding: 7px 16px; color: {p['muted']}; font-weight: 600; }}
QPushButton#nav:hover {{ background: {p['hover']}; }}
QPushButton#nav:checked {{ background: {ACCENT}; color: white; }}
QPushButton#default {{ border: 2px solid {ACCENT}; }}
QPlainTextEdit, QTextEdit, QLineEdit, QListWidget, QComboBox, QSpinBox, QDoubleSpinBox {{
  background: {p['input']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 6px; selection-background-color: {ACCENT}; }}
QListWidget::item {{ padding: 8px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {ACCENT}; color: white; }}
QComboBox QAbstractItemView {{ background: {p['card']}; selection-background-color: {ACCENT}; }}
QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 17px; height: 17px; }}
QCheckBox::indicator {{ border: 1px solid {p['border']}; border-radius: 5px; background: {p['input']}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url({CHECK}); }}
QRadioButton::indicator {{ border: 1px solid {p['border']}; border-radius: 9px; background: {p['input']}; }}
QRadioButton::indicator:checked {{ background: {ACCENT}; border: 4px solid {p['input']}; outline: 1px solid {ACCENT}; }}
QProgressBar {{ background: {p['input']}; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['border']}; }}
QFrame#line {{ background: {ACCENT}; max-height: 1px; min-height: 1px; border: none; }}
"""
