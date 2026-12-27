"""Sistem denetimi: FRIDAY tries every part of herself, when the owner presses Başlat, and stops when they press Durdur.

The checks live in core/system_audit.py and run on worker threads; rows arrive here through a signal. The page is made to
weigh nothing beside them: one painted list instead of hundreds of widgets, repainted twice a second at most, and the core
beside it stands still while the page is open.
"""
from __future__ import annotations

import os
import threading
import time
import weakref

from PyQt6.QtCore import QAbstractListModel, QModelIndex, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QGuiApplication, QPainter
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QListView, QListWidget, QListWidgetItem, QPushButton, QStyledItemDelegate,
                             QStyle, QVBoxLayout, QWidget)

from core.swallowed import note as _swallowed
from gui.style import btn_css, px_font, scroll_css
from gui.theme import C, qcol

_COL = {"ok": "GREEN", "warn": "ACC", "fail": "RED", "skip": "TEXT_DIM", "run": "PRI"}
_WORD = {"ok": "çalışıyor", "warn": "uyarı", "fail": "hata", "skip": "atlandı", "run": "deneniyor"}
_SORT = {"fail": 0, "warn": 1, "run": 2, "ok": 3, "skip": 4}
PROBLEMS, ALL = "Sorunlar", "Hepsi"


class Rows(QAbstractListModel):
    """What the list shows: the rows of the chosen part, as plain dicts."""

    def __init__(self):
        super().__init__()
        self.items: list[dict] = []

    def rowCount(self, parent=QModelIndex()):              # noqa: N802, B008 - Qt's own signature
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.items[index.row()]
        if role == Qt.ItemDataRole.UserRole:
            return row
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            return f"{row['title']}: {_WORD.get(row['status'], '')}. {row['detail']}"
        return None

    def put(self, items: list[dict]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()


class RowPainter(QStyledItemDelegate):
    """One check: a light, its name, what came out and, when there is something to do, what to do."""
    LEFT, RIGHT, TOP = 30, 96, 12

    def __init__(self, parent=None):
        super().__init__(parent)
        self.name, self.text = px_font(15, QFont.Weight.Medium), px_font(13)
        self._sizes: dict = {}

    def _height(self, text: str, font, width: int) -> int:
        if not text:
            return 0
        return QFontMetrics(font).boundingRect(QRect(0, 0, max(80, width), 4000), Qt.TextFlag.TextWordWrap, text).height()

    def sizeHint(self, option, index):                      # noqa: N802
        row = index.data(Qt.ItemDataRole.UserRole)
        width = option.widget.viewport().width() if option.widget else option.rect.width()
        key = (row["title"], row["detail"], row["fix"], width)
        if key not in self._sizes:
            if len(self._sizes) > 3000:
                self._sizes.clear()
            w = width - self.LEFT - self.RIGHT
            heights = [self._height(row["title"], self.name, w), self._height(row["detail"], self.text, w), self._height(row["fix"], self.text, w)]
            self._sizes[key] = sum(h + 3 for h in heights if h) + 2 * self.TOP - 3
        return QSize(width, self._sizes[key])

    def paint(self, p, option, index):
        row = index.data(Qt.ItemDataRole.UserRole)
        r, col = option.rect, qcol(getattr(C, _COL.get(row["status"], "TEXT_DIM")))
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_MouseOver:
            p.fillRect(r, qcol(C.PANEL2))
        p.setPen(qcol(C.BORDER))
        p.drawLine(r.left(), r.bottom(), r.right(), r.bottom())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawEllipse(QRectF(r.left() + 6, r.top() + self.TOP + 6, 8, 8))
        w, y = r.width() - self.LEFT - self.RIGHT, r.top() + self.TOP
        for text, font, color in ((row["title"], self.name, C.TEXT), (row["detail"], self.text, C.TEXT_MED),
                                  (row["fix"], self.text, C.ACC)):
            if text:
                h = self._height(text, font, w)
                p.setFont(font)
                p.setPen(qcol(color))
                p.drawText(QRect(r.left() + self.LEFT, y, w, h), Qt.TextFlag.TextWordWrap, text)
                y += h + 3
        p.setFont(self.text)
        p.setPen(col)
        p.drawText(QRect(r.right() - self.RIGHT, r.top() + self.TOP + 1, self.RIGHT - 8, 20), Qt.AlignmentFlag.AlignRight, _WORD.get(row["status"], "sırada"))
        p.restore()


class Bar(QWidget):
    """How far it is: a line, filled from the left."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(4)
        self.part = 0.0

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), qcol(C.BORDER))
        p.fillRect(QRectF(0, 0, self.width() * self.part, self.height()), qcol(C.PRI))


class AuditPage(QWidget):
    back_requested = pyqtSignal()
    _row = pyqtSignal(dict)
    _done = pyqtSignal(list)
    _planned = pyqtSignal(list)
    _ui_tour_sig = pyqtSignal(object, object)      # (result box, threading.Event) — runs on the Qt thread
    _device_sig = pyqtSignal(str, dict)
    _tidy_sig = pyqtSignal(object, object)         # (result box, threading.Event) — closes panels on the Qt thread

    def __init__(self, parent=None, registry=None):
        super().__init__(parent)
        self._registry = registry
        self.rows: dict[tuple, dict] = {}          # (group, title) → the row, in the plan's order
        self._thread = None
        self._started = 0.0
        self.score = None
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 8, 14, 10)
        root.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("Sistem denetimi")
        title.setFont(px_font(26, QFont.Weight.Light))
        title.setStyleSheet(f"color: {C.TEXT};")
        head.addWidget(title, 1)
        self.run_btn = self._button("Başlat", self.toggle, "primary")
        self.get_btn = self._button("Eksikleri kur", self.copy_downloads)
        self.get_btn.setToolTip("Eksikleri kuran komutları kopyalar ve tek bir dosyaya yazar; dosyayı sen çalıştırırsın")
        self.get_btn.hide()
        self.copy_btn = self._button("Raporu kopyala", self.copy_report)
        self.copy_btn.setEnabled(False)
        for b in (self.run_btn, self.get_btn, self.copy_btn, self._button("Kapat", self.back_requested.emit)):
            head.addWidget(b)
        root.addLayout(head)
        self.lead = self._words(17, C.TEXT)
        root.addWidget(self.lead)
        self.bar = Bar()
        root.addWidget(self.bar)
        self.now = self._words(13, C.TEXT_MED)
        root.addWidget(self.now)
        body = QHBoxLayout()
        body.setSpacing(18)
        self.parts = QListWidget()
        self.parts.setFixedWidth(232)
        self.parts.setAccessibleName("Bölümler")
        self.parts.currentItemChanged.connect(lambda *_: self._show())
        body.addWidget(self.parts)
        self.model = Rows()
        self.list = QListView()
        self.list.setModel(self.model)
        self.list.setItemDelegate(RowPainter(self.list))
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setSelectionMode(QListView.SelectionMode.NoSelection)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setAccessibleName("Denetim sonuçları")
        self.list.setToolTip("Bir satıra tıklayınca yazısı kopyalanır")
        self.list.clicked.connect(self._copy_row)
        body.addWidget(self.list, 1)
        root.addLayout(body, 1)
        self.setStyleSheet(f"""
            QListView, QListWidget {{ background: transparent; border: none; color: {C.TEXT}; outline: none; }}
            QListWidget::item {{ padding: 8px 10px; border-left: 2px solid transparent; }}
            QListWidget::item:hover {{ background: {C.PANEL2}; }}
            QListWidget::item:selected {{ background: {C.PRI_GHO}; color: {C.WHITE}; border-left: 2px solid {C.PRI}; }}""" + scroll_css())
        self._flush = QTimer(self)                 # rows are gathered and shown together, at most twice a second
        self._flush.setSingleShot(True)
        self._flush.setInterval(500)
        self._flush.timeout.connect(self._refresh)
        self._row.connect(self._on_row)
        self._done.connect(self._on_done)
        self._ui_tour_sig.connect(self._run_ui_tour)
        self._planned.connect(self._on_planned)
        self._device_sig.connect(self._on_device)
        self._tidy_sig.connect(self._tidy_panels)
        self._say_idle()
        self._refresh()
        # a device joining while an audit is on the page is checked at once
        try:
            from core import sync_hub
            page = weakref.ref(self)              # the page may be gone later

            def emit(*what):
                if (me := page()) is not None:
                    me._device_sig.emit(*what)
            sync_hub.on_device_event(emit)
            weakref.finalize(self, sync_hub.off_device_event, emit)        # not on `destroyed`: gui/globe_view.py says why
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    @staticmethod
    def _words(size, color):
        w = QLabel("")
        w.setWordWrap(True)
        w.setFont(px_font(size))
        w.setStyleSheet(f"color: {color};")
        return w

    @staticmethod
    def _button(text, then, kind="dim"):
        b = QPushButton(text)
        b.setStyleSheet(btn_css(kind, align="center"))
        b.setFont(px_font(14))
        b.setMinimumSize(92, 38)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: then())
        return b

    # ── light on the graphics card ────────────────────────────────────────
    def showEvent(self, event):
        super().showEvent(event)
        self._still(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self._still(self.running())

    def _still(self, on: bool) -> None:
        rest = getattr(self.window(), "rest_graphics", None)
        if rest is not None:
            rest(on)

    # ── running ───────────────────────────────────────────────────────────
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def toggle(self) -> None:
        self.stop() if self.running() else self.start()

    def stop(self) -> None:
        """Nothing new is started, what runs in its own process is ended, and what was found so far stays on the page."""
        if not self.running():
            return
        from core import audit_mode
        audit_mode.stop()
        self.run_btn.setEnabled(False)
        self.run_btn.setText("Durduruluyor…")
        self.now.setText("Çalışan son denemeler kapanıyor…")

    def _say_idle(self) -> None:
        self.lead.setText("Başlat'a basınca FRIDAY bütün parçalarını sırayla dener. İstediğin an durdurabilirsin.")

    def start(self):
        if self.running():
            return
        from core import audit_mode, system_audit
        audit_mode.begin()
        self.rows, self.score, self.bar.part = {}, None, 0.0
        self.run_btn.setText("Durdur")
        self.copy_btn.setEnabled(False)
        self.get_btn.hide()
        self.lead.setText("Denetim hazırlanıyor…")
        self.now.setText("")
        self._refresh()
        self._still(True)
        self._started = time.monotonic()

        def work():
            snap = audit_mode.snapshot()
            audit_mode.bind_ui(self._panels_closer())
            try:
                try:                               # Chrome closed? open it now so every bridge row can run
                    from core import chrome_bridge
                    if chrome_bridge.own_only() and not audit_mode.stopping():
                        chrome_bridge.ensure()
                except Exception as e:             # noqa: BLE001 - its own rows say what is wrong with it
                    _swallowed(e)
                items = system_audit.plan(self._registry)
                self._planned.emit(items)
                rows = system_audit.run(progress=self._row.emit, registry=self._registry, items=items)
                if not audit_mode.stopping():
                    rows += self._ui_tour_rows()
            except Exception as exc:               # noqa: BLE001 - told on the page
                rows = [{"group": system_audit.G_CODE, "title": "Denetim", "status": "fail",
                         "detail": f"Denetim yarıda kaldı: {exc}", "fix": "", "seconds": 0}]
            try:                                   # close everything the audit opened
                t = audit_mode.tidy(snap)
                rows.append({"group": system_audit.G_ENV, "title": "Denetim sonrası temizlik", "fix": t["fix"],
                             "status": t["status"], "detail": t["detail"], "seconds": 0})
            except Exception as exc:               # noqa: BLE001 - told on the page
                rows.append({"group": system_audit.G_ENV, "title": "Denetim sonrası temizlik", "status": "warn",
                             "detail": f"Temizlik yarıda kaldı: {exc}", "fix": "", "seconds": 0})
            self._done.emit(rows)
        self._thread = threading.Thread(target=work, daemon=True, name="friday-system-audit")
        self._thread.start()

    # ── after the audit: every panel it opened is closed, this page stays ─────
    def _panels_closer(self):
        def close() -> list:
            box, done = {}, threading.Event()
            self._tidy_sig.emit(box, done)
            done.wait(30)
            return box.get("closed", [])
        return close

    def _tidy_panels(self, box, done):
        closed = []
        try:
            win = self.window()
            for _ in range(16):
                things = [(n, c) for n, c in (win.open_things() if hasattr(win, "open_things") else [])
                          if n != type(self).__name__]
                if not things:
                    break
                name, fn = things[0]
                try:
                    fn()
                except Exception as e:
                    _swallowed(e)
                closed.append(name)
                if closed.count(name) > 2:         # it will not close: leave it
                    break
            win._hud_cam_stack.setCurrentWidget(self)
            self._still(True)
        except Exception as e:
            _swallowed(e)
        finally:
            box["closed"] = sorted(set(closed))
            done.set()

    # ── ARAYÜZ: every panel opened and closed, on the Qt thread ──────────────
    def _ui_tour_rows(self) -> list:
        """Worker thread: ask the Qt thread to walk the interface and wait for it."""
        window = self.window()
        if not hasattr(window, "close_all"):
            return []
        box, done = {}, threading.Event()
        self._ui_tour_sig.emit(box, done)
        done.wait(900)
        return box.get("rows", [])

    def _run_ui_tour(self, box, done):
        from core import audit_mode, system_audit
        from gui import ui_tour
        rows = []
        try:
            self.now.setText("Her pencere açılıp kapatılıyor…")

            def one(r):
                row = {"group": system_audit.G_UI, "title": r["title"], "status": r["status"],
                       "detail": r["detail"], "fix": r.get("fix", ""), "seconds": 0}
                rows.append(row)
                self._on_row(row)
            ui_tour.run(self.window(), include_audit=False, progress=one, stop=audit_mode.stopping)
        except Exception as exc:
            rows.append({"group": system_audit.G_UI, "title": "Arayüz turu", "status": "fail",
                         "detail": f"Tur yarıda kaldı: {type(exc).__name__}: {exc}", "fix": "", "seconds": 0})
        finally:
            box["rows"] = rows
            try:
                self.window()._hud_cam_stack.setCurrentWidget(self)
                self._still(True)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            done.set()

    def _on_planned(self, items):
        self.rows = {(g, t): {"group": g, "title": t, "status": "run", "detail": "sırada", "fix": "", "seconds": None} for g, t, _fn in items}
        self.lead.setText("FRIDAY parçalarını deniyor.")
        self._refresh()

    def _on_device(self, event, dev):
        """A device joined, came back or left while an audit is on the page."""
        if not self.rows:
            return
        from core import sync_hub, system_audit
        who = sync_hub.describe_device(dev)
        if event == "offline":
            self.now.setText(f"{who} bağlantısı kesildi.")
            return
        title = f"{system_audit.ICON.get(dev.get('kind'), '🔗')} {who}"
        self.now.setText(f"{'Yeni cihaz bağlandı' if event == 'new' else 'Bağlandı'}: {who}. Denetleniyor…")
        fn = system_audit.device_check(dev)

        def work():
            started = time.monotonic()
            try:
                status, detail, fix = fn()
            except Exception as exc:
                status, detail, fix = "fail", str(exc), ""
            self._row.emit({"group": system_audit.G_DEV, "title": title, "status": status, "detail": detail,
                            "fix": fix, "seconds": round(time.monotonic() - started, 2)})
        threading.Thread(target=work, daemon=True, name="friday-device-audit").start()

    def _on_row(self, r):
        self.rows[(r["group"], r["title"])] = r
        self.now.setText(r["title"])
        if not self._flush.isActive():
            self._flush.start()

    def _on_done(self, rows):
        from core import audit_mode
        stopped = audit_mode.stopping()
        for r in rows:
            self.rows[(r["group"], r["title"])] = r
        if stopped:                                # what never had its turn is not on the list of what was tried
            self.rows = {k: r for k, r in self.rows.items() if r["status"] != "run" and not r.get("stopped")}
        self.run_btn.setEnabled(True)
        self.run_btn.setText("Yeniden başlat")
        self.copy_btn.setEnabled(bool(self.rows))
        self._refresh()
        s = self._summary()
        self.bar.part = 1.0 if not stopped else self.bar.part
        self.bar.update()
        self.lead.setText(f"Durdurdun. {len(self.rows)} parça denenmişti." if stopped
                          else f"{s['fail']} sorun bulundu; kırmızı satırların altında ne yapılacağı yazıyor." if s["fail"]
                          else f"Her şey çalışıyor, {s['warn']} uyarı var." if s["warn"]
                          else "Her şey çalışıyor, patron.")
        minutes, seconds = divmod(int(time.monotonic() - self._started), 60)
        self.now.setText(f"{time.strftime('%H:%M')} · {minutes} dk {seconds} sn sürdü")
        need = [r for r in rows if r.get("group") == "İNDİRİLMESİ GEREKENLER" and r["status"] in ("warn", "fail")]
        self.get_btn.setVisible(bool(need))
        if need:
            self.lead.setText(self.lead.text() + f" Kurman gereken {len(need)} şey var.")
        self._still(self.isVisible())

    # ── showing ───────────────────────────────────────────────────────────
    @property
    def results(self) -> list[dict]:
        return [r for r in self.rows.values() if r["status"] != "run"]

    def _summary(self) -> dict:
        from core.system_audit import summary
        return summary(self.results)

    def _refresh(self) -> None:
        """The parts at the left with how each stands, and the rows of the chosen one."""
        s = self._summary()
        done, total = len(self.results), max(1, len(self.rows))
        self.score = s["score"] if done else None
        if self.running():
            self.bar.part = done / total
            self.lead.setText(f"{done} / {len(self.rows)} denendi: {s['ok']} çalışıyor, {s['warn']} uyarı, {s['fail']} hata")
        self.bar.update()
        entries = [(PROBLEMS, s["fail"] + s["warn"], ""), (ALL, done, "")] if self.rows else []
        entries += [(name, v["fail"] + v["warn"], "—" if v["score"] is None else f"%{v['score']}") for name, v in s.get("areas", {}).items()]
        if [self.parts.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.parts.count())] != [e[0] for e in entries]:
            keep = self.parts.currentItem().data(Qt.ItemDataRole.UserRole) if self.parts.currentItem() else ""
            self.parts.blockSignals(True)
            self.parts.clear()
            for name, _n, _score in entries:
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, name)
                self.parts.addItem(item)
            names = [e[0] for e in entries]
            if names:
                self.parts.setCurrentRow(names.index(keep) if keep in names else names.index(ALL))
            self.parts.blockSignals(False)
        for i, (name, n, score) in enumerate(entries):
            self.parts.item(i).setText(f"{name}   {n}" if name in (PROBLEMS, ALL) else f"{name}   {score}")
            self.parts.item(i).setForeground(qcol(C.RED if name not in (ALL, PROBLEMS) and s["areas"][name]["fail"] else C.TEXT))
        self._show()

    def _show(self) -> None:
        from core.system_audit import G_LIFE, area_of
        item = self.parts.currentItem()
        part = item.data(Qt.ItemDataRole.UserRole) if item else ALL
        rows = list(self.rows.values())
        if part == PROBLEMS:
            rows = sorted((r for r in rows if r["status"] in ("fail", "warn")), key=lambda r: _SORT[r["status"]])
        elif part != ALL:
            rows = sorted((r for r in rows if r.get("group") != G_LIFE and area_of(r) == part), key=lambda r: _SORT.get(r["status"], 4))
        if rows != self.model.items:
            at = self.list.verticalScrollBar().value()
            self.model.put(rows)
            self.list.verticalScrollBar().setValue(at)

    # ── taking away ───────────────────────────────────────────────────────
    def _copy_row(self, index) -> None:
        from core.redact import clean
        r = index.data(Qt.ItemDataRole.UserRole)
        QGuiApplication.clipboard().setText(clean("\n".join(x for x in (r["title"], r["detail"], r["fix"]) if x)))
        self.now.setText(f"Kopyalandı: {r['title']}")

    def copy_downloads(self):
        """The install lines of what is missing: on the clipboard and in one .cmd file (the user runs it)."""
        from core import downloads
        cmds, urls = downloads.commands(self.results), downloads.links(self.results)
        if not cmds and not urls:
            self.now.setText("Kurulacak bir şey yok.")
            return
        QGuiApplication.clipboard().setText("\n".join(cmds + [f"elle indir: {u}" for u in urls]))
        path = downloads.write_script(self.results)
        self.now.setText("Komutlar kopyalandı" + (f"; hepsi tek dosyada: {path}. Dosyaya çift tıkla." if path else ". Komut satırına (cmd) yapıştır."))
        if path and os.name == "nt":
            try:
                import subprocess
                subprocess.Popen(["explorer", "/select,", str(path)])
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)

    def copy_report(self):
        from core.system_audit import report
        QGuiApplication.clipboard().setText(report(self.results))
        self.now.setText("Rapor kopyalandı.")
