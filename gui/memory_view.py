"""Settings → Hafıza: everything FRIDAY keeps, in one readable page.

  1. Kalıcı bilgiler   memory/long_term.json — only what the user asked FRIDAY to remember or typed here
  2. Arşiv             long_term_archive.json — older facts a full memory moved aside; still searched
  3. İşler             the projects FRIDAY worked on, so that they go on after a restart

Conversations are not kept. What older versions wrote down is offered for deletion here.
Everything is read from disk when the page opens or "Yenile" is pressed; nothing here asks a model. Qt thread only.
"""
from __future__ import annotations

import html
import os
import subprocess
import sys
import threading

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QVBoxLayout, QWidget)

from gui.style import px_font
from gui.theme import C

CATEGORY_TR = {
    "identity": "Kimlik",
    "preferences": "Tercihler",
    "projects": "Projeler ve hedefler",
    "relationships": "Hayatındaki kişiler",
    "wishes": "İstekler ve planlar",
    "notes": "Notlar",
}


def _tr_upper(text: str) -> str:
    """Turkish capitals: 'Kimlik' → 'KİMLİK', not Python's 'KIMLIK'."""
    return text.replace("i", "İ").replace("ı", "I").upper()


def _human(key: str) -> str:
    return key.replace("_", " ").strip()


class MemoryView(QWidget):
    """The Hafıza page body. Rebuilds itself from disk on every refresh."""

    _erased = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("body")
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(12)

        # tools row: search, refresh, open folder
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Hafızada ara…")
        self.search.setAccessibleName("Hafızada ara")
        self.search.textChanged.connect(lambda _t: self.refresh())
        bar.addWidget(self.search, 1)
        refresh = QPushButton("Yenile")
        refresh.clicked.connect(self.refresh)
        bar.addWidget(refresh)
        folder = QPushButton("Klasörü aç")
        folder.setToolTip("Hafıza dosyalarının durduğu klasör")
        folder.clicked.connect(self._open_folder)
        bar.addWidget(folder)
        self._root.addLayout(bar)

        # add a fact by hand
        add = self._card()
        add_l = QHBoxLayout()
        self.add_cat = QComboBox()
        for key, label in CATEGORY_TR.items():
            self.add_cat.addItem(label, key)
        self.add_cat.setCurrentIndex(list(CATEGORY_TR).index("notes"))
        self.add_cat.setStyleSheet(f"background:{C.PANEL};color:{C.TEXT};border:1px solid {C.BORDER};padding:6px;")
        self.add_key = QLineEdit()
        self.add_key.setPlaceholderText("Konu (ör. ofis adı)")
        self.add_val = QLineEdit()
        self.add_val.setPlaceholderText("Bilgi (ör. Kahraman Mimarlık)")
        self.add_val.returnPressed.connect(self._add)
        save = QPushButton("Ekle")
        save.clicked.connect(self._add)
        add_l.addWidget(self.add_cat)
        add_l.addWidget(self.add_key, 1)
        add_l.addWidget(self.add_val, 2)
        add_l.addWidget(save)
        add.layout().addWidget(self._label("FRIDAY'e bir bilgi öğret", 14))
        add.layout().addLayout(add_l)
        self._root.addWidget(add)

        self.status = self._label("", 11, C.TEXT_DIM)
        self._root.addWidget(self.status)
        self._sections = QVBoxLayout()
        self._sections.setSpacing(12)
        self._root.addLayout(self._sections)
        self._erased.connect(self.status.setText)
        self.refresh()

    # ------------------------------------------------------------- helpers
    def _label(self, text, size=12, colour=None, rich=False):
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setFont(px_font(size))
        lab.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if colour:
            lab.setStyleSheet(f"color:{colour};")
        return lab

    def _card(self):
        frame = QFrame()
        frame.setObjectName("card")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        return frame

    def _clear(self):
        while self._sections.count():
            item = self._sections.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)        # gone now, not at the next event loop turn
                w.deleteLater()

    def _match(self, *texts) -> bool:
        q = self.search.text().strip().lower()
        return not q or any(q in str(t).lower() for t in texts)

    # ---------------------------------------------------------------- data
    def refresh(self):
        self._clear()
        facts = archived = projects = []
        old = 0
        errors = []
        try:
            from memory import memory_manager as mm
            facts = mm.all_entries_for_ui()
            deleted = (mm.load_memory().get("_deleted") or {})
            archived = [(cat, key, mm._entry_value(entry))
                        for cat, items in mm._load_archive().items() if isinstance(items, dict)
                        for key, entry in items.items()
                        if f"{cat}/{key}" not in deleted and mm._entry_value(entry)]
        except Exception as e:
            errors.append(f"kalıcı bilgiler okunamadı ({e})")
        try:
            from memory import continuity
            projects = continuity.projects(limit=15)
            old = continuity.old_lines()
        except Exception as e:
            errors.append(f"iş kaydı okunamadı ({e})")

        self.status.setText(
            f"{len(facts)} kalıcı bilgi" + (f" · {len(archived)} arşivde" if archived else "")
            + ("   —   " + "; ".join(errors) if errors else ""))

        # 1) facts, grouped by category
        box = self._card()
        box.layout().addWidget(self._label("Kalıcı bilgiler", 15))
        box.layout().addWidget(self._label(
            "FRIDAY konuştuklarını saklamaz. Buraya yalnız “bunu hatırla” dediklerin ve senin yazdıkların girer. "
            "Eski sürümlerin kendiliğinden kaydettikleri de burada; istemediğini sil ya da hepsini birden sil; yapılacakların ve teslim günlerin kalır.",
            13, C.TEXT_MED))
        if any(not mm.is_list_line(r["key"]) for r in facts) or archived:
            box.layout().addWidget(self._sure("Hepsini sil", "Emin misin? Hepsi silinsin", self._forget_all), 0, Qt.AlignmentFlag.AlignLeft)
        shown = 0
        for cat, label in list(CATEGORY_TR.items()) + [("_other", "Diğer")]:
            rows = [r for r in facts
                    if (r["category"] == cat or (cat == "_other" and r["category"] not in CATEGORY_TR))
                    and self._match(r["key"], r["value"], label)]
            if not rows:
                continue
            box.layout().addWidget(self._label(_tr_upper(label), 10, C.PRI))
            for r in rows:
                box.layout().addWidget(self._fact_row(r))
                shown += 1
        if not shown:
            box.layout().addWidget(self._label(
                "Aramaya uyan bilgi yok." if self.search.text().strip() else "Henüz kayıtlı bir bilgi yok.",
                12, C.TEXT_MED))
        self._sections.addWidget(box)

        # 2) archive
        arch = [a for a in archived if self._match(a[1], a[2])]
        if arch:
            box = self._card()
            box.layout().addWidget(self._label(f"Arşiv ({len(arch)})", 15))
            box.layout().addWidget(self._label(
                "Hafıza dolunca kenara alınan eski bilgiler. FRIDAY gerektiğinde bunlarda da arar.",
                11, C.TEXT_DIM))
            for cat, key, val in arch[:80]:
                box.layout().addWidget(self._fact_row(
                    {"category": cat, "key": key, "value": val, "updated": "arşiv"}))
            self._sections.addWidget(box)

        # 3) projects
        projs = [p for p in projects if self._match(p.get("title"), p.get("instruction"), p.get("note"))]
        if projs:
            box = self._card()
            box.layout().addWidget(self._label("Üzerinde çalıştığı işler", 15))
            for p in projs:
                line = (f"<b>{html.escape(str(p.get('title') or p.get('kind') or ''))}</b> "
                        f"<span style='color:{C.TEXT_DIM}'>· {html.escape(str(p.get('status') or ''))}"
                        f" · {html.escape(str(p.get('updated') or p.get('started') or '')[:16])}</span>")
                if p.get("note"):
                    line += f"<br><span style='color:{C.TEXT_MED}'>{html.escape(str(p['note'])[:240])}</span>"
                box.layout().addWidget(self._label(line, 11, rich=True))
            self._sections.addWidget(box)

        # 4) what older versions wrote down of the conversations
        if old or self._cloud_archive():
            box = self._card()
            box.layout().addWidget(self._label("Eski konuşma kayıtları", 15))
            box.layout().addWidget(self._label(
                "Eski sürümler konuşmaları saklıyordu" + (f"; bu bilgisayarda {old} satır var" if old else "")
                + ". Artık saklanmıyor ve kullanılmıyor. Silersen GitHub hesabındaki kopyası da silinir ve geri gelmez.",
                13, C.TEXT_MED))
            box.layout().addWidget(self._sure("Eski konuşmaları sil", "Emin misin? Geri gelmez", self._erase_old), 0, Qt.AlignmentFlag.AlignLeft)
            self._sections.addWidget(box)

    @staticmethod
    def _cloud_archive() -> bool:
        """Is there a conversation archive on GitHub from an older version? From what the last sync read; asks nobody."""
        try:
            from core import sync_hub
            return "archive.json" in (sync_hub._state.get("names") or ())
        except Exception:                                   # noqa: BLE001 - not connected: nothing to offer
            return False

    def _sure(self, text: str, again: str, then) -> QPushButton:
        """A button that asks once more on itself before it erases."""
        b = QPushButton(text)
        b.setProperty("destructive", True)

        def press():
            if b.text() == again:
                then()
                return
            b.setText(again)
            b.setStyleSheet(f"QPushButton{{color:{C.RED};border-color:{C.RED};}}")
            calm.start(5000)
        calm = QTimer(b)                                    # goes with the button, should the page be drawn anew
        calm.setSingleShot(True)
        calm.timeout.connect(lambda: (b.setText(text), b.setStyleSheet("")))
        b.clicked.connect(press)
        return b

    def _forget_all(self):
        try:
            from memory import memory_manager as mm
            n = mm.forget_facts()
        except Exception as e:
            self.status.setText(f"Silinemedi: {e}")
            return
        self.refresh()
        self.status.setText(f"{n} bilgi silindi. Telefonda ve diğer cihazlarda da birazdan silinir.")

    def _erase_old(self):
        try:
            from memory import continuity
            continuity.erase_old_lines()
        except Exception as e:
            self.status.setText(f"Silinemedi: {e}")
            return
        self.refresh()
        self.status.setText("Bu bilgisayardaki eski konuşmalar silindi. GitHub'daki kopya siliniyor…")

        def work():
            from core import sync_hub
            ok, why = sync_hub.erase_archive()
            self._erased.emit("Eski konuşmalar her yerden silindi." if ok else why)
        threading.Thread(target=work, daemon=True, name="erase-archive").start()

    def _fact_row(self, r: dict) -> QWidget:
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(10)
        txt = self._label(
            f"<b>{html.escape(_human(r['key']))}</b> "
            f"<span style='color:{C.TEXT_MED}'>— {html.escape(str(r['value']))}</span>"
            + (f" <span style='color:{C.TEXT_DIM}'>{html.escape(str(r['before']))}</span>" if r.get("before") else ""), 12, rich=True)
        line.addWidget(txt, 1)
        line.addWidget(self._label(str(r.get("updated") or "—")[:10], 10, C.TEXT_DIM))
        rm = QPushButton("SİL")              # not ✕: that reads as "close"
        rm.setToolTip("FRIDAY bunu unutsun")
        rm.setAccessibleName(f"{_human(r['key'])} bilgisini sil")
        rm.setProperty("destructive", True)
        rm.setStyleSheet(f"QPushButton{{padding:4px 10px;color:{C.TEXT_DIM};}}"
                         f"QPushButton:hover{{color:{C.RED};border-color:{C.RED};}}")
        rm.clicked.connect(lambda _=False, c=r["category"], k=r["key"]: self._forget(c, k))
        line.addWidget(rm)
        return holder

    # ------------------------------------------------------------- actions
    def _forget(self, category: str, key: str):
        try:
            from memory import memory_manager as mm
            mm.forget(key, category)
        except Exception as e:
            self.status.setText(f"Silinemedi: {e}")
            return
        self.refresh()
        self.status.setText(f"Unutuldu: {_human(key)}   ·   " + self.status.text())

    def _add(self):
        key = "_".join(self.add_key.text().strip().split())
        val = self.add_val.text().strip()
        if not key or not val:
            self.status.setText("Eklemek için konu ve bilgi ikisi de dolu olmalı.")
            return
        try:
            from memory import memory_manager as mm
            mm.remember(key, val, self.add_cat.currentData())
        except Exception as e:
            self.status.setText(f"Eklenemedi: {e}")
            return
        self.add_key.clear()
        self.add_val.clear()
        self.refresh()

    def _open_folder(self):
        try:
            from memory.continuity import data_dir
            path = str(data_dir())
            if sys.platform == "win32":
                os.startfile(path)                      # noqa: S606 — the user's own folder
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:
            self.status.setText(f"Klasör açılamadı: {e}")
