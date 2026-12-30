"""Ayarlar: the whole page over the conversation. Every row here changes something the agent really does."""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QPainter
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                             QVBoxLayout, QWidget)

from code_chat import engine, extras, github, hub
from code_chat.look import P, Switch, button, clear, field_css, font, icon, label, menu, plain_scroll, shorten
from code_chat.settings import CONTEXTS, STYLES

SECTIONS = (("genel", "Genel"), ("kisisel", "Kişiselleştirme"), ("modeller", "Modeller"), ("limitler", "Kullanım ve limitler"), ("baglam", "Bağlam"),
            ("proje", "Proje hafızası"), ("izinler", "İzinler"), ("zamanli", "Zamanlanmış işler"), ("kancalar", "Kancalar"), ("ajanlar", "Uzman ajanlar"), ("github", "GitHub"), ("eklentiler", "Eklentiler"), ("baglantilar", "Bağlantılar"), ("veri", "Veri ve gizlilik"),
            ("kisayollar", "Kısayollar"), ("hakkinda", "Hakkında"))


def number(n: int) -> str:
    return f"{n:,}".replace(",", ".")


class Bars(QWidget):
    """Requests a day, the last two weeks."""

    def __init__(self, days: list):
        super().__init__()
        self.days = days
        self.setFixedHeight(120)
        self.setAccessibleName("Günlük istekler: " + ", ".join(f"{d} {n}" for d, n in days if n))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        most, step, floor = max([n for _d, n in self.days] + [1]), self.width() / len(self.days), self.height() - 22
        p.setFont(font(11))
        for i, (day, n) in enumerate(self.days):
            high = max(2, (floor - 20) * n / most)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(P.ACCENT if n else P.LINE))
            x, wide = int(i * step + step * 0.2), int(step * 0.6)
            p.drawRoundedRect(x, int(floor - high), wide, int(high), 3, 3)
            p.setPen(QColor(P.DIM))
            p.drawText(int(i * step), int(floor + 4), int(step), 16, Qt.AlignmentFlag.AlignCenter, str(int(day[-2:])))
            if n:
                p.drawText(int(i * step), int(floor - high - 17), int(step), 15, Qt.AlignmentFlag.AlignCenter, str(n))


def _left(until: float) -> str:
    minutes = max(1, int((until - time.time()) / 60))
    return f"{minutes} dk" if minutes < 90 else f"{round(minutes / 60)} saat" if minutes < 2880 else f"{round(minutes / 1440)} gün"


class SettingsPage(QWidget):
    closed = pyqtSignal()
    relook = pyqtSignal()                                    # theme or text size: the screen is built again
    models_changed = pyqtSignal()
    opened = pyqtSignal(str)                                 # a folder that was brought from GitHub
    done = pyqtSignal(object, object)                        # work beside the window: function for the Qt thread, its result

    def __init__(self, parent, view, section: str = "genel"):
        super().__init__(parent)
        self.view, self.settings, self.usage = view, view.settings, view.usage
        self._stop = threading.Event()
        self._gone = False
        self.setObjectName("settings")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(f"#settings {{ background: {P.PAGE}; }} #settings .QWidget {{ background: transparent; }}")
        self.done.connect(lambda fn, got: None if self._gone else fn(got))
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QWidget()
        side.setObjectName("menu")
        side.setStyleSheet(f"#menu {{ background: {P.SIDE}; border-right: 1px solid {P.LINE}; }}")
        side.setFixedWidth(248)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(8, 12, 8, 10)
        lay.setSpacing(2)
        back = button(" Sohbete dön", "quiet", 14, 36, "back")
        back.setStyleSheet(back.styleSheet() + "QPushButton { text-align: left; padding: 0 8px; }")
        back.clicked.connect(self.close_page)
        lay.addWidget(back)
        head = label("Ayarlar", 12, P.DIM)
        head.setContentsMargins(8, 16, 0, 4)
        lay.addWidget(head)
        self.buttons, group = {}, QButtonGroup(self)
        for key, name in SECTIONS:
            b = button(name, "quiet", 14, 34)
            b.setCheckable(True)
            b.setStyleSheet(b.styleSheet() + f"QPushButton {{ text-align: left; padding: 0 10px; }} QPushButton:checked {{ background: {P.HOVER}; color: {P.TEXT}; }}")
            b.clicked.connect(lambda _c, k=key: self.show_section(k))
            group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
        lay.addStretch(1)
        outer.addWidget(side)
        body = QWidget()
        wide = QHBoxLayout(body)
        wide.setContentsMargins(28, 0, 28, 40)
        column = QWidget()
        column.setMaximumWidth(700)
        self.lay = QVBoxLayout(column)
        self.lay.setContentsMargins(0, 26, 0, 0)
        self.lay.setSpacing(0)
        wide.addStretch(1)
        wide.addWidget(column, 1000)
        wide.addStretch(1)
        self.area = plain_scroll(body)
        outer.addWidget(self.area, 1)
        self.show_section(section)

    def close_page(self):
        self._gone = True
        self._stop.set()
        self.closed.emit()

    def show_section(self, key: str) -> None:
        self._stop.set()
        self._stop = threading.Event()
        self.section = key
        self.buttons[key].setChecked(True)
        clear(self.lay)
        self.lay.addWidget(label(dict(SECTIONS)[key], 24, P.TEXT))
        self.lay.addSpacing(14)
        getattr(self, "_" + key)()
        self.lay.addStretch(1)
        self.area.verticalScrollBar().setValue(0)

    # ── pieces ────────────────────────────────────────────────────────────
    def beside(self, work, then) -> None:
        """Do `work` off the window's thread; then(result) back on it, if the page is still as it was. A failure arrives as the exception."""
        here = self._stop                                    # a new one each time a section is laid: the same section opened anew has other rows

        def go():
            try:
                got = work()
            except Exception as exc:                         # noqa: BLE001 - shown on the page
                got = exc
            try:
                self.done.emit(lambda g: then(g) if self._stop is here else None, got)
            except RuntimeError:                             # the page was closed meanwhile
                print("[KodAjani] ayarlar sayfası kapandı")
        threading.Thread(target=go, daemon=True, name="kod-ayar").start()

    def row(self, name: str, about: str, control=None, line: bool = True):
        w = QFrame()
        w.setObjectName("row")
        w.setStyleSheet(f"#row {{ background: transparent; border: none; border-bottom: {'1px solid ' + P.LINE if line else 'none'}; }}")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 13, 0, 13)
        lay.setSpacing(20)
        words = QVBoxLayout()
        words.setSpacing(3)
        words.addWidget(label(name, 15, P.TEXT, wrap=True))
        note = label(about, 13, P.DIM, wrap=True)
        if not about:                                        # never setVisible(True) here: without a parent yet it would open as a window of its own
            note.hide()
        words.addWidget(note)
        lay.addLayout(words, 1)
        for c in control if isinstance(control, (list, tuple)) else [control] if control is not None else []:
            lay.addWidget(c, 0, Qt.AlignmentFlag.AlignVCenter)
        self.lay.addWidget(w)
        return note

    def head(self, text: str) -> None:
        w = label(text, 16, P.TEXT, 500)
        w.setContentsMargins(0, 24, 0, 2)
        self.lay.addWidget(w)

    def say(self, text: str, colour=None):
        w = label(text, 13, colour or P.DIM, wrap=True)
        w.setContentsMargins(0, 8, 0, 4)
        self.lay.addWidget(w)
        return w

    def switch(self, key: str, name: str, about: str) -> None:
        s = Switch(self.settings[key], name)
        s.toggled.connect(lambda on: self.settings.set(**{key: on}))
        self.row(name, about, s)

    def choice(self, key: str, name: str, about: str, options: dict, then=None) -> None:
        """A row whose value is picked from a small menu."""
        b = button(" ", "plain", 14, 34)
        b.setIcon(icon("down", P.DIM, 13))
        b.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        now = self.settings[key]
        b.setText(options.get(now, str(now)) + " ")

        def pick(value):
            self.settings.set(**{key: value})
            b.setText(options[value] + " ")
            if then:
                then(value)

        def drop():
            m = menu(self)
            for value, text in options.items():
                m.addAction(text + ("\t✓" if value == self.settings[key] else ""), lambda v=value: pick(v))
            m.popup(b.mapToGlobal(b.rect().bottomLeft()))
        b.clicked.connect(drop)
        self.row(name, about, b)

    @staticmethod
    def field(hint: str, text: str = "", secret: bool = False) -> QLineEdit:
        w = QLineEdit(text)
        w.setPlaceholderText(hint)
        w.setFont(font(14))
        w.setFixedHeight(38)
        w.setStyleSheet(field_css())
        if secret:
            w.setEchoMode(QLineEdit.EchoMode.Password)
        return w

    def line(self, *widgets, stretch: int = 0) -> None:
        holder = QWidget()
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(0, 8, 0, 4)
        lay.setSpacing(8)
        for i, w in enumerate(widgets):
            lay.addWidget(w, 1 if i == stretch else 0)
        self.lay.addWidget(holder)

    def press(self, text, fn, kind="plain") -> QPushButton:
        b = button(text, kind, 14, 34)
        b.clicked.connect(lambda: fn())
        return b

    def sure(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes

    # ── Genel ─────────────────────────────────────────────────────────────
    def _genel(self):
        self.choice("theme", "Tema", "", {"koyu": "Koyu", "acik": "Açık", "sistem": "Bilgisayarınki"}, lambda _v: self.relook.emit())
        self.choice("text_size", "Yazı boyutu", "", {90: "Küçük", 100: "Normal", 115: "Büyük", 130: "Çok büyük"}, lambda _v: self.relook.emit())
        self.switch("enter_sends", "Enter ile gönder", "Kapalıyken Enter alt satıra geçer, Ctrl+Enter gönderir.")
        self.switch("notify", "İş bitince haber ver", "Pencere arkadayken görev çubuğunda yanıp söner; izin beklediğinde de.")
        self.head("Site ve oyun")
        self.choice("designer", "Baştan istenen siteyi ve oyunu kim yapsın?", "Arena senin Chrome'unda iki güçlü modele aynı anda yaptırır; isteğin arena.ai'ye gider. ‘Gemini ile yap’ dersen Gemini yapar.",
                    {"arena": "Arena", "own": "Kod Ajanı'nın modelleri"})
        self.switch("design_code", "Tasarımın altında kodunu göster", "")
        self.head("Editör")
        self.switch("ide", "Editörle aç", "Dosyalar, editör ve terminal sohbetin yanında durur (Ctrl+E).")
        self.switch("autosave", "Otomatik kaydet", "Yazmayı bırakınca dosya kaydedilir. Kapalıyken Ctrl+S.")
        self.switch("minimap", "Mini harita", "Dosyanın küçük görünümü sağda durur.")
        self.switch("wrap", "Uzun satırları alta kaydır", "")
        self.choice("editor_size", "Kod yazısının boyu", "", {n: f"{n} px" for n in (12, 13, 14, 15, 16, 18, 20)})
        self.head("Açılış")
        self.switch("reopen", "Açılışta son sohbetten sürdür", "Kapalıyken boş bir sayfayla başlar.")

    # ── Kişiselleştirme ───────────────────────────────────────────────────
    def _kisisel(self):
        for key, name, hint in (("about_me", "Ajan senin hakkında ne bilsin?", "Örn. Mimarım, kod bilmem. Projelerim çoğunlukla metraj ve web sayfası."),
                                ("how", "Nasıl çalışsın?", "Örn. Hep Türkçe yorum yaz. Python kullan. Bitince nasıl açacağımı söyle.")):
            self.head(name)
            box = QPlainTextEdit(self.settings[key])
            box.setPlaceholderText(hint)
            box.setFont(font(14))
            box.setFixedHeight(96)
            box.setTabChangesFocus(True)
            box.setStyleSheet(field_css("QPlainTextEdit"))
            box.textChanged.connect(lambda k=key, b=box: self.settings.set(**{k: b.toPlainText()[:4000]}))
            self.lay.addSpacing(6)
            self.lay.addWidget(box)
        self.lay.addSpacing(10)
        self.choice("style", "Yanıt tarzı", "", {k: v[0] for k, v in STYLES.items()})
        self.switch("plain_end", "Sonucu anlaşılır yazsın", "Kapanış mesajı çok kısa ya da teknik kaldıysa ajan onu gündelik Türkçeyle bir kez daha yazar: ne oldu, nasıl denedi, ne eksik. Bir istek daha harcar.")
        self.switch("memory", "Hafıza", "“Bunu hatırla” dediğin şeyler sonraki sohbetlerde de geçerli olur.")
        notes = self.settings["notes"]
        self.head("Hatırladıkları")
        if not notes:
            self.say("Henüz bir şey yok.")
        for n in notes:
            self.row(n, "", self.press("Unut", lambda n=n: (self.settings.set(notes=[x for x in self.settings["notes"] if x != n]), self.show_section("kisisel")), "quiet"))
        add = self.field("Sen de ekleyebilirsin")
        keep = lambda: add.text().strip() and (self.settings.remember(add.text()), self.show_section("kisisel"))      # noqa: E731
        add.returnPressed.connect(keep)
        self.line(add, self.press("Ekle", keep))

    # ── Modeller ──────────────────────────────────────────────────────────
    def _modeller(self):
        from code_chat.view import model_name
        did = self.usage.did()
        names, resting, off = self.view.names, self.usage.resting(), set(self.settings["off"])
        options = {"": "Otomatik", **{n: model_name(n)[0] for n in names}}
        self.choice("model", "Yeni sohbetlerin modeli", "Otomatikte aşağıdaki sırayla en iyisi denenir; yanıt vermezse sıradaki sürdürür.", options, lambda v: self.view.fresh() and self.view._set_model(v))
        self.switch("by_task", "İşe göre model", "Otomatikte resim için gören, kısa soru için hızlı, çok uzun sohbet için uzun hafızalı model öne alınır.")
        self.switch("second_look", "İkinci göz", "Büyük değişiklikleri başka bir model de okur. Biraz yavaşlatır, bir istek daha harcar.")
        self.head("Kullanılabilir modeller")
        if not names:
            self.say("Henüz yok. Aşağıya ücretsiz bir anahtar ekle.")
        for n in names:
            what, who = model_name(n)
            r = resting.get(n)
            rests = (f" · {engine.wire.trouble(r['why'])[0]}; {_left(r['until'])} sonra yeniden sıraya girer" if r else "")
            s = Switch(n not in off, what)
            s.toggled.connect(lambda on, n=n: self.settings.set(off=sorted(set(self.settings["off"]) - {n} if on else set(self.settings["off"]) | {n})))
            d = did.get(n) or {}
            plain, holder = who + (" · resim görür" if engine.wire.sees(n) else "") + (f" · {d['ok']} yanıt" + (f", {d['bad']} kez yanıt vermedi" if d["bad"] else "") + (f", ortalama {d['secs']:.0f} sn" if d["secs"] else "") if d else ""), []
            t = self.press("Dene", lambda n=n, h=holder: self._try(n, *h), "quiet")
            holder += [self.row(what, plain + rests, [t, s]), t, plain]
        self.head("Anahtarlar")
        self.say("NVIDIA, Groq, Cloudflare, OpenRouter ve FreeLLMAPI anahtarları FRIDAY → Ayarlar → Zekâ'da girilir; oradakiler burada kendiliğinden görünür.")

    def _try(self, name, note, b, about):
        b.setEnabled(False)
        note.setText("Deneniyor…")
        began = time.monotonic()

        def work():
            agent = engine.load_agent()
            plain = agent._http_json
            agent._http_json = lambda url, body, headers, timeout=180: plain(url, body, headers, min(timeout, 60))      # a try, not a job
            if "freellmapi" in name:
                from core import freellmapi
                if not freellmapi.running():
                    said = engine.wake_freellmapi(20)
                    if not freellmapi.running():
                        raise RuntimeError("FreeLLMAPI programı kapalı ve bu bilgisayarda bulunamadı. Kurulu değilse bu modeli yandaki düğmeden kapat" if "bulunamadı" in said else
                                           f"FreeLLMAPI programı kapalı ({said}). Başlat menüsünden aç, sonra yeniden dene")
            brain = next(x for x in (self.view._brains() if self.view._brains else agent.brains()) if x.name == name)
            return brain.turn([{"role": "user", "text": "Araç çağırma. Yalnız 'hazır' yaz."}])

        def then(got):
            b.setEnabled(True)
            if isinstance(got, Exception):
                why, rest = engine.wire.trouble(got)
                if rest:
                    self.usage.rest(name, why, rest)
                note.setText(f"{about} · yanıt vermedi: {why}")
            else:
                self.usage.wake(name)
                note.setText(f"{about} · çalışıyor, {time.monotonic() - began:.1f} sn")
        self.beside(work, then)

    # ── Proje hafızası ────────────────────────────────────────────────────
    def _proje(self):
        from code_chat.memory import KINDS, Memory
        self.switch("project_memory", "Proje hafızasını kullan", "Ajan kararları, bilinen hataları ve yaptığı işleri proje proje not eder; yeni sohbette yalnız işe uyanları okur.")
        self.switch("map", "Proje haritasını kullan", "Her işin başında projenin kısa haritası ve ilgili dosyaların adları modele verilir.")
        s = self.view.session
        if s is None:
            self.say("Bir proje açınca kayıtları burada görünür.")
            return
        m = Memory(s.folder, self.view.store.parent)
        notes = m.all()
        self.head(s.folder.name)
        again = lambda: self.show_section("proje")                                                             # noqa: E731

        def write(kind="bilgi"):
            text, ok = QInputDialog.getText(self, "Yeni kayıt", "Bu proje hakkında ne hatırlansın?")
            if ok and text.strip():
                self.view.tell(m.add(text, kind))
                again()

        def fix(n):
            text, ok = QInputDialog.getText(self, "Düzelt", KINDS[n["kind"]], text=n["text"])
            if ok and text.strip():
                m.fix(n["id"], text)
                again()

        def wipe():
            if QMessageBox.question(self, "Proje hafızası", f"{s.folder.name} projesinin bütün kayıtları silinsin mi?") == QMessageBox.StandardButton.Yes:
                m.clear()
                again()
        self.row("Kayıt ekle", "", self.press("Ekle…", write))
        if not notes:
            self.say("Henüz kayıt yok.")
        for n in reversed(notes):
            self.row(n["text"], f"{KINDS[n['kind']]} · {time.strftime('%d.%m.%Y', time.localtime(n['at']))}", [self.press("Düzelt…", lambda n=n: fix(n), "quiet"), self.press("Sil", lambda n=n: (m.forget(n["id"]), again()), "quiet")])
        if notes:
            self.row("Hepsini sil", "Proje dosyalarına dokunulmaz.", self.press("Sil…", wipe))

    # ── Kullanım ve limitler ──────────────────────────────────────────────
    def _limitler(self):
        limit, today = self.settings["day_limit"], self.usage.today()
        self.row("Bugün", f"{number(today)} istek" + (f", sınırın {number(limit)}" if limit else ""), None)
        self.lay.addSpacing(8)
        self.lay.addWidget(Bars(self.usage.by_day()))
        resting = self.usage.resting()
        if resting:
            self.head("Şimdilik arkaya alınan modeller")
            for m, r in resting.items():
                self.row(m, f"{engine.wire.trouble(r['why'])[0]}. {_left(r['until'])} sonra yeniden sıraya girer.",
                         self.press("Şimdi dene", lambda m=m: (self.usage.wake(m), self.show_section("limitler")), "quiet"))
        self.head("Son 7 gün")
        rows = self.usage.table(7)
        if not rows:
            self.say("Henüz kullanım yok.")
        for m, n, i, o, about in rows:
            self.row(m, f"{number(n)} istek · {'yaklaşık ' if about else ''}{number(i)} giren, {number(o)} çıkan token")
        self.say("Bu sayılar bu bilgisayarda tutulur. Ücretsiz sağlayıcılar kalan hakkını bildirmiyor; o yüzden burada kalan hak yazmaz, sınıra gelince model kendisi söyler.")
        self.head("Senin sınırların")
        self.choice("day_limit", "Günlük istek sınırı", "Dolunca ajan durur ve söyler.", {0: "Sınırsız", 50: "50", 100: "100", 250: "250", 500: "500", 1000: "1.000"})
        self.choice("wait_models", "Modeller dolunca beklesin", "Bütün ücretsiz modeller o an dolu ya da internet kopuksa iş bırakılmaz; bu süre içinde açılınca kendiliğinden sürer.", {0: "Beklemesin", 5: "5 dakika", 20: "20 dakika", 60: "1 saat"})
        self.choice("max_steps", "Bir işte en çok adım", "Dolunca “devam et” dersen sürer.", {30: "30", 80: "80", 150: "150", 300: "300"})
        self.choice("command_seconds", "Bir komut en çok ne kadar sürsün", "", {60: "1 dakika", 120: "2 dakika", 300: "5 dakika", 600: "10 dakika"})

    # ── Bağlam ────────────────────────────────────────────────────────────
    def _baglam(self):
        self.say("Bağlam, modelin bu sohbetten aklında tuttuğu her şeydir: mesajların, okuduğu dosyalar, komut çıktıları.")
        s = self.view.session
        if s and s.history:
            note = self.row("Bu sohbet", f"%{s.context()} dolu", None)
            note.parentWidget().layout().addWidget(self.press("Şimdi özetle", lambda: note.setText(s.compact())))
        self.choice("context", "Bağlam boyu", "Büyüdükçe daha çoğunu hatırlar, daha yavaş ve daha çok token harcar. Küçük modeller büyük bağlamı almayabilir.", CONTEXTS)
        self.switch("rules", "Projenin kurallarını oku", "Klasördeki AGENTS.md, CLAUDE.md gibi dosyaları her işte dikkate alır.")
        self.row("Dolunca", "En eski adımlar kendiliğinden özetlenir; ilk isteğin ve son adımlar olduğu gibi kalır.", None)
        self.row("Dosya göstermek", "Yazı kutusunda @ yaz, projedeki dosyayı seç.", None, line=False)

    # ── İzinler ───────────────────────────────────────────────────────────
    def _izinler(self):
        self.choice("mode", "Yeni sohbetlerin izni", "Tam yetki yalnız sohbetin içinde açılır ve o sohbetle biter.",
                    {k: engine.MODES[k] for k in (engine.EDITS, engine.ASK, engine.PLAN)}, lambda v: self.view.fresh() and self.view._set_mode(v))
        from code_chat import proof
        self.choice("own_test", "Kendi işini denesin", "Kod yazınca bitti demeden önce gerçekten dener: sayfada düğmelere basar, pencereli programı ekranda fareyle kullanır, konsolda konuşur; hata varsa düzeltir. Fareyi almadan 5 saniye önce haber verir, "
                    "sen bilgisayarı kullanıyorsan bekler. Ekran görüntüsü, ekranı yorumlayan modele gider. Başka yerden gelen projede ilk seferde sorar; kurma, gönderme, silme ve satın alma hep sorulur.", proof.MODES)
        self.switch("instant_check", "Yazarken denetle", "Her dosya yazıldığı anda çalışmasını engelleyecek hatalara bakılır ve ajana söylenir (Python, JavaScript, sayfa içindeki betikler, JSON).")
        self.switch("format", "Projenin biçimlendiricisini kullan", "Projede ruff, black, prettier, gofmt ya da rustfmt ayarlıysa yazılan dosya onun biçimine sokulur. Ayarlı değilse dokunulmaz.")
        self.head("Sormadan çalışsın")
        self.say("Buradaki programlar hiçbir sohbette sorulmaz. Örn. python, npm test, git commit.")
        for a in self.settings["allowed"]:
            self.row(a, "", self.press("Kaldır", lambda a=a: (self.settings.set(allowed=[x for x in self.settings["allowed"] if x != a]), self.show_section("izinler")), "quiet"))
        add = self.field("Program adı")
        note = self.say("")
        self.lay.removeWidget(note)

        def keep():
            a = " ".join(add.text().lower().split())
            if not a:
                return
            words = a.split()
            if a == "git push" or words[0] == "gh":
                note.setText("GitHub'a gönderen işler her seferinde sorulur.")
            elif len(words) > 2 or not engine.allowed_name(words):
                note.setText("Bu ad listeye alınamaz; yalnız bilinen derleme, test ve çalıştırma programları olur.")
            else:
                self.settings.set(allowed=sorted({*self.settings["allowed"], a}))
                self.show_section("izinler")
        add.returnPressed.connect(keep)
        self.line(add, self.press("Ekle", keep))
        self.lay.addWidget(note)
        self.head("Kurallar")
        self.say("Bir adıma ayrıca izin ver, sordur ya da yasakla. Yasak her zaman üstündür. Edit ve Read kuralı ajanın dosya araçlarını kapatır; bir komutun aynı dosyaya dokunmasını da istemiyorsan o komuta ayrıca Bash kuralı yaz. Örn. Bash(npm test:*), Edit(src/**), Read(gizli/**), WebFetch(domain:ornek.com)")
        names = {"rules_deny": "Yasak", "rules_ask": "Hep sor", "rules_allow": "Sormadan"}
        for key, name in names.items():
            for r in self.settings[key]:
                self.row(r, name, self.press("Kaldır", lambda k=key, r=r: (self.settings.set(**{k: [x for x in self.settings[k] if x != r]}), self.show_section("izinler")), "quiet"))
        rule, said = self.field("Bash(npm test:*)"), self.say("")
        self.lay.removeWidget(said)

        def put(key):
            from code_chat.project import problem
            r = rule.text().strip()
            why = problem(r) if r else ""
            if why:
                said.setText(why)
            elif r:
                self.settings.set(**{key: list(dict.fromkeys([*self.settings[key], r]))})
                self.show_section("izinler")
        self.line(rule, *(self.press(name, lambda k=key: put(k)) for key, name in names.items()))
        self.lay.addWidget(said)
        self.head("Hiç değişmeyenler")
        for a, b in (("GitHub'a gönderme ve bağlantılar", "Tam yetkide de her seferinde sorulur."), ("Gizli dosyalar", ".env, anahtar ve şifre dosyaları okunmaz, modele gitmez."),
                     ("Klasörün dışı", "Dosyaları yalnız seçtiğin proje klasöründe yazar. Kabuk komutu dışarı uzanıyorsa Tam yetkide de sorulur."),
                     ("Dikkat isteyen kabuk komutları", "Silen, gönderen, program kuran, ayar değiştiren ya da program kapatan komut her seferinde sorulur. Disk biçimlendirme, korumayı kapatma ve kayıtlı şifrelere bakma kapalıdır."),
                     ("Ekran, fare ve klavye", "Her sohbette ilk kullanımda sorulur. Şifre ve kart numarası yazılmaz; fareyi oynatınca bırakır."), ("Geri dönüşü olmayan git komutları", "Zorla gönderme, reset, dal silme kapalıdır.")):
            self.row(a, b, None)

    # ── Kancalar ──────────────────────────────────────────────────────────
    def _project(self):
        from code_chat.project import Project
        return Project(self.view.session.folder if self.view.session else self.view.store.parent, self.view.store.parent)

    def _kancalar(self):
        from code_chat.project import SAMPLE
        p, file = self._project(), self.view.store.parent / "kancalar.json"
        self.say("Kanca, ajanın adımlarından önce ya da sonra kendiliğinden çalışan komuttur: her düzenlemeden sonra biçimlendirme, belli bir komutu durdurma gibi. Claude Code'un ayar biçimi kullanılır; "
                 "2 ile biten kanca adımı durdurur ve yazdığı ajana gider. Olaylar: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, Stop.")

        def edit():
            if not file.is_file():
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(SAMPLE, encoding="utf-8")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(file)))
        self.row("Senin kancaların", "Her projede geçerli. Dosya boşsa örnekle açılır.", self.press("Dosyayı aç", edit))

        def shown(rows):
            for h in rows:
                self.row(h["command"], " · ".join(x for x in (h["event"], h["matcher"], f"en çok {h['timeout']} sn") if x), None)
        shown(p.my_hooks)
        if self.view.session and p.wants:
            self.head(f"{p.folder.name} projesinin istedikleri")
            self.say("Bunlar projeyle birlikte geldi. Komutları okuyup anlamadan güvenme: bilgisayarında senin yetkinle çalışırlar. Dosya değişirse güven düşer.", None if p.trusted else P.NUMBER)
            shown(p.their_hooks)
            for r in p.theirs["allow"]:
                self.row(r, "Sormadan yapmak istiyor", None)
            self.row("Güvenildi" if p.trusted else "Güvenilmedi, geçersiz", "", self.press("Güveni kaldır" if p.trusted else "Okudum, güveniyorum", lambda: (p.trust(not p.trusted), self.show_section("kancalar"))))

    # ── Uzman ajanlar ─────────────────────────────────────────────────────
    def _ajanlar(self):
        from code_chat.crew import ROLES
        room = self.view.store.parent / "ajanlar"
        self.say("Ajan büyük işi bunlara aynı anda böler. Kendi uzmanını bir .md dosyasıyla eklersin: üstte name, description, tools; altında ona söyleyeceğin. Projedeki .claude/agents klasörü de okunur.")

        def new():
            name, ok = QInputDialog.getText(self, "Yeni ajan", "Adı (örn. mimari-cizim)")
            if ok and name.strip():
                from code_chat.extras import _name
                f = room / (_name(name) + ".md")
                room.mkdir(parents=True, exist_ok=True)
                if not f.exists():
                    f.write_text(f"---\nname: {_name(name)}\ndescription: Ne zaman kullanılacağı\ntools: Read, Grep, Glob\n---\nSen … uzmanısın. Şunlara dikkat et:\n", encoding="utf-8")
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(f)))
                self.show_section("ajanlar")

        def gone(f):
            if self.sure("Ajan", f"{f.stem} silinsin mi?"):
                f.unlink(missing_ok=True)
                self.show_section("ajanlar")
        self.row("Kendi ajanını ekle", "tools satırında Write ya da Edit varsa dosya yazabilir (projenin kopyasında).", self.press("Ekle…", new))
        for k, a in self._project().agents().items():
            self.row(k, a["about"] + (" · projeden" if a["where"] == "proje" else "") + (" · yazar" if a["writes"] else " · yalnız okur"),
                     [self.press("Aç", lambda f=a["path"]: QDesktopServices.openUrl(QUrl.fromLocalFile(str(f))), "quiet"), *([self.press("Sil", lambda f=a["path"]: gone(f), "quiet")] if a["where"] == "senin" else [])])
        self.head("Hazır olanlar")
        for k, (name, writes, duty) in ROLES.items():
            self.row(name, duty + (" · yazar" if writes else " · yalnız okur"), None)

    # ── GitHub ────────────────────────────────────────────────────────────
    def _github(self):
        self.note = self.say("Bakılıyor…")
        self.beside(lambda: (github.state(), github.identity()), self._github_known)

    def _github_known(self, got):
        self.lay.removeWidget(self.note)
        self.note.deleteLater()
        at = self.lay.takeAt(self.lay.count() - 1)                       # the stretch goes back to the end below
        del at
        if isinstance(got, Exception):
            self.say(f"GitHub durumu okunamadı: {got}")
            self.lay.addStretch(1)
            return
        state, who = got
        if not state["git"] or not state["gh"]:
            command = " ; ".join(c for c, there in (("winget install --id Git.Git", state["git"]), (github.INSTALL, state["gh"])) if not there)
            copy = self.press("Komutu kopyala", lambda: QApplication.clipboard().setText(command))
            self.row("Önce kurulacak", f"PowerShell'e yapıştır: {command}\nKurulunca bu sayfayı yeniden aç.", copy)
        elif not state["user"]:
            self.connect_btn = self.press("Bağlan", self._connect, "main")
            self.link_note = self.row("GitHub hesabı", "Bağlı değil. Giriş GitHub'ın kendi sayfasında yapılır; şifren buraya yazılmaz.", self.connect_btn)
        else:
            self.row("GitHub hesabı", f"{state['user']} olarak bağlı", self.press("Bağlantıyı kes", lambda: self._disconnect(state["user"]), "quiet"))
            self.row("Ajan neler yapabilir", "Kaydet (commit), yeni dal aç, gönder (push), çekme isteği aç, sorunları ve kontrolleri oku. Göndermeden önce her seferinde sorar.", None)
            self.repo_row = self.row("Depoyu aç", "Bilgisayara indirir ve bir sohbette açar.", None)
            find = self.field("Depolarında ara")
            self.line(find)
            self.repo_box = QVBoxLayout()
            holder = QWidget()
            holder.setLayout(self.repo_box)
            self.repo_box.setContentsMargins(0, 0, 0, 0)
            self.repo_box.setSpacing(0)
            self.lay.addWidget(holder)
            self.repos = []
            find.textChanged.connect(self._repos_shown)
            self.find = find
            self.repo_row.setText("Depoların okunuyor…")
            self.beside(github.repos, self._repos_known)
        if state["git"]:
            self.head("Kayıtlarda görünen ad")
            self.say("Git her kaydın yanına bu adı ve e-postayı yazar; herkese açık depolarda görünür.")
            name, mail = self.field("Ad", who[0]), self.field("E-posta", who[1])
            note = self.say("")
            self.lay.removeWidget(note)

            def keep():
                self.beside(lambda: github.set_identity(name.text(), mail.text()), lambda g: note.setText(str(g) if isinstance(g, Exception) else "Kaydedildi."))
            self.line(name, mail, self.press("Kaydet", keep), stretch=1)
            self.lay.addWidget(note)
        self.lay.addStretch(1)

    def _connect(self):
        stop = self._stop

        def tell(code, address):
            self.done.emit(lambda _g: self._code(code, address) if self._stop is stop else None, None)
        self.connect_btn.setEnabled(False)
        self.link_note.setText("GitHub'dan kod isteniyor…")
        self.beside(lambda: github.connect(tell, stop), self._connected)

    def _code(self, code, address):
        QApplication.clipboard().setText(code)
        self.link_note.setText(f"Açılan GitHub sayfasına şu kodu yaz: {code}\nKod kopyalandı, yapıştırman yeter. Onaylayınca burası kendiliğinden bağlanır.")
        QDesktopServices.openUrl(QUrl(address))

    def _connected(self, got):
        if isinstance(got, Exception):
            self.connect_btn.setEnabled(True)
            self.link_note.setText(f"Bağlanamadı: {got}")
        else:
            self.show_section("github")

    def _disconnect(self, user):
        if self.sure("GitHub", f"{user} hesabının bağlantısı kesilsin mi? FRIDAY'in GitHub işleri de durur."):
            self.beside(lambda: github.disconnect(user), lambda g: QMessageBox.warning(self, "GitHub", str(g)) if isinstance(g, Exception) else self.show_section("github"))

    def _repos_known(self, got):
        if isinstance(got, Exception):
            self.repo_row.setText(f"Depolar okunamadı: {got}")
            return
        self.repos = got
        self.repo_row.setText("Bilgisayara indirir ve bir sohbette açar." if got else "Bu hesapta depo yok.")
        self._repos_shown()

    def _repos_shown(self, *_a):
        clear(self.repo_box)
        want = self.find.text().lower()
        for r in [r for r in self.repos if want in r["name"].lower()][:12]:
            b = self.press("Aç", lambda n=r["name"]: self._bring(n))
            keep, self.lay = self.lay, self.repo_box
            self.row(r["name"], ("Gizli" if r["private"] else "Herkese açık") + (" · " + shorten(r["about"], font(13), 420) if r["about"] else ""), b)
            self.lay = keep

    def _bring(self, name):
        from core.identity import projects_home
        self.repo_row.setText(f"{name} indiriliyor…")
        self.beside(lambda: github.clone(name, projects_home()),
                    lambda g: self.repo_row.setText(f"İndirilemedi: {g}") if isinstance(g, Exception) else (self.opened.emit(str(g)), self.close_page()))

    # ── Eklentiler ────────────────────────────────────────────────────────
    def _eklentiler(self):
        skills, project = self.view._skills(), self.view.session.folder if self.view.session else None
        self.say("Ajana bir işi nasıl yapacağını öğreten yönergeler. SKILL.md biçimindeki eklentiler de olur. Yazı kutusunda / ile seçilir; ajan uygun gördüğünü kendisi de okur.")

        def add(source):
            if source:
                try:
                    skills.add(source)
                except (extras.CannotRead, OSError) as exc:
                    QMessageBox.information(self, "Eklenti", str(exc))
                self.show_section("eklentiler")

        def gone(name):
            if self.sure("Eklenti", f"/{name} silinsin mi?"):
                skills.remove(name)
                self.show_section("eklentiler")
        self.row("Eklenti ekle", "Klasör, .md, .zip ya da .skill", [
            self.press("Dosyadan", lambda: add(QFileDialog.getOpenFileName(self, "Eklenti seç", "", "Eklenti (*.md *.zip *.skill)")[0])),
            self.press("Klasörden", lambda: add(QFileDialog.getExistingDirectory(self, "İçinde SKILL.md olan klasör")))])
        self.head("GitHub'dan")
        repo = self.field("sahip/depo")
        self.line(repo, self.press("Bak", lambda: repo.text().strip() and self.view.skills_from_github(repo.text().strip())))
        for name, about in extras.KNOWN:
            self.row(name, about, self.press("Bak", lambda n=name: self.view.skills_from_github(n)))
        self.head("Eklentilerin")
        for s in skills.all(project):
            sw = Switch(s["on"], s["name"])
            sw.toggled.connect(lambda on, n=s["name"]: skills.switch(n, on))
            self.row("/" + s["name"], s["about"] + (" · projeden" if s["where"] == "proje" else ""), [*([self.press("Sil", lambda n=s["name"]: gone(n), "quiet")] if s["where"] == "senin" else []), sw])

    # ── Bağlantılar ───────────────────────────────────────────────────────
    def _baglantilar(self):
        self.say("Ajanın kullanabildiği uygulamalar ve MCP sunucuları; FRIDAY'inkiyle aynı liste. Bir şey gönderen ya da değiştiren her araçtan önce sorulur.")
        rows = extras.connections()

        def gone(name):
            if self.sure("Bağlantı", f"{name} kaldırılsın mı? FRIDAY de kullanamaz."):
                from core import mcp_client
                mcp_client.remove(name)
                self.show_section("baglantilar")
        for c in rows:
            if c["kind"] == "mcp":
                self.row(c["name"], f"MCP · {c['tools']} araç", self.press("Kaldır", lambda n=c["name"]: gone(n), "quiet"))
            else:
                self.row(c["name"], "Bağlı", None)
        if not any(c["kind"] == "app" for c in rows):
            self.row("Gmail, Notion, Takvim ve diğer uygulamalar", "FRIDAY → Ayarlar'a Composio anahtarını ekleyince burada görünür.", None)
        self.head("MCP sunucusu ekle")
        name, where = self.field("Kısa ad"), self.field("Komut ya da https adresi, örn. npx -y paket@1.2.3")
        name.setFixedWidth(170)
        go = self.press("Bağla", lambda: self._link(name.text(), where.text().strip(), go, note), "main")
        self.line(name, where, go, stretch=1)
        note = self.say("")

    def _link(self, name, where, go, note):
        from core import mcp_client
        name = re.sub(r"[^\w-]+", "-", name.strip().lower()).strip("-")[:40]
        if not name or not where:
            note.setText("Bir ad ve komut ya da adres yaz.")
            return
        try:
            words = where.split()
            s = mcp_client.spec(url=where) if where.startswith(("http://", "https://")) else mcp_client.spec(words[0], words[1:])
        except mcp_client.McpError as exc:
            note.setText(f"Eklenemedi: {exc}.")
            return
        ask = QMessageBox(QMessageBox.Icon.Warning, "Bağlantı onayı", f"'{name}' eklensin mi?\n\n{mcp_client.shown(s)}\n\n"
                          "Bu, başka birinin yazdığı bir program ya da sitedir; senin yetkilerinle çalışır. Kaynağına güveniyorsan ekle.",
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        ask.setTextFormat(Qt.TextFormat.PlainText)
        ask.setDefaultButton(QMessageBox.StandardButton.No)
        if ask.exec() != QMessageBox.StandardButton.Yes:
            return
        go.setEnabled(False)
        note.setText("Bağlanıyor… İlk seferde indirme sürebilir.")

        def then(got):
            go.setEnabled(True)
            if isinstance(got, Exception):
                note.setText(f"{name} bağlanamadı: {str(got)[:300]}")
            else:
                self.show_section("baglantilar")
        self.beside(lambda: mcp_client.approve(name, s), then)

    # ── Veri ve gizlilik ──────────────────────────────────────────────────
    def _veri(self):
        store = self.view.store
        rows = engine.sessions(store)
        size = sum(f.stat().st_size for f in store.rglob("*") if f.is_file()) if store.is_dir() else 0
        self.row("Sohbetlerin", f"{len(rows)} sohbet, {size / 1_000_000:.1f} MB. Yalnız bu bilgisayarda durur.", self.press("Klasörü aç", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(store)))))
        self.row("Dışa aktar", "Bütün sohbetleri okunur yazı olarak bir zip dosyasına koyar.", self.press("Dışa aktar", self._export))
        self.choice("keep_days", "Eski sohbetleri kendiliğinden sil", "Proje dosyalarına dokunulmaz.", {0: "Silme", 30: "30 gün sonra", 90: "90 gün sonra", 365: "1 yıl sonra"})
        self.row("Bütün sohbetleri sil", "Geri alma kopyaları ve ekler de gider. Proje dosyaların kalır.", self.press("Hepsini sil", self._delete_all))
        self.row("Kullanım sayaçlarını sıfırla", "", self.press("Sıfırla", lambda: (self.usage.path.unlink(missing_ok=True), self.show_section("veri"))))
        self.head("Modellere ne gider?")
        self.say("Mesajların, eklediğin dosyalar ve ajanın okuduğu proje dosyaları seçili modelin sahibine (NVIDIA, Google gibi) gider. Ücretsiz sağlayıcılar bunları kendi modellerini "
                 "geliştirmek için kullanabilir. Müşteriye ait gizli bir projeyi bunlarla çalışma. Geçici sohbet bilgisayara kaydedilmez ama modele yine gider.")

    def _export(self):
        to = QFileDialog.getSaveFileName(self, "Dışa aktar", str(Path.home() / "kod-ajani-sohbetler.zip"), "Zip (*.zip)")[0]
        if to:
            self.beside(lambda: export(self.view.store, Path(to)), lambda g: QMessageBox.information(self, "Dışa aktar", f"Yapılamadı: {g}" if isinstance(g, Exception) else f"{g} sohbet kaydedildi."))

    def _delete_all(self):
        if hub.busy():
            QMessageBox.information(self, "Kod Ajanı", "Çalışan bir iş var; önce durdur.")
            return
        if not self.sure("Bütün sohbetleri sil", f"{len(engine.sessions(self.view.store))} sohbet kalıcı olarak silinsin mi? Bu geri alınamaz."):
            return
        self.view.forget_all()
        self.show_section("veri")

    # ── Kısayollar, Hakkında ──────────────────────────────────────────────
    def _zamanli(self):
        """What starts by itself, and when."""
        from code_chat import planned
        store = self.view.store
        self.say("Bir kod işi belli saatlerde kendiliğinden başlar ve yeni bir sohbet olur. FRIDAY açık olmalı; kapalıysa aynı gün açılınca yapılır. Sorulması gereken bir adım gelirse seni bekler.")
        for r in planned.rows(store):
            s = Switch(r["on"], r["text"][:60])
            s.toggled.connect(lambda on, i=r["id"]: planned.change(i, store, on=on))
            after = time.strftime("%d.%m %H:%M", time.localtime(planned.following(r))) if r["on"] else "kapalı"
            self.row(r["text"][:120], f"{planned.said(r)} · {Path(r['folder']).name} · sıradaki: {after}" + (time.strftime(" · son: %d.%m %H:%M", time.localtime(r["last"])) if r["last"] else ""),
                     [self.press("Sil", lambda i=r["id"]: (planned.remove(i, store), self.show_section("zamanli")), "quiet"), s])
        here = self.view.session.folder if self.view.session else None
        if here is None:
            self.say("Yeni bir iş eklemek için önce bir projenin sohbetini aç.")
            return
        words = self.field("hafta içi 09:00 testleri çalıştır, bozulanı düzelt")
        note = self.say("")
        self.lay.removeWidget(note)

        def keep():
            try:
                planned.add(words.text(), here, store)
            except (ValueError, OSError) as exc:
                note.setText(str(exc))
                return
            planned.start()
            self.show_section("zamanli")
        words.returnPressed.connect(keep)
        self.line(words, self.press("Ekle", keep))
        self.lay.addWidget(note)
        self.say(f"Eklenen iş {here.name} projesinde çalışır. Hafta sonu 10:00 …, pzt cum 18:30 … ya da 3 saatte bir … da yazabilirsin.")

    def _own_key(self, name: str, what: str, now: str) -> None:
        """One line whose keys can be pressed anew."""
        from PyQt6.QtGui import QKeySequence
        from PyQt6.QtWidgets import QKeySequenceEdit

        from code_chat import commands
        box = QKeySequenceEdit(QKeySequence(now))
        box.setFixedSize(170, 34)
        box.setMaximumSequenceLength(1)
        box.setClearButtonEnabled(True)
        inner = box.findChild(QLineEdit)
        inner.setPlaceholderText("Tuşa bas")
        inner.setMinimumHeight(34)
        inner.setStyleSheet(field_css())
        w = self.row(what, "", box)

        def done():
            wanted = box.keySequence().toString()
            own = dict(self.settings["keys"])
            if wanted == commands.keys(own)[name]:
                return
            why = commands.key_problem(name, wanted, own) if wanted else ""
            if why:
                self.key_note.setText(why)
                box.setKeySequence(QKeySequence(commands.keys(own)[name]))
                return
            self.settings.set(keys={**own, name: wanted})
            self.view.lay_keys()
            self.key_note.setText(f"{what}: {wanted or 'tuşu yok'}")
        box.editingFinished.connect(done)
        return w

    def _kisayollar(self):
        from code_chat import commands
        self.say("Kutuya tıkla ve yeni tuşa bas; hemen geçerli olur. Boşaltırsan tuşu kalmaz.")
        self.key_note = self.say("", P.NUMBER)
        for name, what, _usual in commands.OWN_KEYS:
            self._own_key(name, what, commands.keys(self.settings["keys"])[name])
        self.line(self.press("Hepsini eski hâline getir", lambda: (self.settings.set(keys={}), self.view.lay_keys(), self.show_section("kisayollar")), "quiet"))
        self.head("Değişmeyen tuşlar")
        enter = self.settings["enter_sends"]
        for name, keys in (("Gönder", "Enter" if enter else "Ctrl + Enter"), ("Alt satır", "Shift + Enter" if enter else "Enter"), ("Durdur", "Esc"),
                           ("Komutlar", "/"), ("Kendi komutunu çalıştır", "!"), ("İzin kipini değiştir", "Shift + Tab"), ("Eski mesajlar", "↑ ↓"), ("Ne kadar uğraşsın (kutu boşken)", "Shift + ↑ ↓"), ("Projedeki dosyayı göster", "@"), ("Resim yapıştır", "Ctrl + V"), ("Kaydet", "Ctrl + S"),
                           ("Dosyada bul ve değiştir", "Ctrl + F"), ("Tanıma git", "F12"), ("Kullanıldığı yerler", "Shift + F12"), ("Adını her yerde değiştir", "F2"), ("Seçili kod için ajana söyle", "Ctrl + K"),
                           ("Burayı tamamla", "Alt + \\"), ("Biçimlendir", "Shift + Alt + F"), ("Birden çok imleç", "Alt + tık, Ctrl + D")):
            self.row(name, "", label(keys, 14, P.SOFT, mono=True))

    def _hakkinda(self):
        self.row("Kod Ajanı", "FRIDAY'in kod yazan parçası. Açık modellerle çalışır; bir hesabı ve aboneliği yoktur.", None)
        folder = engine.data_dir()
        self.row("Ayar ve kayıt klasörü", str(folder), self.press("Aç", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))))
        log = folder / "hata.log"
        text = log.read_text(encoding="utf-8", errors="replace")[-20_000:] if log.is_file() else ""
        self.row("Hata kaydı", "Bir şey bozulursa bunu kopyalayıp gönderebilirsin." if text else "Kayıtlı hata yok.",
                 self.press("Kopyala", lambda: QApplication.clipboard().setText(text)) if text else None)


def written(data: dict) -> str:
    """One conversation as words to read."""
    out = [f"# {data.get('title') or 'Sohbet'}", "", f"Klasör: {data.get('folder', '')}", ""]
    for i in data.get("items") or []:
        if i["kind"] == "user":
            out += ["## Sen", "", i.get("text", ""), *(f"(ek: {f['name']})" for f in i.get("files") or []), ""]
        elif i["kind"] in ("assistant", "error", "notice"):
            out += ["## Kod Ajanı" if i["kind"] == "assistant" else "## Not", "", i.get("text", ""), ""]
        elif i["kind"] == "crew":
            out += [f"### {m['name']}\n\n{m['said']}\n" for m in i.get("members") or []]
        elif i["kind"] in ("design", "choice", "files"):
            said = i.get("text") or i.get("note") or ""
            what = {"design": f"Tasarım gösterildi: {i.get('path') or 'çalışan uygulama'}", "choice": "Soru", "files": "Verilen dosyalar: " + ", ".join(f["path"] for f in i.get("given") or [])}[i["kind"]]
            out += [f"- {what}" + (f" — {said}" if said else ""), ""]
        elif i["kind"] == "tool":
            out += [f"- {i['tool']}: {i.get('target', '')}", ""]
    return "\n".join(out)


def export(store: Path, to: Path) -> int:
    n, temp = 0, to.with_name(to.name + ".yaziliyor")
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
            for s in engine.sessions(store):
                data = json.loads(s["path"].read_text(encoding="utf-8"))
                name = re.sub(r"[^\w -]+", "", s["title"])[:50].strip() or "sohbet"
                z.writestr(f"{time.strftime('%Y-%m-%d', time.localtime(s['updated']))} {name} {s['id'][:4]}.md", written(data))
                n += 1
        os.replace(temp, to)
    finally:
        temp.unlink(missing_ok=True)
    return n


def tidy(store: Path, days: int) -> int:
    """Take away conversations nobody touched for so long. 0 keeps everything."""
    n = 0
    for s in engine.sessions(store) if days > 0 else ():
        if time.time() - s["updated"] > days * 86400 and not hub.get(s["id"]):
            s["path"].unlink(missing_ok=True)
            for tail in (".geri", ".ekler"):
                shutil.rmtree(store / (s["id"] + tail), ignore_errors=True)
            n += 1
    return n
