"""SİSTEM DENETİMİ — FRIDAY checks every feature the user asked for, inside the app.

The checks live in core/system_audit.py and run on worker threads; rows arrive
here through a signal, so the window never freezes and nothing is touched from
the wrong thread.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import math
import threading
import os
import time

from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QVBoxLayout, QWidget)

from gui.style import btn_css, px_font
from gui.theme import C

_COL = {"ok": "GREEN", "warn": "ACC", "fail": "RED", "skip": "TEXT_DIM", "run": "PRI"}
_WORD = {"ok": "ÇALIŞIYOR", "warn": "UYARI", "fail": "HATA", "skip": "ATLANDI", "run": "DENENİYOR"}


class ScoreRing(QWidget):
    """The integrity score inside a segmented HUD ring that turns while checks run."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(190, 190)
        self.score, self.done, self.total, self.busy, self._spin = None, 0, 0, False, 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._step)

    def set_busy(self, on):
        self.busy = on
        self._timer.start() if on else self._timer.stop()
        self.update()

    def _step(self):
        self._spin += .05
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        c, r = w / 2, w / 2 - 10
        p.setPen(QPen(QColor(C.BORDER), 1.2, Qt.PenStyle.DashLine))
        p.drawEllipse(QRectF(c - r, c - r, 2 * r, 2 * r))
        frac = (self.done / self.total) if self.total else 0
        good = QColor(C.RED if (self.score or 0) < 60 else C.ACC if (self.score or 0) < 85 else C.PRI)
        pen = QPen(good if not self.busy else QColor(C.PRI), 7)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        box = QRectF(c - r + 9, c - r + 9, 2 * r - 18, 2 * r - 18)
        p.drawArc(box, 90 * 16, -int(360 * 16 * frac))
        p.setPen(QPen(QColor(C.ACC), 3))
        start = math.degrees(self._spin) if self.busy else 0
        for k in range(3):
            p.drawArc(QRectF(c - r + 22, c - r + 22, 2 * r - 44, 2 * r - 44), int(-(start + k * 120) * 16), 50 * 16)
        p.setPen(QColor(C.WHITE))
        p.setFont(px_font(34, QFont.Weight.Bold, mono=True))
        text = "--" if self.score is None else f"%{self.score}"
        p.drawText(QRectF(0, c - 30, w, 44), Qt.AlignmentFlag.AlignCenter, text)
        p.setPen(QColor(C.TEXT_DIM))
        p.setFont(px_font(9, QFont.Weight.DemiBold, spacing=2))
        p.drawText(QRectF(0, c + 14, w, 18), Qt.AlignmentFlag.AlignCenter,
                   f"{self.done}/{self.total} DENETİM" if self.total else "SİSTEM BÜTÜNLÜĞÜ")
        p.end()


class AuditRow(QFrame):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("auditRow")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 9, 14, 9)
        lay.setSpacing(12)
        self.led = QLabel("●")
        self.led.setFixedWidth(14)
        self.led.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.led)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = QLabel(title)
        self.title.setFont(px_font(13, QFont.Weight.Medium))
        self.title.setStyleSheet(f"color: {C.TEXT}; background: transparent;")
        self.detail = QLabel("sırada")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.setFont(px_font(11, mono=True))
        self.fix = QLabel("")
        self.fix.setWordWrap(True)
        self.fix.setFont(px_font(11))
        self.fix.setStyleSheet(f"color: {C.ACC}; background: transparent;")
        self.fix.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)     # cmd lines can be copied
        self.fix.hide()
        col.addWidget(self.title)
        col.addWidget(self.detail)
        col.addWidget(self.fix)
        lay.addLayout(col, 1)
        self.badge = QLabel("")
        self.badge.setFont(px_font(9, QFont.Weight.DemiBold, spacing=1.5))
        self.badge.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.badge)
        self.set("skip", "sırada", "", None)

    def set(self, status, detail, fix, seconds):
        col = getattr(C, _COL.get(status, "TEXT_DIM"))
        self.led.setStyleSheet(f"color: {col}; background: transparent; font-size: 13px;")
        self.detail.setText(detail)
        self.detail.setStyleSheet(f"color: {C.TEXT_MED if status in ('ok', 'skip', 'run') else col}; background: transparent;")
        self.fix.setText(("→ " + fix) if fix else "")
        self.fix.setVisible(bool(fix))
        word = _WORD.get(status, "") if seconds is not None or status == "run" else ""
        self.badge.setText(word + (f"\n{seconds:.1f} sn" if seconds is not None else ""))
        self.badge.setStyleSheet(f"color: {col}; background: transparent;")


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
        self._rows: dict[tuple, AuditRow] = {}
        self._results: list[dict] = []
        self._thread = None
        self.setStyleSheet(f"""
            AuditPage {{ background: {C.BG}; }}
            QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
            QFrame#auditGroup {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-top: 2px solid {C.PRI}; border-radius: 4px; }}
            QFrame#auditRow {{ background: transparent; border: none; border-bottom: 1px solid {C.PRI_GHO}; }}
            QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {C.BORDER_A}; min-height: 30px; border-radius: 3px; }}
            QScrollBar::handle:vertical:hover {{ background: {C.PRI}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 18, 26, 18)
        root.setSpacing(14)

        head = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("SİSTEM DENETİMİ")
        title.setFont(px_font(20, QFont.Weight.Bold, spacing=6))
        title.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        sub = QLabel("FRIDAY, istediğin her özelliği gerçekten deneyerek kendini kontrol eder")
        sub.setFont(px_font(11))
        sub.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent;")
        title_col.addWidget(title)
        title_col.addWidget(sub)
        head.addLayout(title_col)
        head.addStretch()
        self.run_btn = QPushButton("▶  DENETİMİ BAŞLAT")
        self.copy_btn = QPushButton("⧉  RAPORU KOPYALA")
        self.get_btn = QPushButton("⤓  İNDİRİLECEKLER")
        self.get_btn.setToolTip("Eksikleri kuran komutları panoya kopyalar ve tek bir .cmd dosyasına yazar (kendin çalıştırırsın)")
        self.get_btn.hide()
        back = QPushButton("◂  ANA EKRAN")
        for b, kind in ((self.run_btn, "primary"), (self.get_btn, "dim"), (self.copy_btn, "dim"), (back, "dim")):
            b.setStyleSheet(btn_css(kind, align="center"))
            b.setFont(px_font(11, QFont.Weight.DemiBold, spacing=1.5))
            b.setMinimumSize(170, 40)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            head.addWidget(b)
        self.run_btn.clicked.connect(self.start)
        self.copy_btn.clicked.connect(self.copy_report)
        self.get_btn.clicked.connect(self.copy_downloads)
        back.clicked.connect(self.back_requested)
        root.addLayout(head)

        hero = QHBoxLayout()
        hero.setSpacing(24)
        self.ring = ScoreRing()
        hero.addWidget(self.ring)
        right = QVBoxLayout()
        self.lead = QLabel("Başlatınca: istediğin her özellik, çalışma ortamı, 12 bileşen ve bütün kod tek tek denenir.")
        self.lead.setWordWrap(True)
        self.lead.setFont(px_font(19, QFont.Weight.DemiBold))
        self.lead.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        right.addWidget(self.lead)
        self.counts = QLabel("")
        self.counts.setFont(px_font(12, QFont.Weight.DemiBold, mono=True))
        self.counts.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        right.addWidget(self.counts)
        self.areas = QLabel("")
        self.areas.setWordWrap(True)
        self.areas.setFont(px_font(11, mono=True))
        self.areas.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self.areas.setAccessibleName("Alan puanları")
        right.addWidget(self.areas)
        self.now = QLabel("")
        self.now.setFont(px_font(11, mono=True))
        self.now.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        right.addWidget(self.now)
        right.addStretch()
        hero.addLayout(right, 1)
        root.addLayout(hero)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self._list = QVBoxLayout(holder)
        self._list.setContentsMargins(0, 0, 6, 0)
        self._list.setSpacing(14)
        self._list.addStretch()
        scroll.setWidget(holder)
        root.addWidget(scroll, 1)

        self._row.connect(self._on_row)
        self._done.connect(self._on_done)
        self._ui_tour_sig.connect(self._run_ui_tour)
        self._planned.connect(self._on_planned)
        self._device_sig.connect(self._on_device)
        self._tidy_sig.connect(self._tidy_panels)
        # a device joining while this page is open is checked at once
        try:
            from core import sync_hub
            emit = self._device_sig.emit          # keep the bound emitter: the page may be gone later
            sync_hub.on_device_event(emit)
            self.destroyed.connect(lambda *_, emit=emit: sync_hub.off_device_event(emit))
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    # ── building the list ─────────────────────────────────────────────────
    def _build(self, items):
        while self._list.count() > 1:
            w = self._list.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._rows.clear()
        groups: dict[str, QVBoxLayout] = {}
        for group, title, _fn in items:
            if group not in groups:
                box = QFrame()
                box.setObjectName("auditGroup")
                lay = QVBoxLayout(box)
                lay.setContentsMargins(0, 0, 0, 4)
                lay.setSpacing(0)
                label = QLabel(f"   {group}")
                label.setFont(px_font(11, QFont.Weight.Bold, spacing=4))
                label.setStyleSheet(f"color: {C.PRI}; background: transparent; padding: 10px 0 6px 0;")
                lay.addWidget(label)
                groups[group] = lay
                self._list.insertWidget(self._list.count() - 1, box)
            row = AuditRow(title)
            groups[group].addWidget(row)
            self._rows[(group, title)] = row

    # ── running ───────────────────────────────────────────────────────────
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        from core import system_audit
        self._results = []
        self.ring.total, self.ring.done, self.ring.score = 0, 0, None
        self.ring.set_busy(True)
        self.run_btn.setEnabled(False)
        self.lead.setText("Bağlı cihazlar öğreniliyor, denetim hazırlanıyor…")
        self._started = time.monotonic()

        def work():
            from core import audit_mode
            snap = audit_mode.snapshot()
            audit_mode.bind_ui(self._panels_closer())
            try:                                   # Chrome closed? open it now so every bridge row can run
                from core import chrome_bridge
                if chrome_bridge.own_only():
                    chrome_bridge.ensure()
            except Exception as e:
                _swallowed(e)
            try:
                items = system_audit.plan(self._registry)
                self._planned.emit(items)
                rows = system_audit.run(progress=self._row.emit, registry=self._registry, items=items)
                rows += self._ui_tour_rows()
            except Exception as exc:
                rows = [{"group": system_audit.G_CODE, "title": "Denetim", "status": "fail",
                         "detail": f"Denetim yarıda kaldı: {exc}", "fix": "", "seconds": 0}]
            try:                                   # close everything the audit opened
                t = audit_mode.tidy(snap)
                rows.append({"group": system_audit.G_ENV, "title": "Denetim sonrası temizlik", "fix": t["fix"],
                             "status": t["status"], "detail": t["detail"], "seconds": 0})
            except Exception as exc:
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
        from core import system_audit
        from gui import ui_tour
        rows = []
        try:
            self.now.setText("› Arayüz turu: her pencere açılıp kapatılıyor…")

            def one(r):
                row = {"group": system_audit.G_UI, "title": r["title"], "status": r["status"],
                       "detail": r["detail"], "fix": r.get("fix", ""), "seconds": 0}
                rows.append(row)
                self._on_row(row)
            ui_tour.run(self.window(), include_audit=False, progress=one)
        except Exception as exc:
            rows.append({"group": system_audit.G_UI, "title": "Arayüz turu", "status": "fail",
                         "detail": f"Tur yarıda kaldı: {type(exc).__name__}: {exc}", "fix": "", "seconds": 0})
        finally:
            box["rows"] = rows
            try:
                self.window()._hud_cam_stack.setCurrentWidget(self)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            done.set()

    def _on_planned(self, items):
        self._build(items)
        self.ring.total = len(items)
        for row in self._rows.values():
            row.set("run", "deneniyor…", "", None)
        devices = sum(1 for g, _t, _f in items if g == "BAĞLI CİHAZLAR")
        self.lead.setText(f"FRIDAY bütün parçalarını deniyor… ({devices} cihaz)")

    def _on_device(self, event, dev):
        """A device joined, came back or left while the page is open."""
        from core import sync_hub, system_audit
        who = sync_hub.describe_device(dev)
        if event == "offline":
            self.now.setText(f"› {who} bağlantısı kesildi.")
            return
        title = f"{system_audit.ICON.get(dev.get('kind'), '🔗')} {who}"
        self.now.setText(f"› {'Yeni cihaz bağlandı' if event == 'new' else 'Bağlandı'}: {who} — denetleniyor…")
        if (system_audit.G_DEV, title) not in self._rows:
            self._add_row(system_audit.G_DEV, title)
        self._rows[(system_audit.G_DEV, title)].set("run", "deneniyor…", "", None)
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

    def _add_row(self, group, title):
        for i in range(self._list.count() - 1):
            box = self._list.itemAt(i).widget()
            label = box.findChild(QLabel) if box else None
            if label and label.text().strip() == group:
                row = AuditRow(title)
                box.layout().addWidget(row)
                self._rows[(group, title)] = row
                return
        self._build_group(group)
        self._add_row(group, title)

    def _build_group(self, group):
        box = QFrame()
        box.setObjectName("auditGroup")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.setSpacing(0)
        label = QLabel(f"   {group}")
        label.setFont(px_font(11, QFont.Weight.Bold, spacing=4))
        label.setStyleSheet(f"color: {C.PRI}; background: transparent; padding: 10px 0 6px 0;")
        lay.addWidget(label)
        self._list.insertWidget(min(1, self._list.count() - 1), box)
        return lay

    def _on_row(self, r):
        self._results = [x for x in self._results if (x["group"], x["title"]) != (r["group"], r["title"])] + [r]
        self.ring.total = max(self.ring.total, len(self._results))
        row = self._rows.get((r["group"], r["title"]))
        if row is None:                         # rows found while running (the interface tour)
            self._add_row(r["group"], r["title"])
            row = self._rows.get((r["group"], r["title"]))
        if row:
            row.set(r["status"], r["detail"], r["fix"], r["seconds"])
        self.ring.done = len(self._results)
        from core.system_audit import summary
        s = summary(self._results)
        self.ring.score = s["score"]
        self.counts.setText(f"✔ {s['ok']} çalışıyor    ▲ {s['warn']} uyarı    ✖ {s['fail']} hata    ⏭ {s['skip']} atlandı")
        self._show_areas(s)
        self.now.setText(f"› {r['group']} · {r['title']}")
        self.ring.update()

    def _on_done(self, rows):
        from core.system_audit import summary
        self._results = rows
        for r in rows:
            row = self._rows.get((r["group"], r["title"]))
            if row:
                row.set(r["status"], r["detail"], r["fix"], r["seconds"])
        s = summary(rows)
        self.ring.score, self.ring.done = s["score"], len(rows)
        self.ring.set_busy(False)
        self.run_btn.setEnabled(True)
        self.run_btn.setText("▶  YENİDEN DENETLE")
        self.counts.setText(f"✔ {s['ok']} çalışıyor    ▲ {s['warn']} uyarı    ✖ {s['fail']} hata    ⏭ {s['skip']} atlandı")
        self._show_areas(s)
        self.now.setText(f"› Denetim bitti · {time.strftime('%H:%M:%S')} · {time.monotonic() - self._started:.0f} sn")
        self.lead.setText(f"{s['fail']} sorun bulundu — kırmızı satırların altında ne yapılacağı yazıyor." if s["fail"]
                          else f"Bütün sistemler çalışıyor; {s['warn']} uyarı var." if s["warn"]
                          else "Bütün sistemler çevrimiçi, patron.")
        try:
            from core import downloads
            need = [r for r in rows if r.get("group") == "İNDİRİLMESİ GEREKENLER" and r["status"] in ("warn", "fail")]
            if need:
                self.get_btn.show()
                self.lead.setText(self.lead.text() + f"  İndirmen gereken {len(need)} şey var: en üstte, "
                                  "komutlarıyla (⤓ İNDİRİLECEKLER hepsini kopyalar).")
            else:
                self.get_btn.hide()
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        life = s.get("life") or {}
        if life.get("total"):
            self.lead.setText(self.lead.text() + f"  Açılıştan beri yaptığı {life['total']} iş en altta"
                              + (f" ({life['fail']} tanesi yapılamadı)." if life.get("fail") else "."))

    def copy_downloads(self):
        """The install lines of what is missing: on the clipboard and in one .cmd file (the user runs it)."""
        from core import downloads
        cmds = downloads.commands(self._results)
        urls = downloads.links(self._results)
        if not cmds and not urls:
            self.now.setText("› İndirilecek bir şey yok.")
            return
        QGuiApplication.clipboard().setText("\n".join(cmds + [f"elle indir: {u}" for u in urls]))
        path = downloads.write_script(self._results)
        self.now.setText("› Komutlar panoya kopyalandı" + (f"; hepsi tek dosyada: {path}" if path else "")
                         + ". Komut satırına (cmd) yapıştır ya da dosyaya çift tıkla.")
        if path and os.name == "nt":
            try:
                import subprocess
                subprocess.Popen(["explorer", "/select,", str(path)])
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)

    def _show_areas(self, s):
        parts = [f"{a} {'—' if v['score'] is None else '%' + str(v['score'])}" for a, v in s.get("areas", {}).items()]
        self.areas.setText("ALANLAR  " + "  ·  ".join(parts) if parts else "")

    def copy_report(self):
        from core.system_audit import report
        if not self._results:
            self.now.setText("› Önce denetimi çalıştır.")
            return
        QGuiApplication.clipboard().setText(report(self._results))
        self.now.setText("› Rapor panoya kopyalandı.")

    @property
    def results(self):
        return list(self._results)
