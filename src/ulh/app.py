"""Application wiring: tray, single instance, hooks <-> UI controller."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QMimeData, QObject, QTimer, Qt
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import APP_NAME, winapi
from .engine import Options, analyze
from .hooks import HookBridge, InputHooks
from .i18n import set_language, tr
from .settings import History, Settings, data_dir
from .ui import theme
from .ui.main_window import MainWindow
from .ui.paste_dialog import PasteDialog
from .ui.typing_tip import TypingTip

from pathlib import Path

ASSETS = Path(__file__).with_name("assets")
SERVER_NAME = "UzbekLatinHelper.single-instance"


class Controller(QObject):
    def __init__(self, app: QApplication, s: Settings, h: History):
        super().__init__()
        self.app, self.s, self.h = app, s, h
        self.icon = QIcon(str(ASSETS / "icon.png"))
        self.win = MainWindow(s, h, self.icon)
        self.tip = TypingTip()
        self.bridge = HookBridge()
        self.hooks = InputHooks(s, self.bridge)
        self.mode = "dark"

        self.bridge.paste_requested.connect(self.on_paste)
        self.bridge.tip_requested.connect(self.on_tip)
        self.bridge.tip_hide.connect(self.tip.hide)
        self.tip.revert_clicked.connect(self.hooks.revert_last)
        s.on_change(self.on_setting)
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda *_: self.apply_theme())
        self.apply_theme()
        self.win.home.mascot.set_animated(s.mascot_anim)
        self.win.home.set_status(s.enabled)
        self.build_tray()

    # ---------------------------------------------------------------- theme / settings
    def apply_theme(self):
        self.mode = theme.resolve(self.s.theme)
        self.app.setStyleSheet(theme.stylesheet(self.mode))
        self.win.home.mascot.set_dark(self.mode == "dark")
        self.tip.apply_theme(self.mode)
        self.win.apply_titlebar(self.mode == "dark")

    def on_setting(self, key, value):
        if key == "theme":
            self.apply_theme()
        elif key == "mascot_anim":
            self.win.home.mascot.set_animated(bool(value))
        elif key == "enabled":
            self.win.home.set_status(bool(value))
            self.act_enabled.setChecked(bool(value))
        elif key == "typing_enabled":
            self.act_typing.setChecked(bool(value))
        elif key == "history_limit":
            self.win.hist.refresh()

    def build_tray(self):
        self.tray = QSystemTrayIcon(self.icon, self)
        m = QMenu()
        a = m.addAction(tr("tray_show"))
        a.triggered.connect(self.show_window)
        m.addSeparator()
        self.act_enabled = QAction(tr("tray_enabled"), m, checkable=True, checked=self.s.enabled)
        self.act_enabled.toggled.connect(lambda v: self.s.set("enabled", v))
        self.act_typing = QAction(tr("tray_typing"), m, checkable=True, checked=self.s.typing_enabled)
        self.act_typing.toggled.connect(lambda v: self.s.set("typing_enabled", v))
        m.addAction(self.act_enabled)
        m.addAction(self.act_typing)
        m.addSeparator()
        q = m.addAction(tr("tray_quit"))
        q.triggered.connect(self.quit)
        self.tray.setContextMenu(m)
        self.tray.setToolTip(APP_NAME)
        self.tray.activated.connect(lambda r: self.show_window() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()
        self._menu = m

    def show_window(self):
        self.win.showNormal()
        self.win.raise_()
        self.win.activateWindow()

    def quit(self):
        self.win.quitting = True
        self.hooks.stop()
        self.tray.hide()
        self.s.save()
        self.app.quit()

    # ---------------------------------------------------------------- tooltip
    def on_tip(self, x, y, h, new, old):
        self.tip.seconds = float(self.s.tip_seconds)
        self.tip.show_for(x, y, h, new, old)
        self.hooks.tip_rect = self.tip.physical_rect()

    # ---------------------------------------------------------------- paste
    def on_paste(self, text: str):
        a = analyze(text, opts=Options(pairs=self.s.pairs()))
        if not a.edits:
            self._inject_plain()
            return
        if self.s.paste_mode == "auto" and a.confident:
            self._paste_text(a.converted)
            return
        prev = winapi.foreground_hwnd()
        dlg = PasteDialog(a, self.mode == "dark")
        dlg.setWindowIcon(self.icon)
        winapi.set_dark_titlebar(int(dlg.winId()), self.mode == "dark")
        dlg.exec()
        winapi.set_foreground(prev)
        if dlg.choice == PasteDialog.PASTE:
            if dlg.auto_next:
                self.s.set("paste_mode", "auto")
            QTimer.singleShot(180, lambda: self._paste_text(dlg.result_text()))
        elif dlg.choice == PasteDialog.PLAIN:
            QTimer.singleShot(180, self._inject_plain)
        else:
            self.hooks.paste_done()

    def _inject_plain(self):
        QTimer.singleShot(15, winapi.send_ctrl_v)
        QTimer.singleShot(150, self.hooks.paste_done)

    def _paste_text(self, text: str):
        self.h.add(text)
        self.win.hist.refresh()
        cb = QGuiApplication.clipboard()
        backup = QMimeData()
        old = cb.mimeData()
        if old is not None:
            for fmt in old.formats():
                backup.setData(fmt, old.data(fmt))
        cb.setText(text)
        QTimer.singleShot(90, winapi.send_ctrl_v)
        QTimer.singleShot(1000, lambda: (cb.setMimeData(backup), self.hooks.paste_done()))


def _already_running() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return True
    return False


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    logging.basicConfig(filename=str(data_dir() / "ulh.log"), level=logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UzbekLatinHelper.App")
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    if _already_running():
        return 0
    s = Settings()
    set_language(s.language)
    h = History(s)
    c = Controller(app, s, h)

    server = QLocalServer()
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), c.show_window()))

    c.hooks.start()
    if not ("--autostart" in argv and s.start_hidden):
        c.show_window()
    return app.exec()
