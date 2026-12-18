from __future__ import annotations

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, AUTHOR, LINK_INSTAGRAM, LINK_TELEGRAM, LINK_WEBSITE, winapi
from ..i18n import tr
from .pages import HistoryPage, HomePage, SettingsPage, TextPage


class MainWindow(QMainWindow):
    def __init__(self, settings, history, icon: QIcon):
        super().__init__()
        self.s = settings
        self.quitting = False
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icon)
        self.resize(780, 560)
        self.setMinimumSize(700, 520)
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 10, 0, 0)
        root.setSpacing(6)

        nav = QHBoxLayout()
        nav.setContentsMargins(20, 0, 20, 0)
        self.group = QButtonGroup(self)
        self.stack = QStackedWidget()
        self.home = HomePage(settings)
        self.text = TextPage(settings, history)
        self.hist = HistoryPage(settings, history)
        self.sett = SettingsPage(settings, history)
        for i, (key, page) in enumerate((("nav_home", self.home), ("nav_text", self.text),
                                         ("nav_history", self.hist), ("nav_settings", self.sett))):
            b = QPushButton(tr(key))
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b, i)
            nav.addWidget(b)
            self.stack.addWidget(page)
        nav.addStretch()
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self._go)
        root.addLayout(nav)
        root.addWidget(self.stack, 1)

        line = QFrame()
        line.setObjectName("line")
        root.addWidget(line)
        foot = QHBoxLayout()
        foot.setContentsMargins(24, 10, 24, 14)
        who = QVBoxLayout()
        who.setSpacing(0)
        name = QLabel(f"<b style='color:#1fa8ee'>{AUTHOR}</b> <span style='color:#1fa8ee'>✔</span>")
        role = QLabel(tr("developer"))
        role.setObjectName("muted")
        who.addWidget(name)
        who.addWidget(role)
        foot.addLayout(who)
        foot.addStretch()
        for key, obj, url in (("website", "purple", LINK_WEBSITE), ("telegram", "cyan", LINK_TELEGRAM),
                              ("instagram", "pink", LINK_INSTAGRAM)):
            b = QPushButton(tr(key))
            b.setObjectName(obj)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            foot.addWidget(b)
        root.addLayout(foot)

    def _go(self, i):
        self.stack.setCurrentIndex(i)
        if i == 2:
            self.hist.refresh()

    def apply_titlebar(self, dark: bool):
        winapi.set_dark_titlebar(int(self.winId()), dark)

    def closeEvent(self, e):
        if self.s.close_to_tray and not self.quitting:
            e.ignore()
            self.hide()
        else:
            e.accept()
