"""Paste preview dialog (original vs. editable result, new letters highlighted)."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout)

from ..engine import LANG_NAMES, Analysis
from ..i18n import lang, tr

_NEW = re.compile("[ŞÇĞÖşçğö]")


class _Hi(QSyntaxHighlighter):
    def __init__(self, doc, color):
        super().__init__(doc)
        self.fmt = QTextCharFormat()
        self.fmt.setForeground(QColor(color))
        self.fmt.setFontWeight(QFont.Bold)

    def highlightBlock(self, text):
        for m in _NEW.finditer(text):
            self.setFormat(m.start(), 1, self.fmt)


class PasteDialog(QDialog):
    PASTE, PLAIN, CANCEL = 1, 2, 0

    def __init__(self, analysis: Analysis, dark: bool, parent=None):
        super().__init__(parent, Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowCloseButtonHint)
        self.setWindowTitle(tr("pd_title"))
        self.resize(620, 500)
        self.choice = self.CANCEL
        self.auto_next = False
        a = analysis
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(8)
        lay.addWidget(QLabel(tr("pd_intro")))
        name = LANG_NAMES[lang()].get(a.lang, a.lang)
        det = QLabel(tr("pd_detected" if a.confident else "pd_unsure", l=name))
        det.setObjectName("muted")
        lay.addWidget(det)

        l1 = QLabel(f"<b>{tr('pd_src')}</b>")
        lay.addWidget(l1)
        self.src = QPlainTextEdit(a.text)
        self.src.setReadOnly(True)
        lay.addWidget(self.src, 1)
        l2 = QLabel(f"<b>{tr('pd_res')}</b>")
        lay.addWidget(l2)
        self.res = QPlainTextEdit(a.converted)
        self.res.setStyleSheet(f"color: {'#37d08a' if dark else '#0a7a4b'};")
        _Hi(self.res.document(), "#37d08a" if dark else "#0a7a4b")
        lay.addWidget(self.res, 1)
        self.chk = QCheckBox(tr("pd_auto"))
        lay.addWidget(self.chk)

        row = QHBoxLayout()
        b1 = QPushButton(tr("pd_paste"))
        b1.setObjectName("default")
        b1.setDefault(True)
        b2 = QPushButton(tr("pd_plain"))
        b1.clicked.connect(lambda: self._done(self.PASTE))
        b2.clicked.connect(lambda: self._done(self.PLAIN))
        row.addWidget(b1)
        row.addWidget(b2)
        lay.addLayout(row)
        b1.setFocus()

    def _done(self, c):
        self.choice = c
        self.auto_next = self.chk.isChecked()
        self.accept()

    def result_text(self) -> str:
        return self.res.toPlainText()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier) \
                and not self.res.hasFocus():
            self._done(self.PASTE)
            return
        super().keyPressEvent(e)
