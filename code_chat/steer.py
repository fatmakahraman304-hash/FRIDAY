"""The window's side of the commands and keys: what "/…", "#", Shift+Tab, Esc Esc, Ctrl+R/O/T do, the line of facts under the box, the open
to-do, and the cards that only the window shows (/help, /context, /status, /diff). Mixed into view.CodeChatView and view.Row.
"""
from __future__ import annotations

import os
import re
import threading
import time
import uuid

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QInputDialog, QMessageBox, QVBoxLayout, QWidget

from code_chat import commands, control, engine, extras, hub, marks, planned, studio
from code_chat.look import P, CodeBox, button, diff_html, font, glyph_button, icon, label, plain_html, shorten
from code_chat.settings import STYLES
from code_chat.wire import model_name

LOOP_MOST = 50


class Strip(QWidget):
    """Small, over everything, while the agent has the mouse: what it does, and Durdur. It never takes the keyboard, and Windows leaves it out of pictures."""

    def __init__(self, stop):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("strip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(f"#strip {{ background: {P.RAISED}; border: 1px solid {P.LINE}; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 7, 8, 7)
        self.words = label("", 13, P.TEXT)
        lay.addWidget(self.words, 1)
        b = button("Durdur", "main", 13, 28)
        b.clicked.connect(stop)
        lay.addWidget(b)
        self.setFixedWidth(460)

    def say(self, text: str) -> None:
        self.words.setText(shorten(text, self.words.font(), 340))
        self.words.setToolTip(text)
        if not self.isVisible():
            room = QApplication.primaryScreen().availableGeometry()
            self.adjustSize()
            self.move(room.center().x() - self.width() // 2, room.bottom() - self.height() - 14)
            self.show()
            if os.name == "nt":
                import ctypes
                ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11)      # WDA_EXCLUDEFROMCAPTURE


class Grid(QWidget):
    """How full the memory is, and with what: a hundred squares."""
    COLOURS = ("DIM", "SOFT", "WORD", "ACCENT", "NUMBER", "GREEN", "RED", "HOVER")

    def __init__(self, parts: list):
        super().__init__()
        self.parts, whole = parts, sum(n for _w, n in parts) or 1
        self.setFixedSize(20 * 17, 5 * 17)
        self.setAccessibleName(", ".join(f"{w} %{round(100 * n / whole)}" for w, n in parts))
        self.cells, at = [], 0.0
        for i, (_w, n) in enumerate(parts):
            at += 100 * n / whole
            while len(self.cells) < round(at):
                self.cells.append(i)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for n in range(100):
            i = self.cells[n] if n < len(self.cells) else len(self.parts) - 1
            p.setBrush(QColor(getattr(P, self.COLOURS[i])))
            p.drawRoundedRect(QRectF(n % 20 * 17, n // 20 * 17, 13, 13), 3, 3)


class CardRows:
    """Rows that belong to commands (part of view.Row)."""

    def _info(self, item):
        from code_chat.view import Words, clear, sheet
        card, lay = sheet()
        top = QHBoxLayout()
        top.addWidget(label(item["title"], 15, P.TEXT, 500, wrap=True), 1)
        shut = glyph_button("close", "Kapat", 26, P.DIM)
        shut.clicked.connect(lambda: self.view.drop_card(item["id"]))
        top.addWidget(shut, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)
        if item.get("parts"):
            whole = sum(n for _w, n in item["parts"]) or 1
            lay.addWidget(Grid(item["parts"]))
            for i, (what, n) in enumerate(item["parts"]):
                line = QHBoxLayout()
                line.setSpacing(9)
                line.addWidget(label("■", 13, getattr(P, Grid.COLOURS[i])))
                line.addWidget(label(what, 13, P.SOFT), 1)
                line.addWidget(label(f"yaklaşık {n // 3500 or '<1'} bin parça · %{round(100 * n / whole)}", 13, P.DIM))
                lay.addLayout(line)
        if item.get("text"):
            lay.addWidget(Words(item["text"]))
        for keys, what in item.get("keys") or []:
            line = QHBoxLayout()
            k = label(keys, 13, P.TEXT, mono=True)
            k.setMinimumWidth(130)
            line.addWidget(k)
            line.addWidget(label(what, 13, P.SOFT, wrap=True), 1)
            lay.addLayout(line)
        for what, fine, todo in item.get("checks") or []:
            line = QHBoxLayout()
            line.addWidget(label("✓" if fine else "✗", 14, P.GREEN if fine else P.RED))
            line.addWidget(label(what, 14, P.TEXT))
            line.addStretch(1)
            lay.addLayout(line)
            if not fine:
                lay.addWidget(CodeBox(None, plain_html(todo), todo, 60))
        if item.get("diff"):
            lay.addWidget(CodeBox(None, diff_html(item["diff"], 3000), item["diff"], 520))
        for j in item.get("jobs") or []:
            line = QHBoxLayout()
            line.addWidget(label(shorten(j["command"], font(13), 300), 13, P.TEXT, mono=True), 1)
            line.addWidget(label("çalışıyor" if j["running"] else f"bitti ({j['code']})", 13, P.ACCENT if j["running"] else P.DIM))
            see = button("Çıktı", "quiet", 13, 28)
            see.clicked.connect(lambda _c, n=j["n"]: self.view.show_job(n))
            line.addWidget(see)
            if j["running"]:
                stop = button("Durdur", "quiet", 13, 28)
                stop.clicked.connect(lambda _c, n=j["n"]: self.view.session.stop_job(n))
                line.addWidget(stop)
            lay.addLayout(line)
        clear(self.lay)
        self.lay.addWidget(card)

    def _btw(self, item):
        from code_chat.view import Words, sheet
        card, lay = sheet()
        lay.addWidget(label("Yan soru: " + item["text"], 13, P.DIM, wrap=True))
        lay.addWidget(Words(item["answer"]) if item.get("answer") else label("Düşünüyor…", 14, P.SOFT))
        self.lay.addWidget(card)

    def _race(self, item):
        """The same work by several models: what each looks like, what was found, and one button to take it."""
        from PyQt6.QtGui import QPixmap
        from code_chat.view import Words, sheet
        card, lay = sheet()
        done, picked = item.get("done"), item.get("picked")
        lay.addWidget(label("Yarış durduruldu." if item.get("stopped") else "Bir çözüm alındı." if picked is not None else "Hangisini alayım? Hiçbiri henüz projede değil." if done else "Modeller aynı işi ayrı kopyalarda yapıyor…", 15, P.TEXT, 500, wrap=True))
        for n, r in enumerate(item.get("rows") or []):
            line = QHBoxLayout()
            line.setSpacing(10)
            line.addWidget(label(r["name"], 14, P.TEXT, 500))
            line.addWidget(label(model_name(r["brain"])[0] if r["brain"] else "", 13, P.DIM))
            if done and item.get("best") == n:
                line.addWidget(label("denetimlerde en temizi", 13, P.GREEN))
            line.addStretch(1)
            line.addWidget(label("" if done else f"{r['state'][:40]} · {r['steps']} adım", 13, P.DIM))
            lay.addLayout(line)
            if not done:
                continue
            if r["failed"]:
                lay.addWidget(label("Yapamadı: " + r["said"][:300], 13, P.RED, wrap=True))
                continue
            seen = QPixmap(str(self.view.session.picture_path(r["shot"]))) if r.get("shot") else QPixmap()
            if not seen.isNull():
                pic = label("", 13)
                pic.setPixmap(seen.scaled(420, 262, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                lay.addWidget(pic)
            faults = r.get("faults") or []
            facts = [f"{len(r['files'])} dosya", f"{len(faults)} sorun: {faults[0][:120]}" if faults else "denetimde sorun çıkmadı"] + ([f"testler {r['tests']}"] if r.get("tests") else [])
            lay.addWidget(label(" · ".join(facts), 13, P.NUMBER if faults or r.get("tests") == "kaldı" else P.SOFT, wrap=True))
            if r["said"]:
                lay.addWidget(Words(r["said"][:900]))
            if picked is None and not item.get("stopped"):
                row = QHBoxLayout()
                row.setSpacing(8)
                take = button("Bunu al", "main" if item.get("best") == n else "plain", 14, 32)
                take.clicked.connect(lambda _c, n=n: self.view.session.send(f"/race-al {item['id']}:{n}", typed=True))
                row.addWidget(take)
                if r.get("page"):
                    see = button("Tarayıcıda aç", "quiet", 14, 32)
                    see.clicked.connect(lambda _c, n=n, p=r["page"]: self.view.open_rival(item["id"], n, p))
                    row.addWidget(see)
                row.addStretch(1)
                lay.addLayout(row)
            elif picked == n:
                lay.addWidget(label("Alındı", 13, P.GREEN))
        self.lay.addWidget(card)

    def _approve(self):
        """Under a finished plan: do it, or say what to change."""
        from code_chat.view import sheet
        card, lay = sheet()
        lay.addWidget(label("Plan hazır. Uygulansın mı?", 15, P.TEXT, 500, wrap=True))
        line = QHBoxLayout()
        line.setSpacing(8)
        for text, mode, kind in (("Uygula", engine.EDITS, "main"), ("Her adımda sorarak uygula", engine.ASK, "plain"), ("Planı değiştir…", "", "quiet")):
            b = button(text, kind, 14, 34)
            b.clicked.connect(lambda _c, m=mode: self.view.plan_answer(m))
            line.addWidget(b)
        line.addStretch(1)
        lay.addLayout(line)
        self.lay.addWidget(card)


class Steer:
    """The part of the window that is steered with commands and keys."""

    def _steer_start(self) -> None:
        self._sent_words: list[str] = []
        self._back_at, self._draft, self._esc_at = -1, "", 0.0
        self._todo_on, self._loop, self._cards = True, None, {}
        self._strip, self._was, self._grown = None, None, False
        self._watch: dict | None = None
        self._watch_clock = QTimer(self)
        self._watch_clock.setInterval(2500)
        self._watch_clock.timeout.connect(self._watch_round)
        self._recorder = None
        self._mic_clock = QTimer(self)
        self._mic_clock.setInterval(300)
        self._mic_clock.timeout.connect(self._mic_tick)
        self._loop_clock = QTimer(self)
        self._loop_clock.timeout.connect(self._loop_round)

    def _build_status(self, lay) -> None:
        self.facts = label("", 12, P.DIM)
        self.facts.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.facts.setContentsMargins(0, 0, 0, 8)
        self.facts.setSizePolicy(self.title.sizePolicy())             # never wider than the box
        lay.addWidget(self.facts)

    # ── cards of the window's own ─────────────────────────────────────────
    def card(self, title: str, **what) -> str:
        """Show something in the talk that is not part of it. The same title takes the place of the older card."""
        old = self._cards.pop(title, None)
        if old:
            self.drop_card(old)
        item = {"id": "k" + uuid.uuid4().hex[:9], "kind": "info", "title": title, **what}
        self._cards[title] = item["id"]
        self._stick = True
        self._put(item)
        return item["id"]

    def drop_card(self, card_id: str) -> None:
        row = self.rows.pop(card_id, None)
        if row is not None:
            row.hide()
            row.deleteLater()
            if not self.rows:
                self._draw_page()

    # ── "/" ───────────────────────────────────────────────────────────────
    def command(self, text: str) -> bool:
        """Do what stands in the box when it is a command or a note. False: it is a message for the agent."""
        note = re.fullmatch(r"#\s*([^#\s].*)", text)
        if note:
            if self.session is None:
                self.tell("Not bir projeye yazılır; önce klasör seç.")
            else:
                self.tell("Proje hafızası: " + self.session.memory.add(note[1], "tercih"))
            return True
        m = re.fullmatch(r"/([\w-]+)(?:\s+(.*))?", text, re.S)
        if not m:
            return False
        name, rest = commands.known(m[1].lower()), (m[2] or "").strip()
        if name:
            getattr(self, "_do_" + name.replace("-", "_"))(rest)
            return True
        have = {s["name"] for s in self._skills().all(self.session.folder if self.session else None) if s["on"]}
        if m[1] in have or commands.WORK.get(m[1]) in have:
            return False
        near = commands.listed(m[1][:3], self._skills().all())[:3]
        self.tell(f"/{m[1]} diye bir komut yok." + (" Belki: " + ", ".join(n for n, _a in near) if near else " / yazınca liste açılır."))
        return True

    def _need(self) -> bool:
        if self.session is None or not self.session.items:
            self.tell("Önce bir sohbet başlat.")
            return False
        return True

    def _do_help(self, _rest):
        self.card("Komutlar ve tuşlar", keys=[(k, w) for k, w in commands.KEYS if not (self.inside and k == "Esc Esc")] + [("/" + n + (" " + h if h else ""), a) for n, h, a in commands.COMMANDS]
                  + [("/" + s["name"], s["about"]) for s in self._skills().all(self.session.folder if self.session else None) if s["on"]])

    def _do_clear(self, _rest):
        self.new()

    def _do_compact(self, rest):
        if self._need():
            self.session.send(f"/compact {rest}".strip(), typed=True)
            self._busy("Sohbeti özetliyor")

    def _do_context(self, _rest):
        if self.session is None:
            self.tell("Önce bir proje aç.")
            return
        self.card("Bağlam", parts=self.session.context_parts(), text=f"Sohbet %{self.session.context()} dolu. %92'de önceki kısım kendiliğinden özetlenir; `/compact` şimdi özetler, `/clear` yeni sohbet açar.")

    def _do_rewind(self, _rest):
        if not self._need():
            return
        if self.session.busy:
            self.tell("Ajan çalışırken geri dönülemez; önce durdur.")
            return
        rows = [(time.strftime("%H:%M", time.localtime(p["at"])) + "  " + " ".join(p["text"].split())[:90] + (f"   · {p['files']} dosya değişti" if p["files"] else ""), lambda p=p: QTimer.singleShot(0, lambda: self._rewind_how(p)))
                for p in self.session.points()]
        self.finder.ask("pick", "Hangi mesajın öncesine dönülsün?", rows)

    def _rewind_how(self, p):
        rows = [("Sohbeti ve kodu geri al", True, True), ("Yalnız sohbeti geri al; dosyalar kalsın", False, True), ("Yalnız kodu geri al; sohbet kalsın", True, False)]
        self.finder.ask("pick", "Ne geri alınsın?", [(t, lambda c=c, k=k: self.rewind(p["id"], c, k)) for t, c, k in (rows if p["files"] else rows[1:2])])

    def rewind(self, item_id: str, code: bool = True, talk: bool = True) -> None:
        said, words = self.session.rewind(item_id, code, talk)
        self.tell(said)
        if words:
            self.entry.setPlainText(words)
            self.entry.moveCursor(self.entry.textCursor().MoveOperation.End)
            self.entry.setFocus()

    def _do_branch(self, rest):
        if not self._need():
            return
        try:
            twin = self.session.branch(rest)
        except (RuntimeError, OSError) as exc:
            self.tell(str(exc))
            return
        self._show(hub.adopt(twin))
        self.tell("Dal açıldı; asıl sohbet listede duruyor. Dosyalar iki sohbette de aynı.")

    def _do_fork(self, rest):
        if not self._need():
            return
        if not rest:
            self.tell("Kopyada yapılacak işi yanına yaz: /fork aynı sayfayı koyu renkle dene")
            return
        try:
            twin = hub.adopt(self.session.branch(" ".join(rest.split())[:60]))
        except (RuntimeError, OSError) as exc:
            self.tell(str(exc))
            return
        twin.send(rest)
        self.refresh_list()
        self.tell("Kopya arka planda çalışıyor; soldaki listeden bakabilirsin. Dosyalar iki sohbette de aynı; ayrı dosyalar için /worktree.")

    def _do_race(self, rest):
        if not rest:
            self.tell("Yarıştırılacak işi yanına yaz: /race portfolyo sitesi yap")
        elif self.session or self._begin():
            self.session.send("/race " + rest, typed=True)
            self._made = None
            self._bind()
            self._draw_choices()

    def _do_worktree(self, rest):
        s, what = self.session, rest.lower()
        if s is None:
            self.tell("Önce bir proje aç.")
            return
        mine = s.copy_of()
        if s.busy:
            self.tell("Ajan çalışırken olmaz; bitmesini bekle ya da durdur.")
        elif mine is None and what:
            self.tell("Bu sohbet bir kopyada değil. Kopya açmak için yalnız /worktree yaz.")
        elif mine is None:
            self.tell("Proje kopyalanıyor…")

            def work():
                try:
                    twin, why = s.copy_off(), ""
                except (RuntimeError, OSError) as exc:
                    twin, why = None, str(exc)
                self.later_sig.emit(lambda: (self._show(hub.adopt(twin)), self.refresh_list(), self.tell("Kopyadasın; asıl projeye dokunulmuyor.")) if twin else self.tell(why))
            threading.Thread(target=work, daemon=True, name="kod-kopya").start()
        elif what in ("al", "apply", "merge"):
            home = hub.for_folder(mine["from"], self.store, self._brains)
            if home.busy:
                self.tell("Asıl projede bir iş sürüyor; bitince yeniden dene.")
            elif s.bring_home(home):
                self._show(home)
            else:
                self.tell("Kopyada değişen bir şey yok.")
        elif what in ("sil", "remove", "discard"):
            n = len(s.copy_changes())
            if QMessageBox.question(self, "Ayrı kopya", f"Kopya ve bu sohbet silinsin mi? {n} dosyadaki değişiklik gider; asıl proje olduğu gibi kalır.") == QMessageBox.StandardButton.Yes:
                import shutil
                self.new()
                hub.forget(s.id)
                s.delete()
                shutil.rmtree(s.folder.parent, ignore_errors=True)
                self.refresh_list()
        else:
            n = len(s.copy_changes())
            self.tell(f"Bu sohbet {mine['from']} projesinin kopyasında; {n} dosya farklı. /worktree al: asıl projeye al · /worktree sil: kopyayı at")

    # ── a clearer wish, and speaking it ───────────────────────────────────
    def _do_improve(self, rest):
        text = rest or self.entry.toPlainText().strip()
        if not text or text.startswith("/"):
            self.tell("Önce ne istediğini kısaca yaz, sonra yıldız düğmesine bas.")
            return
        folder, brains, off = self.session.folder if self.session else None, self._brains, set(self.settings["off"])
        self.spark.setEnabled(False)
        self.tell("İsteğin açılıyor…")

        def work():
            try:
                pool = [b for b in (brains() if brains else engine.load_agent().brains()) if b.name not in off]
                said, why = engine.improved(pool, text, folder), "Oku, istersen düzelt, sonra gönder. Ctrl+Z eski hâline döndürür."
            except Exception as exc:                         # noqa: BLE001 - the words in the box stay; the reason is said under it
                said, why = "", str(exc)[:200]
            self.later_sig.emit(lambda: self._improved(text, said, why))
        threading.Thread(target=work, daemon=True, name="kod-istek").start()

    def _improved(self, was: str, said: str, why: str) -> None:
        self.spark.setEnabled(True)
        now = self.entry.toPlainText().strip()
        if said and now and now != was:
            why = "Bu arada yazdığını değiştirdin; üstüne yazılmadı."
        elif said:
            self._put_words(said, True)
        self.tell(why)

    def _put_words(self, text: str, whole: bool) -> None:
        """Into the box in a way Ctrl+Z can take back."""
        c = self.entry.textCursor()
        if whole:
            c.select(c.SelectionType.Document)
        elif c.position() and not self.entry.toPlainText()[c.position() - 1].isspace():
            text = " " + text
        c.insertText(text)
        self.entry.setTextCursor(c)
        self.entry.setFocus()

    def speak(self) -> None:
        """The microphone button: once to begin, once more to have it written down."""
        from code_chat import dictation
        if self._recorder is None:
            mic = dictation.Recorder()
            window = self.window()                           # FRIDAY must not answer what is said to the box
            self._hushed = window if self.inside and hasattr(window, "_set_muted") and not getattr(window, "_muted", True) else None
            if self._hushed:
                self._hushed._set_muted(True, "Kod Ajanı'na yazdırıyorsun; FRIDAY bu sırada dinlemez.")
            try:
                mic.start()
            except RuntimeError as exc:
                self._unhush()
                self.tell(str(exc))
                return
            self._recorder = mic
            self.mic.setIcon(icon("stop", P.RED, 19))
            self._mic_clock.start()
            self._mic_tick()
            return
        mic, self._recorder = self._recorder, None
        self._mic_clock.stop()
        self.mic.setIcon(icon("mic", P.SOFT, 19))
        heard = mic.stop()
        self._unhush()
        if not heard:
            self.tell("Ses duyulmadı. Mikrofonu FRIDAY'in ayarlarından seçebilirsin.")
            return
        self.tell("Yazıya dökülüyor…")

        def work():
            try:
                said, why = dictation.written(heard), ""
            except Exception as exc:                         # noqa: BLE001 - said under the box
                said, why = "", str(exc)[:200]
            self.later_sig.emit(lambda: (self._put_words(said, False), self.tell("")) if said else self.tell(why or "Bir söz anlaşılmadı."))
        threading.Thread(target=work, daemon=True, name="kod-dikte").start()

    def _unhush(self) -> None:
        if getattr(self, "_hushed", None):
            self._hushed._set_muted(False, "FRIDAY yeniden dinliyor.")
        self._hushed = None

    def _mic_tick(self) -> None:
        if self._recorder is not None:
            s = self._recorder.seconds()
            self.tell(f"Dinliyorum, {int(s)} sn. Bitince mikrofona yeniden bas.")
            if s >= 178:
                self.speak()

    # ── notes in the code ─────────────────────────────────────────────────
    def _do_watch(self, _rest):
        if self._watch:
            self._watch = None
            self._watch_clock.stop()
            self.tell("Koddaki AI notlarına artık bakılmıyor.")
        elif self.session is None:
            self.tell("Önce bir proje aç.")
        else:
            self._watch = {"id": self.session.id, "watch": None, "busy": False}
            self._watch_clock.start()
            self._watch_round()
            self.tell("Bakılıyor. Editörde bir satıra ‘# AI! şunu düzelt’ ya da ‘// bu ne yapıyor AI?’ yazıp kaydet; ajan yapar ya da cevaplar. Durdurmak için yine /watch.")
        self._draw_facts()

    def _watch_round(self) -> None:
        w = self._watch
        s = hub.get(w["id"]) if w else None
        if s is None:
            self._watch = None
            self._watch_clock.stop()
        elif not w["busy"]:
            w["busy"] = True
            idle = not s.busy

            def work():
                rows = []
                try:
                    if w["watch"] is None:
                        w["watch"] = marks.Watch(s.folder)
                    elif idle:
                        rows = w["watch"].fresh()
                finally:
                    w["busy"] = False
                if rows:
                    self.later_sig.emit(lambda: self._watch is w and s.send(marks.wish(rows)))
            threading.Thread(target=work, daemon=True, name="kod-notlar").start()

    def _do_insights(self, _rest):
        said = commands.insights(self.store, self.usage)
        self.card("Son 30 gün", text=said) if said else self.tell("Son 30 günde sayılacak bir sohbet yok.")

    def _do_autofix_pr(self, rest):
        if rest.lower() in ("stop", "dur"):
            self._do_loop("stop")
            return
        if self.session or self._begin():
            self._loop = {"id": self.session.id, "text": "/fix-ci", "left": LOOP_MOST, "every": 300, "until_green": True}
            self._loop_clock.start(300_000)
            self.tell("Denetimlere 5 dakikada bir bakılır; kırmızıysa ajan düzeltir, yeşil olunca durur. GitHub'a göndermeden her seferinde sorar. Durdurmak için /loop stop")
            self._draw_facts()
            self._loop_round()                               # looks first: what is green already costs no model a word

    def _do_btw(self, rest):
        if self._need():
            if rest:
                self.session.aside(rest)
            else:
                self.tell("Soruyu yanına yaz: /btw bu işlev ne döndürüyor?")

    def _do_recap(self, _rest):
        if self._need():
            self.session.aside("Bu sohbette ne istendi, ne yapıldı, ne kaldı? En çok dört cümle.")

    def _do_goal(self, rest):
        s = self.session
        if rest.lower() in ("clear", "stop", "sil", "kaldır"):
            if s:
                s.goal = ""
                s.save()
            self.tell("Hedef kaldırıldı.")
        elif not rest:
            self.tell(f"Hedef: {s.goal}" if s and s.goal else "Hedef yok. Örnek: /goal bütün testler geçsin")
        elif (s or self._begin()) and self.session:
            self.session.goal = rest[:1000]
            self.session.save()
            self.say_new(f"Hedef: {rest}\nBuna ulaş ve ulaştığını deneyerek göster.")
        self._draw_facts()

    def _do_loop(self, rest):
        m = re.fullmatch(r"(\d+)\s*(s|sn|m|dk|h|sa)\s+(.+)", rest, re.S)
        if rest.lower() in ("stop", "dur", "clear", "off"):
            self._loop = None
            self._loop_clock.stop()
            self.tell("Yineleme durdu.")
        elif not m:
            self.tell("Örnek: /loop 10m testleri çalıştır, bozulanı düzelt · durdurmak için /loop stop")
        elif self.session or self._begin():
            every = max(60, int(m[1]) * {"s": 1, "sn": 1, "m": 60, "dk": 60, "h": 3600, "sa": 3600}[m[2]])
            self._loop = {"id": self.session.id, "text": m[3].strip(), "left": LOOP_MOST, "every": every}
            self._loop_clock.start(every * 1000)
            self.tell(f"Her {every // 60} dakikada bir, en çok {LOOP_MOST} kez; pencere açık kaldıkça.")
            self._loop_round()
        self._draw_facts()

    def _do_schedule(self, rest):
        if not rest or rest.lower() in ("list", "liste"):
            self.show_settings("zamanli")
            return
        if not (self.session or self._begin()) or self.session is None:
            return
        try:
            row = planned.add(rest, self.session.folder, self.store)
        except (ValueError, OSError) as exc:
            self.tell(str(exc))
            return
        planned.start()
        self.tell(f"Zamanlandı: {planned.said(row)}, {self.session.folder.name}. FRIDAY o sırada açık olmalı; kapalıysa aynı gün açılınca yapılır. Listesi: /schedule")

    def _do_add_dir(self, rest):
        if self.session is None and not self._begin():
            return
        from PyQt6.QtWidgets import QFileDialog
        folder = rest.strip("\"'") or QFileDialog.getExistingDirectory(self, "Ajan hangi klasörü de okusun?", str(self.session.folder.parent))
        if folder:
            self.tell(self.session.add_dir(folder))

    def _do_changelog(self, rest):
        said = commands.news(rest)
        self.card("Yenilikler", text=said) if said.strip() else self.tell(f"Yeniliklerde “{rest}” geçmiyor.")

    def _do_keybindings(self, _rest):
        self.show_settings("kisayollar")

    def step_effort(self, by: int) -> None:
        """Shift+↑ and Shift+↓ in the empty box."""
        names = list(control.EFFORTS)
        i = max(0, min(len(names) - 1, names.index(self.settings["effort"]) + by if self.settings["effort"] in names else 0))
        self.settings.set(effort=names[i])
        self.tell("Çaba: " + control.EFFORTS[names[i]][0])
        self._draw_facts()

    def _loop_round(self):
        s = hub.get(self._loop["id"]) if self._loop else None
        if s is None or self._loop["left"] <= 0:
            self._loop = None
            self._loop_clock.stop()
            self._draw_facts()
        elif self._loop.get("until_green") and not self._loop.pop("seen", False):
            loop = self._loop

            def work():
                from code_chat import github
                try:
                    state = github.checks(s.folder)
                except github.GitHubError as exc:
                    state = str(exc)
                self.later_sig.emit(lambda: self._loop is loop and self._pr_state(state))
            threading.Thread(target=work, daemon=True, name="kod-denetim").start()
        elif not s.busy:                                     # still at it from the last time: this round is left out
            self._loop["left"] -= 1
            if s is self.session:
                self.say_new(self._loop["text"])
            else:
                s.send(self._loop["text"])

    def _pr_state(self, state: str) -> None:
        if state == "red":
            self._loop["seen"] = True
            self._loop_round()
        elif state != "running":
            self._loop = None
            self._loop_clock.stop()
            self.tell({"green": "GitHub denetimlerinin hepsi yeşil.", "none": "Bu dalda açık bir pull request ya da denetim yok."}.get(state, state))
            self._draw_facts()

    def say_new(self, text: str) -> None:
        """say(), also as the first words of a conversation."""
        text = commands.rewritten(text, {k["name"] for k in self._skills().all(self.session.folder if self.session else None) if k["on"]})
        self.say(text)
        self._made = None
        self._bind()
        self._draw_choices()

    def _do_plan(self, rest):
        self._set_mode(engine.PLAN)
        if rest and (self.session or self._begin()):
            self.say_new(rest)
        else:
            self.tell("Yalnız plan: işi yaz; hiçbir şey değişmeden plan gelir, onaylarsan uygulanır.")

    def plan_answer(self, mode: str) -> None:
        if not mode:
            self.entry.setPlaceholderText("Planda ne değişsin?")
            self.entry.setFocus()
            return
        self._set_mode(mode)
        self.say("Planı onaylıyorum. Uygula, sonunda dene.")

    def _do_model(self, rest):
        if rest:
            hit = next((n for n in self.names if rest.lower() in (n + " " + model_name(n)[0]).lower()), "")
            if hit or rest.lower() in ("auto", "otomatik", "default"):
                self._set_model(hit)
                self.tell("Model: " + (model_name(hit)[0] if hit else "Otomatik"))
            else:
                self.tell(f"“{rest}” adında bir model yok.")
            return
        self.finder.ask("pick", "Model", [("Otomatik" + ("  ✓" if not self._model else ""), lambda: self._set_model(""))]
                        + [("  ".join(model_name(n)) + ("  ✓" if n == self._model else ""), lambda n=n: self._set_model(n)) for n in self.names])

    def _do_effort(self, rest):
        def put(k):
            self.settings.set(effort=k)
            self.tell("Çaba: " + control.EFFORTS[k][0])
            self._draw_facts()
        if rest.lower() in control.EFFORTS:
            put(rest.lower())
        else:
            self.finder.ask("pick", "Ne kadar uğraşsın? Çoğu daha yavaş, daha çok istek harcar.", [(f"{v[0]}  ({k})" + ("  ✓" if self.settings["effort"] == k else ""), lambda k=k: put(k)) for k, v in control.EFFORTS.items()])

    def _do_tasks(self, _rest):
        rows = [j.row() for j in self.session.jobs.values()] if self.session else []
        if rows:
            self.card("Arka plan işleri", jobs=rows)
        else:
            self.tell("Arka planda çalışan bir iş yok.")

    def show_job(self, n: int) -> None:
        job = self.session.jobs.get(n) if self.session else None
        if job:
            said = self.session._safe(job.said())[-6000:]
            self.card(f"İş {n}: {job.command[:80]}", text="```\n" + (said.replace("```", "ʼʼʼ") or "(çıktı yok)") + "\n```")

    def _do_diff(self, _rest):
        if self.session is None:
            self.tell("Önce bir proje aç.")
            return
        try:
            diff, new = commands.working_diff(self.session.folder)
        except (RuntimeError, OSError) as exc:
            self.tell(str(exc))
            return
        if diff.strip() or new:
            self.card("Kaydedilmemiş değişiklikler", diff=diff, text="Yeni dosyalar: " + ", ".join(f"`{n}`" for n in new[:60]) + (f" ve {len(new) - 60} dosya daha" if len(new) > 60 else "") if new else "")
        else:
            self.tell("Kaydedilmemiş değişiklik yok.")

    def _do_git(self, _rest):
        if self.session is None:
            self.tell("Önce bir proje aç.")
        else:
            self.show_git()

    def _do_skills(self, rest):
        m = re.fullmatch(r"(?:add|ekle)\s+(\S+)", rest)
        self.skills_from_github(m[1]) if m else self.show_settings("eklentiler")

    def skills_from_github(self, name: str) -> None:
        """Bring a repository down out of sight, and let the user choose which of its skills come in."""
        self.tell(f"{name} indiriliyor…")

        def work():
            try:
                got, why = extras.offered(name), ""
            except (extras.CannotRead, OSError) as exc:
                got, why = None, str(exc)
            try:
                self.later_sig.emit(lambda: self._offered(name, got, why))
            except RuntimeError:
                print("[KodAjani] pencere kapandı")
        threading.Thread(target=work, daemon=True, name="kod-eklenti").start()

    def _offered(self, name: str, got, why: str) -> None:
        if why:
            self.tell(why)
            return
        self.tell("")
        rows = [(f"/{s['name']}   {s['about'][:110]}" + (f"   · {s['scripts']} betik" if s["scripts"] else "") + (f"   · {s['license'][:30]}" if s["license"] else ""), lambda s=s: self._take_skill(name, s)) for s in got]
        self.finder.ask("pick", f"{name}: hangi eklenti gelsin?", rows)

    def _take_skill(self, name: str, s: dict) -> None:
        text = (f"/{s['name']} eklensin mi?\n\nKaynak: github.com/{name}\n{s['about'][:300]}\n\nEklenti ajana yönerge verir. Güvendiğin kaynaktan al."
                + (f" İçinde {s['scripts']} betik var; ajan onları çalıştırmak isterse izinlerin geçerlidir." if s["scripts"] else ""))
        if QMessageBox.question(self, "Eklenti", text) != QMessageBox.StandardButton.Yes:
            return
        try:
            added = self._skills().add(s["path"], f"https://github.com/{name}")
        except (extras.CannotRead, OSError) as exc:
            self.tell(str(exc))
            return
        self.tell(f"/{added} eklendi.")
        if self.page:
            self.show_settings("eklentiler")

    def _do_resume(self, rest):
        rows = engine.sessions(self.store)
        hit = next((r for r in rows if rest and rest.lower() in r["title"].lower()), None)
        if hit:
            self.open_path(hit["path"])
        elif rows:
            self.finder.ask("pick", "Hangi sohbet sürsün?", [(f"{r['title'][:80]}   · {engine.Path(r['folder']).name}", lambda p=r["path"]: self.open_path(p)) for r in rows[:200]])
        else:
            self.tell("Kayıtlı sohbet yok.")

    def _do_rename(self, rest):
        if self._need():
            name = rest or QInputDialog.getText(self, "Adını değiştir", "Yeni ad", text=self.session.title)[0]
            if name.strip():
                self.session.title = " ".join(name.split())[:200]
                self.session.save()
                self.title.setText(self.session.title)
                self.refresh_list()

    def _do_copy(self, rest):
        said = [i["text"] for i in reversed(self.session.items) if i["kind"] == "assistant" and i.get("text")] if self.session else []
        n = int(rest) if rest.isdigit() else 1
        if 0 < n <= len(said):
            QApplication.clipboard().setText(said[n - 1])
            self.tell("Yanıt kopyalandı.")
        else:
            self.tell("Kopyalanacak yanıt yok.")

    def _do_export(self, _rest):
        if self._need():
            if self.session.temporary:
                self.tell("Geçici sohbet kaydedilmez.")
                return
            self.session.save()
            self._write_out(self.session.store / f"{self.session.id}.json")

    def _do_output_style(self, rest):
        def put(k):
            self.settings.set(style=k)
            self.tell("Yanıt biçimi: " + STYLES[k][0])
        hit = next((k for k, v in STYLES.items() if rest and rest.lower() in (k, v[0].lower())), None)
        put(hit) if hit else self.finder.ask("pick", "Yanıtlar nasıl olsun?", [(v[0] + ("  ✓" if self.settings["style"] == k else ""), lambda k=k: put(k)) for k, v in STYLES.items()])

    def _do_theme(self, _rest):
        self.settings.set(theme="koyu" if self.settings["theme"] == "acik" else "acik")
        QTimer.singleShot(0, self.rebuild)

    def _do_statusline(self, _rest):
        self.settings.set(status_line=not self.settings["status_line"])
        self._draw_facts()

    def _do_status(self, _rest):
        s = self.session
        rows = [("Model", model_name(self._model)[0] if self._model else "Otomatik" + (f" · son yanıt: {model_name(s._last_brain)[0]}" if s and s._last_brain else "")), ("Modeller", f"{len(self.names)} hazır"),
                ("İzin", engine.MODES[self._mode]), ("Çaba", control.EFFORTS[self.settings["effort"]][0]), ("Bugün", f"{self.usage.today()} istek"), ("Sistem", commands.system())]
        if s:
            from code_chat.project import Project
            p = Project(s.folder, self.store.parent)
            rows[:0] = [("Klasör", str(s.folder)), ("Dal", commands.branch_of(s.folder) or "git yok"), ("Sohbet", f"{s.id} · %{s.context()} dolu")]
            rows += [("Kancalar", f"{len(p.my_hooks)} senin, {len(p.their_hooks)} projenin" + ("" if not p.wants else " (güvenildi)" if p.trusted else " (güvenilmedi, geçersiz)")), ("Kendi ajanları", str(len(p.agents())))]
        self.card("Durum", keys=rows)

    def _do_doctor(self, _rest):
        folder, models = self.session.folder if self.session else None, len(self.names)
        self.tell("Bakılıyor…")

        def work():
            rows = commands.checkup(models, folder)
            try:
                self.later_sig.emit(lambda: (self.tell(""), self.card("Kontrol", checks=rows)))
            except RuntimeError:
                print("[KodAjani] pencere kapandı")
        threading.Thread(target=work, daemon=True, name="kod-kontrol").start()

    def _do_cd(self, _rest):
        self._choose_folder()

    def _do_add(self, _rest):
        self._choose_files()

    def _do_terminal(self, _rest):
        self.new_terminal()

    def _do_editor(self, _rest):
        self.show_bench(self.bench is None or self.bench.isHidden())

    def _do_stop(self, _rest):
        self.stop()

    def _open_settings(section):                             # noqa: N805 - makes the commands that only open a page of the settings
        return lambda self, _rest: self.show_settings(section)
    _do_permissions, _do_hooks, _do_agents = _open_settings("izinler"), _open_settings("kancalar"), _open_settings("ajanlar")
    _do_mcp, _do_memory, _do_config, _do_usage = _open_settings("baglantilar"), _open_settings("proje"), _open_settings("genel"), _open_settings("limitler")
    del _open_settings

    # ── the agent has the mouse ───────────────────────────────────────────
    def step_aside(self, on: bool) -> None:
        top = self.window()
        if on and self._was is None:
            self._was = top.windowState()
            top.showMinimized()
        elif not on and self._was is not None:
            top.setWindowState(self._was & ~Qt.WindowState.WindowMinimized)
            self._was = None
            top.show()
            top.raise_()
            top.activateWindow()

    def show_hand(self, s, text: str) -> None:
        if not text:
            if self._strip is not None:
                self._strip.close()
                self._strip.deleteLater()
                self._strip = None
            return
        if self._strip is None:
            self._strip = Strip(s.stop)
        self._strip.say(text)

    # ── the design and its code ───────────────────────────────────────────
    def _watch_it_grow(self, item: dict) -> None:
        """The first page of a turn opens beside the talk as soon as it is written. Closed by the user, it stays closed until the next message."""
        path = item.get("target", "").replace("\\", "/")
        if self._grown or self.session is None or engine.Path(path).suffix.lower() not in studio.WEB:
            return
        page = studio.main_page(self.session.folder, [path])
        if page:
            self._grown = True
            if not self.preview.isVisible() or self.preview.item.get("path") != page:
                self.show_page(page)

    def wish(self, text: str, picture) -> None:
        """What the user said about a place in the page, with a picture of it."""
        files = []
        if self.session is None:
            return
        if picture is not None:
            data = QByteArray()
            buf = QBuffer(data)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            if picture.save(buf, "PNG"):
                try:
                    files = [self.session.attach_picture(bytes(data))["id"]]
                except extras.CannotRead as exc:
                    self.tell(str(exc))
        if self.session.send(text, files):
            self._stick = True
            self._busy("Hazırlanıyor")

    # ── keys ──────────────────────────────────────────────────────────────
    def next_mode(self) -> None:
        """Shift+Tab. Full power is not in the round: it is chosen on purpose."""
        order = [engine.ASK, engine.EDITS, engine.PLAN]
        self._set_mode(order[(order.index(self._mode) + 1) % 3 if self._mode in order else 0])
        self.tell("İzin: " + engine.MODES[self._mode])

    def past(self) -> list[str]:
        mine = [i["text"] for i in (self.session.items if self.session else []) if i["kind"] == "user" and i.get("text")]
        return list(dict.fromkeys(reversed(mine + self._sent_words)))

    def look_back(self, by: int) -> None:
        """↑ and ↓ through what was sent; the words that stood in the box come back at the end."""
        rows = self.past()
        if self._back_at < 0:
            self._draft = self.entry.toPlainText()
        at = max(-1, min(len(rows) - 1, self._back_at + by))
        if at != self._back_at:
            self._back_at = at
            self.entry.browsing = at >= 0
            self.entry.setPlainText(rows[at] if at >= 0 else self._draft)
            self.entry.moveCursor(self.entry.textCursor().MoveOperation.End)
            self.popup.hide()
            self.entry.menu_open = False

    def search_past(self) -> None:
        def take(text):
            self.entry.setPlainText(text)
            self.entry.moveCursor(self.entry.textCursor().MoveOperation.End)
            self.entry.setFocus()
        rows = [(" ".join(t.split())[:110], lambda t=t: take(t)) for t in self.past()]
        self.finder.ask("pick", "Eski mesajların", rows) if rows else self.tell("Henüz mesaj yok.")

    def twice(self) -> bool:
        """Esc with nothing to stop: the second one within a moment goes back in the talk."""
        now, before = time.monotonic(), self._esc_at
        self._esc_at = now
        if now - before < 0.8 and self.session and self.session.items:
            self._esc_at = 0.0
            self.tell("")
            self._do_rewind("")
            return True
        if self.session and self.session.items:
            self.tell("Bir daha Esc: eski bir mesaja dön")
        return False

    def flip_details(self) -> None:
        on = not self.settings["details"]
        self.settings.set(details=on)
        self.show_details(on)
        self.tell("Adımlar ayrıntılı." if on else "Adımlar kısa.")

    def show_details(self, on: bool) -> None:
        from code_chat.view import Group
        for g in self.column.findChildren(Group):
            if g.open != on:
                g.toggle()

    def flip_todo(self) -> None:
        self._todo_on = not self._todo_on
        self._draw_todo()
        if not self.todo.isVisible():
            self.tell("Yapılacaklar gizli." if not self._todo_on else "Açık bir yapılacaklar listesi yok.")

    # ── facts and to-do ───────────────────────────────────────────────────
    def _draw_todo(self) -> None:
        plan = next((i for i in reversed(self.session.items) if i["kind"] in ("plan", "user")), None) if self.session else None
        steps = [str(s) for s in plan.get("steps") or []] if plan and plan["kind"] == "plan" else []
        done = sum(s.lower().startswith("[x]") for s in steps)
        now = next((re.sub(r"^\[.?\]\s*", "", s) for s in steps if not s.lower().startswith("[x]")), "")
        self.todo.setText(f"{done}/{len(steps)}   {shorten(now, self.todo.font(), 560)}" if now else "")
        self.todo.setVisible(bool(now and self._todo_on and self.session.busy))

    def _draw_facts(self) -> None:
        """Model, memory, branch, what goes on: one quiet line."""
        s, on = self.session, self.settings["status_line"]
        self.facts.setVisible(on)
        if not on:
            return
        rows = [model_name(s._last_brain)[0]] if s and s._last_brain else []
        if s and s.items:
            rows.append(f"bağlam %{s.context()}")
        branch = commands.branch_of(s.folder) if s else ""
        rows += [f"dal {branch}"] if branch else []
        if self.settings["effort"] != "medium":
            rows.append("çaba " + control.EFFORTS[self.settings["effort"]][0].lower())
        rows += ["ayrı kopya"] if s and s.copy_of() else []
        rows += ["AI notlarına bakıyor"] if self._watch and s and self._watch["id"] == s.id else []
        n = sum(j.running() for j in s.jobs.values()) if s else 0
        rows += [f"arka planda {n} iş"] if n else []
        rows += [f"hedef: {s.goal[:40]}"] if s and s.goal else []
        rows += [f"{self._loop['every'] // 60} dk'da bir"] if self._loop and s and self._loop["id"] == s.id else []
        self.facts.setText("   ·   ".join(rows) or "/ komutlar   ·   @ dosya   ·   ! komut çalıştır   ·   Shift+Tab izin")
        self.facts.setToolTip("/statusline ile gizlenir")


def feedback(view, item: dict, lay: QVBoxLayout) -> None:
    """Under a question: no, and what to do instead."""
    from PyQt6.QtWidgets import QLineEdit
    box = QLineEdit()
    box.setPlaceholderText("Hayır, bunun yerine… (Enter)")
    box.setFont(font(14))
    box.setFixedHeight(34)
    box.setStyleSheet(f"QLineEdit {{ background: {P.PAGE}; color: {P.TEXT}; border: 1px solid {P.LINE}; border-radius: 9px; padding: 0 10px; }}")
    box.returnPressed.connect(lambda: box.text().strip() and view.session.answer(item["id"], "no", box.text()))
    lay.addWidget(box)
