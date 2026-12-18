"""Home / Text / Clipboard / Settings pages."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QRadioButton, QScrollArea, QSpinBox, QDoubleSpinBox, QVBoxLayout, QWidget)

from .. import AUTHOR, LINK_INSTAGRAM, LINK_TELEGRAM, LINK_WEBSITE, __version__, office, winapi
from ..engine import LANG_NAMES, Options, analyze
from ..i18n import lang, tr
from ..settings import HISTORY_MAX, HISTORY_MIN
from .mascot import MascotWidget


def card() -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    return f


# ------------------------------------------------------------------ file conversion worker
class ConvertWorker(QThread):
    progress = Signal(int)
    done = Signal(object)          # ConvertResult
    failed = Signal(str)
    not_uzbek = Signal(str)        # detected language

    def __init__(self, path, settings, force):
        super().__init__()
        self.path, self.s, self.force = Path(path), settings, force

    def run(self):
        s = self.s
        out_dir = Path(s.out_dir) if (s.out_mode == "custom" and s.out_dir) else None
        try:
            r = office.convert_file(self.path, out_dir, s.out_suffix, s.out_original, s.out_pdf,
                                    Options(pairs=s.pairs()), self.force, lambda p, _n: self.progress.emit(p))
            self.done.emit(r)
        except office.NotUzbekError as e:
            self.not_uzbek.emit(e.lang)
        except Exception as e:                       # noqa: BLE001 - shown to the user
            self.failed.emit(str(e))


# ------------------------------------------------------------------ home
class HomePage(QWidget):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setAcceptDrops(True)
        self.queue: list = []
        self.worker = None
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 8, 8, 0)
        left = QVBoxLayout()
        left.setSpacing(10)
        self.title = QLabel(f"Uzbek Latin Helper v.{__version__}")
        self.title.setObjectName("title")
        self.status = QLabel(tr("ready"))
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        left.addSpacing(6)
        left.addWidget(self.title)
        left.addWidget(self.status)
        self.btn = QPushButton(tr("upload"))
        self.btn.setObjectName("primary")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(self.pick)
        row = QHBoxLayout()
        row.addWidget(self.btn)
        row.addStretch()
        left.addLayout(row)
        cap = QLabel(tr("converter"))
        cap.setObjectName("muted")
        left.addWidget(cap)
        opts = QHBoxLayout()
        self.c_orig = QCheckBox(tr("out_original"))
        self.c_pdf = QCheckBox(tr("out_pdf"))
        self.c_orig.setChecked(self.s.out_original)
        self.c_pdf.setChecked(self.s.out_pdf)
        self.c_orig.toggled.connect(lambda v: self.s.set("out_original", v))
        self.c_pdf.toggled.connect(lambda v: self.s.set("out_pdf", v))
        opts.addWidget(self.c_orig)
        opts.addWidget(self.c_pdf)
        opts.addStretch()
        left.addLayout(opts)
        hint = QLabel(tr("drop_hint"))
        hint.setObjectName("muted")
        left.addWidget(hint)
        self.jobs = QListWidget()
        self.jobs.setMaximumHeight(110)
        self.jobs.hide()
        self.jobs.itemDoubleClicked.connect(self._open_item)
        left.addWidget(self.jobs)
        left.addStretch()
        root.addLayout(left, 3)
        self.mascot = MascotWidget()
        mv = QVBoxLayout()
        mv.addStretch()
        mv.addWidget(self.mascot, 0, Qt.AlignRight | Qt.AlignBottom)
        root.addLayout(mv, 2)

    def set_status(self, enabled: bool):
        self.status.setText(tr("ready") if enabled else tr("paused"))

    # --- drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("pick_files"), "", tr("files_filter"))
        self.add_files(files)

    def add_files(self, files):
        for f in files:
            if Path(f).suffix.lower() not in office.SUPPORTED_EXT:
                continue
            it = QListWidgetItem(f"{Path(f).name} — {tr('job_wait')}")
            it.setData(Qt.UserRole, f)
            self.jobs.addItem(it)
            self.queue.append((f, it, False))
        if self.queue:
            self.jobs.show()
        self._next()

    def _next(self):
        if self.worker or not self.queue:
            return
        path, item, force = self.queue.pop(0)
        item.setText(f"{Path(path).name} — {tr('job_run')}")
        self.worker = ConvertWorker(path, self.s, force)
        self.worker.not_uzbek.connect(lambda l: self._ask_force(path, item, l))
        self.worker.done.connect(lambda r: self._finish(item, r))
        self.worker.failed.connect(lambda m: self._fail(item, path, m))
        self.worker.finished.connect(self._worker_end)
        self.worker.start()

    def _worker_end(self):
        self.worker = None
        self._next()

    def _ask_force(self, path, item, l):
        name = LANG_NAMES[lang()].get(l, l)
        a = QMessageBox.question(self, tr("not_uz_title"), tr("not_uz_text", f=Path(path).name, l=name))
        if a == QMessageBox.Yes:
            self.queue.insert(0, (path, item, True))
        else:
            item.setText(f"{Path(path).name} — {tr('job_fail')}")

    def _finish(self, item, r):
        item.setText(f"✔ {Path(r.source).name} — {tr('job_done')}, {tr('job_changes', n=r.stats.edits)}")
        target = r.output or r.pdf
        item.setData(Qt.UserRole, str(target) if target else str(r.source))
        if "pdf_failed" in r.warnings:
            QMessageBox.information(self, "PDF", tr("pdf_failed"))

    def _fail(self, item, path, msg):
        item.setText(f"✖ {Path(path).name} — {tr('job_fail')}")
        QMessageBox.warning(self, tr("job_fail"), msg)

    def _open_item(self, item):
        p = item.data(Qt.UserRole)
        if p and Path(p).exists():
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(Path(p))])
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).parent)))


# ------------------------------------------------------------------ text converter
class TextPage(QWidget):
    def __init__(self, settings, history, parent=None):
        super().__init__(parent)
        self.s, self.h = settings, history
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 8)
        lay.addWidget(QLabel(f"<b>{tr('tx_in')}</b>"))
        self.src = QPlainTextEdit()
        self.src.textChanged.connect(self.update_result)
        lay.addWidget(self.src, 1)
        top = QHBoxLayout()
        top.addWidget(QLabel(f"<b>{tr('tx_out')}</b>"))
        self.lang_lbl = QLabel()
        self.lang_lbl.setObjectName("muted")
        top.addStretch()
        top.addWidget(self.lang_lbl)
        lay.addLayout(top)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        lay.addWidget(self.out, 1)
        row = QHBoxLayout()
        self.force = QCheckBox(tr("tx_force"))
        self.force.toggled.connect(self.update_result)
        b1 = QPushButton(tr("tx_paste"))
        b2 = QPushButton(tr("tx_copy"))
        b1.clicked.connect(lambda: self.src.setPlainText(QGuiApplication.clipboard().text()))
        b2.clicked.connect(self.copy)
        row.addWidget(self.force)
        row.addStretch()
        row.addWidget(b1)
        row.addWidget(b2)
        lay.addLayout(row)

    def update_result(self):
        t = self.src.toPlainText()
        a = analyze(t, force=self.force.isChecked(), opts=Options(pairs=self.s.pairs()))
        self.out.setPlainText(a.converted if a.edits else t)
        self.lang_lbl.setText(tr("tx_lang", l=LANG_NAMES[lang()].get(a.lang, a.lang)) if t.strip() else "")

    def copy(self):
        txt = self.out.toPlainText()
        if txt:
            QGuiApplication.clipboard().setText(txt)
            self.h.add(txt)


# ------------------------------------------------------------------ history
class HistoryPage(QWidget):
    def __init__(self, settings, history, parent=None):
        super().__init__(parent)
        self.s, self.h = settings, history
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 8)
        self.info = QLabel()
        self.info.setObjectName("muted")
        lay.addWidget(self.info)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _i: self.copy())
        lay.addWidget(self.list, 1)
        self.empty = QLabel(tr("hs_empty"))
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.empty)
        row = QHBoxLayout()
        self.b_copy, self.b_del, self.b_clear = QPushButton(tr("hs_copy")), QPushButton(tr("hs_del")), QPushButton(tr("hs_clear"))
        self.b_copy.clicked.connect(self.copy)
        self.b_del.clicked.connect(self.delete)
        self.b_clear.clicked.connect(self.clear)
        row.addWidget(self.b_copy)
        row.addWidget(self.b_del)
        row.addStretch()
        row.addWidget(self.b_clear)
        lay.addLayout(row)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for it in self.h.items:
            one = " ".join(it["text"].split())
            li = QListWidgetItem(f"{it['t'].replace('T', '  ')[:17]}\n{one[:140]}{'…' if len(one) > 140 else ''}")
            li.setToolTip(it["text"][:1500])
            self.list.addItem(li)
        self.empty.setVisible(not self.h.items)
        self.list.setVisible(bool(self.h.items))
        self.info.setText(tr("hs_info", n=len(self.h.items), m=self.s.history_limit))

    def copy(self):
        r = self.list.currentRow()
        if 0 <= r < len(self.h.items):
            QGuiApplication.clipboard().setText(self.h.items[r]["text"])
            self.info.setText(tr("copied"))

    def delete(self):
        r = self.list.currentRow()
        if r >= 0:
            self.h.remove(r)
            self.refresh()

    def clear(self):
        self.h.clear()
        self.refresh()


# ------------------------------------------------------------------ settings
class SettingsPage(QWidget):
    def __init__(self, settings, history, parent=None):
        super().__init__(parent)
        self.s, self.h = settings, history
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 0, 8, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(8, 4, 12, 12)
        col.setSpacing(12)
        sc.setWidget(body)
        outer.addWidget(sc)

        def group(title):
            c = card()
            v = QVBoxLayout(c)
            v.setContentsMargins(16, 12, 16, 14)
            v.setSpacing(9)
            h = QLabel(title)
            h.setObjectName("h2")
            v.addWidget(h)
            col.addWidget(c)
            return v

        def check(v, label, key, extra=None):
            cb = QCheckBox(label)
            cb.setChecked(bool(self.s.get(key)))
            cb.toggled.connect(lambda x, k=key: (self.s.set(k, x), extra(x) if extra else None))
            v.addWidget(cb)
            return cb

        def combo(v, label, key, options):
            r = QHBoxLayout()
            r.addWidget(QLabel(label))
            r.addStretch()
            cb = QComboBox()
            for text, val in options:
                cb.addItem(text, val)
            cb.setCurrentIndex(max(0, cb.findData(self.s.get(key))))
            cb.currentIndexChanged.connect(lambda _i, k=key, c=cb: self.s.set(k, c.currentData()))
            r.addWidget(cb)
            v.addLayout(r)
            return cb

        g = group(tr("st_general"))
        combo(g, tr("st_theme"), "theme", [(tr("th_system"), "system"), (tr("th_light"), "light"), (tr("th_dark"), "dark")])
        combo(g, tr("st_lang"), "language", [("Русский", "ru"), ("English", "en")])
        cb = QCheckBox(tr("st_autostart"))
        cb.setChecked(winapi.get_autostart() or self.s.autostart)
        cb.toggled.connect(self._autostart)
        g.addWidget(cb)
        check(g, tr("st_tray"), "close_to_tray")
        check(g, tr("st_anim"), "mascot_anim")

        g = group(tr("st_paste"))
        combo(g, tr("st_pmode"), "paste_mode", [(tr("pm_ask"), "ask"), (tr("pm_auto"), "auto"), (tr("pm_off"), "off")])
        combo(g, tr("st_playout"), "paste_layout", [(tr("pl_latin"), "latin"), (tr("pl_any"), "any")])

        g = group(tr("st_typing"))
        check(g, tr("st_typing_on"), "typing_enabled")
        check(g, tr("st_tip"), "tip_enabled")
        r = QHBoxLayout()
        r.addWidget(QLabel(tr("st_tip_sec")))
        r.addStretch()
        sp = QDoubleSpinBox()
        sp.setRange(1.0, 15.0)
        sp.setSingleStep(0.5)
        sp.setValue(self.s.tip_seconds)
        sp.valueChanged.connect(lambda v: self.s.set("tip_seconds", float(v)))
        r.addWidget(sp)
        g.addLayout(r)
        check(g, tr("st_restore"), "restore_foreign")
        g.addWidget(QLabel(tr("st_pairs")))
        pr = QHBoxLayout()
        for label, key in (("Sh → Ş", "pair_sh"), ("Ch → Ç", "pair_ch"), ("G' → Ğ", "pair_g"), ("O' → Ö", "pair_o")):
            c = QCheckBox(label)
            c.setChecked(bool(self.s.get(key)))
            c.toggled.connect(lambda x, k=key: self.s.set(k, x))
            pr.addWidget(c)
        pr.addStretch()
        g.addLayout(pr)

        g = group(tr("st_history"))
        r = QHBoxLayout()
        r.addWidget(QLabel(tr("st_hlimit")))
        r.addStretch()
        self.sp_h = QSpinBox()
        self.sp_h.setRange(HISTORY_MIN, HISTORY_MAX)
        self.sp_h.setValue(self.s.history_limit)
        self.sp_h.valueChanged.connect(self._limit)
        r.addWidget(self.sp_h)
        g.addLayout(r)
        check(g, tr("st_hpersist"), "history_persist", lambda _x: self.h._save())

        g = group(tr("st_files"))
        combo(g, tr("st_outmode"), "out_mode", [(tr("om_same"), "same"), (tr("om_custom"), "custom")])
        r = QHBoxLayout()
        self.dir_edit = QLineEdit(self.s.out_dir)
        self.dir_edit.setReadOnly(True)
        b = QPushButton(tr("st_choose"))
        b.clicked.connect(self._choose_dir)
        r.addWidget(self.dir_edit, 1)
        r.addWidget(b)
        g.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel(tr("st_suffix")))
        r.addStretch()
        le = QLineEdit(self.s.out_suffix)
        le.setMaximumWidth(120)
        le.textChanged.connect(lambda t: self.s.set("out_suffix", t))
        r.addWidget(le)
        g.addLayout(r)
        col.addStretch()

    def _autostart(self, on):
        self.s.set("autostart", on)
        try:
            winapi.set_autostart(on)
        except OSError:
            pass

    def _limit(self, v):
        self.s.set("history_limit", v)
        self.h.trim()

    def _choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, tr("st_outmode"), self.s.out_dir)
        if d:
            self.dir_edit.setText(d)
            self.s.set("out_dir", d)
