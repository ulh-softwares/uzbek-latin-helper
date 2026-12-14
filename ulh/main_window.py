import json
import time
import webbrowser

from PySide6.QtCore import Qt, QThread, Signal, QPoint
from PySide6.QtGui import QIcon, QGuiApplication
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QStackedWidget, QFileDialog, QMessageBox, QScrollArea, QFrame,
    QComboBox, QCheckBox, QRadioButton, QButtonGroup, QSystemTrayIcon, QMenu
)
import keyboard
import win32clipboard

from .assets_prep import ensure_assets
from .converter import convert_office_file
from .detector import LanguageDetector
from .i18n import tr
from .icons import render_tabler_icon
from .mascot_widget import MascotWidget
from .settings import AppSettings, HISTORY_FILE, save_settings, set_windows_autostart
from .translit import to_new_alphabet
from .ui_components import (
    CaretActionTooltip, FullTextModal, GradientClipboardSlider,
    LayoutToastOSD, PastePreviewDialog
)
from .win_hooks import BackgroundInputMonitor, transform_clipboard_rich_text


class ConvertWorker(QThread):
    finished_ok = Signal(str, str)
    failed = Signal(str)

    def __init__(self, path: str) -> None:
        super().__init__()
        self.path = path

    def run(self) -> None:
        try:
            orig, pdf = convert_office_file(self.path)
            self.finished_ok.emit(str(orig), str(pdf) if pdf else "")
        except Exception as e:
            self.failed.emit(str(e))


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.fav_ico, self.mascot_png, self.mascot_sleep = ensure_assets()
        self.setWindowIcon(QIcon(str(self.fav_ico)))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(620, 520)
        self._drag_pos: QPoint | None = None

        self.detector = LanguageDetector()
        self.history: list[str] = self._load_history()

        self.osd = LayoutToastOSD()
        self.caret_tip = CaretActionTooltip()
        self.monitor = BackgroundInputMonitor(self.detector, self)
        self.monitor.paste_mode = self.settings.paste_mode
        self.monitor.paste_popup_enabled = self.settings.paste_popup_enabled

        self._build_ui()
        self._connect_signals()
        self._setup_tray()
        self.apply_theme_and_lang()
        self.monitor.start()

    def _is_dark(self) -> bool:
        if self.settings.theme == "dark":
            return True
        if self.settings.theme == "light":
            return False
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return val == 0
        except Exception:
            return True

    def _build_ui(self) -> None:
        self.root_card = QFrame()
        self.root_card.setObjectName("RootCard")
        self.setCentralWidget(self.root_card)

        root_lay = QVBoxLayout(self.root_card)
        root_lay.setContentsMargins(18, 12, 18, 14)
        root_lay.setSpacing(10)

        top_bar = QHBoxLayout()
        self.lbl_title = QLabel()
        self.lbl_title.setObjectName("TopTitle")
        top_bar.addWidget(self.lbl_title)
        top_bar.addStretch()

        self.btn_theme = QPushButton()
        self.btn_theme.setFixedSize(30, 30)
        self.btn_theme.setObjectName("ThemeBtn")
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.clicked.connect(self._cycle_theme)

        self.btn_min = QPushButton()
        self.btn_min.setFixedSize(22, 22)
        self.btn_min.setObjectName("MacMinBtn")
        self.btn_min.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_min.clicked.connect(self.showMinimized)

        self.btn_close = QPushButton()
        self.btn_close.setFixedSize(22, 22)
        self.btn_close.setObjectName("MacCloseBtn")
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.clicked.connect(self.hide)

        top_bar.addWidget(self.btn_theme)
        top_bar.addSpacing(8)
        top_bar.addWidget(self.btn_min)
        top_bar.addWidget(self.btn_close)
        root_lay.addLayout(top_bar)

        nav = QHBoxLayout()
        self.btn_tab_home = QPushButton()
        self.btn_tab_clip = QPushButton()
        self.btn_tab_sett = QPushButton()
        for idx, b in enumerate((self.btn_tab_home, self.btn_tab_clip, self.btn_tab_sett)):
            b.setObjectName("NavBtn")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, i=idx: self._switch_tab(i))
            nav.addWidget(b)
        self.btn_tab_home.setChecked(True)
        nav.addStretch()
        root_lay.addLayout(nav)

        self.pages = QStackedWidget()
        root_lay.addWidget(self.pages, 1)

        p_home = QWidget()
        h_lay = QHBoxLayout(p_home)
        left = QVBoxLayout()
        left.addStretch()
        self.lbl_hero = QLabel("Uzbek Latin Helper ver. 2.0.1")
        self.lbl_hero.setObjectName("HeroTitle")
        self.lbl_status = QLabel()
        self.lbl_status.setObjectName("StatusGreen")
        self.btn_upload = QPushButton()
        self.btn_upload.setObjectName("PrimaryBtn")
        self.btn_upload.setMinimumHeight(42)
        self.btn_upload.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_upload.clicked.connect(self._upload_file)
        self.lbl_conv_hint = QLabel()
        self.lbl_conv_hint.setWordWrap(True)
        self.lbl_conv_hint.setObjectName("MutedText")

        left.addWidget(self.lbl_hero)
        left.addWidget(self.lbl_status)
        left.addSpacing(8)
        left.addWidget(self.btn_upload)
        left.addWidget(self.lbl_conv_hint)
        left.addStretch()

        self.mascot = MascotWidget(self.mascot_png, self.mascot_sleep)
        h_lay.addLayout(left, 1)
        h_lay.addWidget(self.mascot, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        self.pages.addWidget(p_home)

        p_clip = QWidget()
        c_lay = QVBoxLayout(p_clip)
        c_top = QHBoxLayout()
        c_top.addStretch()
        self.btn_clear_clip = QPushButton()
        self.btn_clear_clip.setObjectName("DangerOutlineBtn")
        self.btn_clear_clip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_clip.clicked.connect(self._clear_history)
        c_top.addWidget(self.btn_clear_clip)
        c_lay.addLayout(c_top)

        self.clip_scroll = QScrollArea()
        self.clip_scroll.setWidgetResizable(True)
        self.clip_container = QWidget()
        self.clip_list_lay = QVBoxLayout(self.clip_container)
        self.clip_list_lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.clip_scroll.setWidget(self.clip_container)
        c_lay.addWidget(self.clip_scroll)
        self.pages.addWidget(p_clip)

        p_sett = QWidget()
        s_scroll = QScrollArea()
        s_scroll.setWidgetResizable(True)
        s_inner = QWidget()
        s_lay = QVBoxLayout(s_inner)
        s_lay.setSpacing(12)

        self.lbl_lang = QLabel()
        self.combo_lang = QComboBox()
        self.combo_lang.addItem("O‘zbekça (Yangi lotin)", "uz")
        self.combo_lang.addItem("Русский", "ru")
        self.combo_lang.addItem("English", "en")
        self.combo_lang.setCurrentIndex(max(0, self.combo_lang.findData(self.settings.language)))
        self.combo_lang.currentIndexChanged.connect(self._on_settings_changed)

        self.lbl_paste_mode = QLabel()
        self.rb_dialog = QRadioButton()
        self.rb_auto = QRadioButton()
        self.bg_paste = QButtonGroup(self)
        self.bg_paste.addButton(self.rb_dialog)
        self.bg_paste.addButton(self.rb_auto)
        (self.rb_auto if self.settings.paste_mode == "auto" else self.rb_dialog).setChecked(True)
        self.rb_dialog.toggled.connect(self._on_settings_changed)

        self.chk_paste_enable = QCheckBox()
        self.chk_paste_enable.setChecked(self.settings.paste_popup_enabled)
        self.chk_paste_enable.toggled.connect(self._on_settings_changed)

        self.chk_autostart = QCheckBox()
        self.chk_autostart.setChecked(self.settings.autostart)
        self.chk_autostart.toggled.connect(self._on_settings_changed)

        self.lbl_limit = QLabel()
        self.slider_limit = GradientClipboardSlider()
        self.slider_limit.setValue(self.settings.clipboard_limit)
        self.lbl_limit_val = QLabel(str(self.settings.clipboard_limit))
        self.slider_limit.valueChanged.connect(self._on_slider_moved)

        s_lay.addWidget(self.lbl_lang)
        s_lay.addWidget(self.combo_lang)
        s_lay.addWidget(self.lbl_paste_mode)
        s_lay.addWidget(self.rb_dialog)
        s_lay.addWidget(self.rb_auto)
        s_lay.addWidget(self.chk_paste_enable)
        s_lay.addWidget(self.chk_autostart)

        lim_row = QHBoxLayout()
        lim_row.addWidget(self.lbl_limit)
        lim_row.addStretch()
        lim_row.addWidget(self.lbl_limit_val)
        s_lay.addLayout(lim_row)
        s_lay.addWidget(self.slider_limit)
        s_lay.addStretch()

        s_scroll.setWidget(s_inner)
        p_sett_lay = QVBoxLayout(p_sett)
        p_sett_lay.addWidget(s_scroll)
        self.pages.addWidget(p_sett)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("FooterLine")
        root_lay.addWidget(sep)

        footer = QHBoxLayout()
        auth_col = QVBoxLayout()
        self.lbl_author = QLabel("Zafar Vakhobov ✔")
        self.lbl_author.setObjectName("AuthorName")
        self.lbl_dev = QLabel()
        self.lbl_dev.setObjectName("MutedText")
        auth_col.addWidget(self.lbl_author)
        auth_col.addWidget(self.lbl_dev)
        footer.addLayout(auth_col)
        footer.addStretch()

        self.btn_web = QPushButton()
        self.btn_tg = QPushButton()
        self.btn_ig = QPushButton()
        for b, url in (
            (self.btn_web, "https://ulh-online.uz/"),
            (self.btn_tg, "https://t.me/ulh_releases"),
            (self.btn_ig, "https://instagram.com/lanigiromusic"),
        ):
            b.setObjectName("FooterBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, u=url: webbrowser.open(u))
            footer.addWidget(b)

        root_lay.addLayout(footer)

    def _connect_signals(self) -> None:
        self.monitor.layout_changed.connect(self._on_layout_changed)
        self.monitor.letter_tooltip_requested.connect(
            lambda n, o, x, y: self.caret_tip.show_letter_revert(n, o, x, y, self._is_dark())
        )
        self.monitor.selection_tooltip_requested.connect(
            lambda x, y: self.caret_tip.show_selection_actions(self.settings.language, x, y, self._is_dark())
        )
        self.monitor.paste_preview_requested.connect(self._open_paste_preview)
        self.monitor.text_converted_for_history.connect(self._add_history)

        self.caret_tip.revert_letter_clicked.connect(self.monitor.replace_before_caret)
        self.caret_tip.convert_selection_clicked.connect(self._convert_active_selection)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(QIcon(str(self.fav_ico)), self)
        self.tray_menu = QMenu()
        self.act_open = self.tray_menu.addAction("Open", self.showNormal)
        self.act_exit = self.tray_menu.addAction("Exit", self._quit_app)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(lambda r: self.showNormal() if r == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray.show()

    def _quit_app(self) -> None:
        self.monitor.stop()
        QGuiApplication.quit()

    def _on_layout_changed(self, label: str, is_cyr: bool) -> None:
        self.mascot.set_sleeping(is_cyr)
        self.osd.show_layout(label, self._is_dark())

    def _convert_active_selection(self, to_new: bool) -> None:
        self.monitor.suppress_hook = True
        try:
            keyboard.send("ctrl+c")
            time.sleep(0.08)
            converted = transform_clipboard_rich_text(to_new, self.detector)
            if converted and to_new:
                self._add_history(converted)
            keyboard.send("ctrl+v")
        finally:
            self.monitor.suppress_hook = False

    def _open_paste_preview(self, raw_text: str) -> None:
        conv = to_new_alphabet(raw_text, self.detector, skip_foreign=True)
        dlg = PastePreviewDialog(self.settings.language, raw_text, conv, self._is_dark(), self)
        if dlg.exec():
            if dlg.choice == "apply":
                edited = dlg.res_edit.text()
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, edited)
                finally:
                    win32clipboard.CloseClipboard()
                self._add_history(edited)
                self.monitor._send_raw_paste()
            elif dlg.choice == "raw":
                self.monitor._send_raw_paste()

    def _switch_tab(self, idx: int) -> None:
        self.pages.setCurrentIndex(idx)
        for i, b in enumerate((self.btn_tab_home, self.btn_tab_clip, self.btn_tab_sett)):
            b.setChecked(i == idx)
        if idx == 1:
            self._rebuild_history_ui()

    def _cycle_theme(self) -> None:
        order = ["light", "dark", "system"]
        nxt = order[(order.index(self.settings.theme) + 1) % len(order)]
        self.settings.theme = nxt
        save_settings(self.settings)
        self.apply_theme_and_lang()

    def _on_slider_moved(self, val: int) -> None:
        self.lbl_limit_val.setText(str(val))
        self.settings.clipboard_limit = val
        self.history = self.history[:val]
        self._save_history()
        save_settings(self.settings)

    def _on_settings_changed(self) -> None:
        self.settings.language = self.combo_lang.currentData()
        self.settings.paste_mode = "auto" if self.rb_auto.isChecked() else "dialog"
        self.settings.paste_popup_enabled = self.chk_paste_enable.isChecked()
        self.settings.autostart = self.chk_autostart.isChecked()
        self.monitor.paste_mode = self.settings.paste_mode
        self.monitor.paste_popup_enabled = self.settings.paste_popup_enabled
        set_windows_autostart(self.settings.autostart)
        save_settings(self.settings)
        self.apply_theme_and_lang()

    def _upload_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select file", "", "Office & Text (*.docx *.xlsx *.pptx *.txt)"
        )
        if not path:
            return
        self.btn_upload.setEnabled(False)
        self.btn_upload.setText(tr(self.settings.language, "converting"))
        self.worker = ConvertWorker(path)
        self.worker.finished_ok.connect(self._on_convert_ok)
        self.worker.failed.connect(self._on_convert_err)
        self.worker.start()

    def _on_convert_ok(self, orig: str, pdf: str) -> None:
        self.btn_upload.setEnabled(True)
        self.apply_theme_and_lang()
        lang = self.settings.language
        msg = tr(lang, "convert_done", orig=orig, pdf=pdf) if pdf else tr(lang, "convert_done_nopdf", orig=orig)
        QMessageBox.information(self, "Uzbek Latin Helper", msg)

    def _on_convert_err(self, err: str) -> None:
        self.btn_upload.setEnabled(True)
        self.apply_theme_and_lang()
        QMessageBox.warning(self, "Error", err)

    def _load_history(self) -> list[str]:
        if HISTORY_FILE.exists():
            try:
                return json.loads(HISTORY_FILE.read_text("utf-8"))[: self.settings.clipboard_limit]
            except Exception:
                pass
        return []

    def _save_history(self) -> None:
        HISTORY_FILE.write_text(json.dumps(self.history, ensure_ascii=False, indent=2), "utf-8")

    def _add_history(self, text: str) -> None:
        if not text.strip():
            return
        if text in self.history:
            self.history.remove(text)
        self.history.insert(0, text)
        self.history = self.history[: self.settings.clipboard_limit]
        self._save_history()
        if self.pages.currentIndex() == 1:
            self._rebuild_history_ui()

    def _clear_history(self) -> None:
        self.history.clear()
        self._save_history()
        self._rebuild_history_ui()

    def _delete_history_item(self, idx: int) -> None:
        if 0 <= idx < len(self.history):
            self.history.pop(idx)
            self._save_history()
            self._rebuild_history_ui()

    def _rebuild_history_ui(self) -> None:
        while self.clip_list_lay.count():
            item = self.clip_list_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        lang = self.settings.language
        dark = self._is_dark()
        fg = "#e2e8f0" if dark else "#1e293b"

        if not self.history:
            empty = QLabel(tr(lang, "clipboard_empty"))
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color:#8b949e; padding:30px;")
            self.clip_list_lay.addWidget(empty)
            return

        for idx, text in enumerate(self.history):
            card = QFrame()
            card.setObjectName("ClipCard")
            row = QHBoxLayout(card)
            lines = text.splitlines()
            preview = "\n".join(lines[:3])
            is_long = len(lines) > 3 or len(text) > 170
            if is_long and len(preview) > 170:
                preview = preview[:167] + "..."

            lbl = QLabel(preview)
            lbl.setWordWrap(True)
            row.addWidget(lbl, 1)

            if is_long:
                btn_full = QPushButton(tr(lang, "full_text"))
                btn_full.setObjectName("SmallBtn")
                btn_full.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_full.clicked.connect(lambda _, t=text: FullTextModal(lang, t, dark, self).exec())
                row.addWidget(btn_full)

            btn_cp = QPushButton()
            btn_cp.setIcon(render_tabler_icon("copy", fg, 16))
            btn_cp.setObjectName("IconOnlyBtn")
            btn_cp.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_cp.clicked.connect(lambda _, t=text: QGuiApplication.clipboard().setText(t))

            btn_del = QPushButton()
            btn_del.setIcon(render_tabler_icon("trash", "#ef4444", 16))
            btn_del.setObjectName("IconOnlyBtn")
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.clicked.connect(lambda _, i=idx: self._delete_history_item(i))

            row.addWidget(btn_cp)
            row.addWidget(btn_del)
            self.clip_list_lay.addWidget(card)

    def apply_theme_and_lang(self) -> None:
        lang = self.settings.language
        dark = self._is_dark()
        fg = "#f8fafc" if dark else "#0f172a"
        muted = "#94a3b8" if dark else "#64748b"
        bg = "#16181f" if dark else "#f8fafc"
        card = "#1f222c" if dark else "#ffffff"
        brd = "#2c3140" if dark else "#e2e8f0"
        scroll_thumb = "#3a4052" if dark else "#cbd5e1"

        self.mascot.dark_theme = dark
        self.slider_limit.dark = dark
        self.slider_limit.update()

        self.lbl_title.setText(tr(lang, "app_title"))
        self.lbl_hero.setText(tr(lang, "app_title"))
        self.lbl_status.setText(tr(lang, "status_ready"))
        self.btn_upload.setText(f"  {tr(lang, 'upload_file')}")
        self.btn_upload.setIcon(render_tabler_icon("upload", "#ffffff", 18))
        self.lbl_conv_hint.setText(tr(lang, "converter_hint"))

        self.btn_tab_home.setText(tr(lang, "tab_home"))
        self.btn_tab_clip.setText(tr(lang, "tab_clipboard"))
        self.btn_tab_sett.setText(tr(lang, "tab_settings"))
        self.btn_clear_clip.setText(tr(lang, "clear_all"))

        self.lbl_lang.setText(tr(lang, "settings_language"))
        self.lbl_paste_mode.setText(tr(lang, "settings_paste_mode"))
        self.rb_dialog.setText(tr(lang, "paste_mode_dialog"))
        self.rb_auto.setText(tr(lang, "paste_mode_auto"))
        self.chk_paste_enable.setText(tr(lang, "settings_paste_enable"))
        self.chk_autostart.setText(tr(lang, "settings_autostart"))
        self.lbl_limit.setText(tr(lang, "settings_clip_limit"))

        self.lbl_dev.setText(tr(lang, "developer"))
        self.btn_web.setText(f" {tr(lang, 'website')}")
        self.btn_tg.setText(f" {tr(lang, 'telegram')}")
        self.btn_ig.setText(f" {tr(lang, 'instagram')}")
        self.btn_web.setIcon(render_tabler_icon("world", "#ffffff", 16))
        self.btn_tg.setIcon(render_tabler_icon("telegram", "#ffffff", 16))
        self.btn_ig.setIcon(render_tabler_icon("instagram", "#ffffff", 16))

        self.act_open.setText(tr(lang, "tray_open"))
        self.act_exit.setText(tr(lang, "tray_exit"))

        theme_icon = {"light": "sun", "dark": "moon", "system": "windows"}[self.settings.theme]
        self.btn_theme.setIcon(render_tabler_icon(theme_icon, fg, 17))
        self.btn_theme.setToolTip(tr(lang, f"theme_{self.settings.theme}"))
        self.btn_min.setIcon(render_tabler_icon("minus", "#1f2937", 12, 2.5))
        self.btn_close.setIcon(render_tabler_icon("x", "#1f2937", 12, 2.5))

        self.setStyleSheet(f"""
            QFrame#RootCard {{ background:{bg}; border:1px solid {brd}; border-radius:18px; color:{fg}; font-family:'Segoe UI'; }}
            QLabel {{ color:{fg}; }}
            QLabel#TopTitle {{ font:600 10.5pt 'Segoe UI'; }}
            QLabel#HeroTitle {{ font:700 17pt 'Segoe UI'; }}
            QLabel#StatusGreen {{ color:#10b981; font:600 10pt 'Segoe UI'; }}
            QLabel#MutedText {{ color:{muted}; font:9pt 'Segoe UI'; }}
            QLabel#AuthorName {{ color:#2e7fff; font:700 10.5pt 'Segoe UI'; }}
            QFrame#FooterLine {{ background:{brd}; max-height:1px; border:none; }}

            QPushButton#MacMinBtn {{ background:#febc2e; border-radius:11px; border:none; }}
            QPushButton#MacMinBtn:hover {{ background:#f59e0b; }}
            QPushButton#MacCloseBtn {{ background:#ff5f57; border-radius:11px; border:none; }}
            QPushButton#MacCloseBtn:hover {{ background:#ef4444; }}
            QPushButton#ThemeBtn {{ background:{card}; border:1px solid {brd}; border-radius:15px; }}
            QPushButton#ThemeBtn:hover {{ border-color:#774aff; }}

            QPushButton#NavBtn {{ background:transparent; color:{muted}; border:none; border-radius:9px; padding:6px 14px; font:600 9.5pt 'Segoe UI'; }}
            QPushButton#NavBtn:hover {{ background:{card}; color:{fg}; }}
            QPushButton#NavBtn:checked {{ background:#774aff; color:#ffffff; }}

            QPushButton#PrimaryBtn {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #2e7fff, stop:1 #774aff); color:#ffffff; border:none; border-radius:21px; padding:0 24px; font:600 10.5pt 'Segoe UI'; }}
            QPushButton#PrimaryBtn:hover {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #1d6ef2, stop:1 #be15ff); }}

            QPushButton#FooterBtn {{ background:#2e7fff; color:#ffffff; border:none; border-radius:14px; padding:7px 14px; font:600 9pt 'Segoe UI'; }}
            QPushButton#FooterBtn:hover {{ background:#774aff; }}

            QPushButton#DangerOutlineBtn {{ background:transparent; color:#ef4444; border:1px solid #ef4444; border-radius:8px; padding:5px 12px; font:600 9pt 'Segoe UI'; }}
            QPushButton#DangerOutlineBtn:hover {{ background:#ef4444; color:#ffffff; }}

            QFrame#ClipCard {{ background:{card}; border:1px solid {brd}; border-radius:12px; padding:8px; }}
            QPushButton#SmallBtn {{ background:#774aff; color:#ffffff; border:none; border-radius:7px; padding:5px 10px; font:600 8.5pt 'Segoe UI'; }}
            QPushButton#SmallBtn:hover {{ background:#be15ff; }}
            QPushButton#IconOnlyBtn {{ background:transparent; border:none; border-radius:6px; padding:5px; }}
            QPushButton#IconOnlyBtn:hover {{ background:{brd}; }}

            QComboBox {{ background:{card}; color:{fg}; border:1px solid {brd}; border-radius:10px; padding:7px 12px; font:9.5pt 'Segoe UI'; }}
            QComboBox:hover {{ border-color:#774aff; }}
            QComboBox QAbstractItemView {{ background:{card}; color:{fg}; border:1px solid {brd}; selection-background-color:#774aff; border-radius:8px; }}
            QCheckBox, QRadioButton {{ color:{fg}; font:9.5pt 'Segoe UI'; spacing:8px; }}

            QScrollArea {{ border:none; background:transparent; }}
            QScrollBar:vertical {{ background:transparent; width:6px; margin:2px 0; }}
            QScrollBar::handle:vertical {{ background:{scroll_thumb}; border-radius:3px; min-height:24px; }}
            QScrollBar::handle:vertical:hover {{ background:#774aff; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0px; width:0px; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:none; }}
        """)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 50:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
