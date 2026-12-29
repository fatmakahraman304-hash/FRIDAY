"""The screen of Kod Ajanı: conversations on the left, the talk in the middle, the changed files on the right when asked for.

`CodeChatView` is one plain QWidget: FRIDAY's window shows it inside itself, `__main__.py` shows it alone. Everything the engine
reports arrives through one signal, on the Qt thread. How it looks is in look.py.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import weakref
from pathlib import Path

from PyQt6.QtCore import QBuffer, QEvent, QIODevice, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (QColor, QDesktopServices, QFontMetrics, QIcon, QImage, QKeySequence, QPainter, QPixmap, QShortcut, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat,
                         QTextOption)
from PyQt6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
                             QScrollArea, QSizePolicy, QSplitter, QVBoxLayout, QWidget)

from code_chat import arena, commands, control, engine, extras, hub, index, studio
from code_chat.settings import Settings, Usage
from code_chat.wire import model_name
from code_chat.look import (MONO, CodeBox, P, Waiting, button, clear, code_html, copier, diff_html, font, glyph_button, icon, label, menu, plain_html,
                            plain_scroll, round_css, scroll_css, shorten, wear)
from code_chat.preview import Preview, verdicts
from code_chat.git_side import GitSide
from code_chat.steer import CardRows, Steer, feedback
from code_chat.workbench import Bench, Explorer, Finder, Once

SHOWN = 250                       # rows of a long conversation drawn at once
READ_WIDTH = 760
# what a step is called while it runs, when it is over, and in the summary of many: "3 dosya okudu"
STEPS = {"read_file": ("okuyor", "Okudu", "{} dosya okudu", "file"), "list_files": ("klasöre bakıyor", "Klasöre baktı", "klasöre baktı", "folder"),
         "search": ("arıyor", "Aradı", "{} arama yaptı", "search"), "fetch_url": ("sayfayı okuyor", "Sayfayı okudu", "{} sayfa okudu", "search"),
         "write_file": ("yazıyor", "Yazdı", "{} dosya yazdı", "write"), "edit_file": ("düzenliyor", "Düzenledi", "{} düzenleme yaptı", "write"),
         "run": ("çalıştırıyor", "Çalıştırdı", "{} komut çalıştırdı", "terminal"), "review_changes": ("farkı okuyor", "Farkı okudu", "farkı okudu", "file"),
         "use_skill": ("eklentiyi okuyor", "Eklentiyi okudu", "{} eklenti okudu", "file"), "read_attachment": ("eki okuyor", "Eki okudu", "{} ek okudu", "file"),
         "save_attachment": ("eki projeye koyuyor", "Eki projeye koydu", "{} eki projeye koydu", "file"),
         "remember": ("not alıyor", "Hatırlayacak", "{} şeyi hatırlayacak", "check"),
         "find_connected_tools": ("bağlantılara bakıyor", "Bağlantılara baktı", "bağlantılara baktı", "link"),
         "project_map": ("projeyi inceliyor", "Projeyi inceledi", "projeyi inceledi", "folder"), "find_symbol": ("kodda arıyor", "Kodda buldu", "{} adı kodda aradı", "search"),
         "inspect_code": ("kodu inceliyor", "Kodu inceledi", "{} inceleme yaptı", "search"), "check_project": ("projeyi denetliyor", "Projeyi denetledi", "{} denetim yaptı", "check"),
         "project_memory": ("proje hafızasına bakıyor", "Proje hafızasını kullandı", "{} kez proje hafızasını kullandı", "write"), "try_page": ("sayfayı deniyor", "Sayfayı denedi", "{} kez sayfayı denedi", "eye"),
         "web_search": ("internette arıyor", "İnternette aradı", "{} kez internette aradı", "search"),
         "look_at_page": ("sayfaya bakıyor", "Sayfaya baktı", "{} kez sayfaya baktı", "eye"), "show_design": ("tasarımı gösteriyor", "Tasarımı gösterdi", "tasarımı gösterdi", "eye"),
         "start_app": ("uygulamayı başlatıyor", "Uygulamayı başlattı", "uygulamayı başlattı", "terminal"), "stop_app": ("uygulamayı kapatıyor", "Uygulamayı kapattı", "uygulamayı kapattı", "terminal"),
         "deliver": ("dosyayı veriyor", "Dosyayı verdi", "{} kez dosya verdi", "download"), "export_page": ("dosyayı hazırlıyor", "Dosyayı hazırladı", "{} dosya hazırladı", "file"),
         "make_image": ("resim çiziyor", "Resim çizdi", "{} resim çizdi", "write"), "ask_user": ("soruyor", "Sordu", "sana sordu", "check"),
         "publish_site": ("siteyi yayınlıyor", "Siteyi yayınladı", "siteyi yayınladı", "link"),
         "delete_file": ("siliyor", "Sildi", "{} dosya sildi", "close"), "move_file": ("taşıyor", "Taşıdı", "{} dosya taşıdı", "file"),
         "job_output": ("arka plan işine bakıyor", "Arka plan işine baktı", "{} kez arka plan işine baktı", "terminal"), "stop_job": ("arka plan işini durduruyor", "Arka plan işini durdurdu", "arka plan işini durdurdu", "terminal"),
         "arena_design": ("Arena'ya yaptırıyor", "Arena'ya yaptırdı", "Arena'yı {} kez çalıştırdı", "eye"),
         "shell": ("kabukta çalıştırıyor", "Kabukta çalıştırdı", "{} kabuk komutu çalıştırdı", "terminal"), "console": ("programla konuşuyor", "Programı denedi", "programı {} adımda denedi", "terminal"),
         "look_at_screen": ("ekrana bakıyor", "Ekrana baktı", "{} kez ekrana baktı", "eye"), "use_computer": ("bilgisayarı kullanıyor", "Bilgisayarı kullandı", "{} kez bilgisayarı kullandı", "eye"),
         "use_connected_tool": ("bağlantıyı kullanıyor", "Bağlantıyı kullandı", "{} kez bağlantı kullandı", "link")}
ENDS = {"fail": " · olmadı", "no": " · izin vermedin", "stop": " · durduruldu"}


class Words(QLabel):
    """Markdown words. HTML in a model's answer is shown as text, never run."""

    def __init__(self, text: str):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(font(16))
        self.setWordWrap(True)
        self.setStyleSheet(f"color: {P.TEXT}; background: transparent;")
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.linkActivated.connect(lambda u: QDesktopServices.openUrl(QUrl(u)) if u.startswith(("https://", "http://")) else None)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.say(text)

    def say(self, text: str) -> None:
        doc = QTextDocument()
        doc.setDefaultFont(font(16))
        doc.setMarkdown(text, QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML)
        block = doc.begin()
        while block.isValid():                        # room between the lines and the paragraphs
            f = QTextBlockFormat()
            f.setLineHeight(145, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            f.setTopMargin(3 if block.textList() else 12 if block.blockNumber() else 0)
            f.setBottomMargin(3 if block.textList() else 0)
            QTextCursor(block).mergeBlockFormat(f)
            code, it = [], block.begin()
            while not it.atEnd():                     # found by being fixed-width, not by name: Windows calls that font Courier New
                piece = it.fragment()
                if piece.charFormat().fontFixedPitch():
                    code.append((piece.position(), piece.position() + piece.length()))
                it += 1
            for start, end in code:
                at, look = QTextCursor(doc), QTextCharFormat()
                at.setPosition(start)
                at.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                look.setFontFamilies(MONO)
                look.setProperty(QTextFormat.Property.FontPixelSize, font(14).pixelSize())
                look.setBackground(QColor(P.RAISED))
                at.mergeCharFormat(look)
            block = block.next()
        body = re.sub(r"<img[^>]*>", "", doc.toHtml())
        self.setText(f"<style>a {{ color: {P.ACCENT}; }}</style>" + body)


def pieces(text: str) -> list[tuple[str, str, str]]:
    """("text", "", words) and ("code", language, code), in order. An unclosed fence is still code."""
    out, words, code, lang, fence = [], [], None, "", ""
    for line in text.splitlines():
        m = re.match(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#.-]*)", line)
        if code is None and m:
            if any(x.strip() for x in words):
                out.append(("text", "", "\n".join(words)))
            words, code, fence, lang = [], [], m.group(1), m.group(2)
        elif code is not None and m and m.group(1).startswith(fence) and not m.group(2):
            out.append(("code", lang, "\n".join(code)))
            code = None
        elif code is not None:
            code.append(line)
        else:
            words.append(line)
    if code is not None:
        out.append(("code", lang, "\n".join(code)))
    elif any(x.strip() for x in words):
        out.append(("text", "", "\n".join(words)))
    return out


class Row(CardRows, QWidget):
    """One item of the conversation. set() redraws it from its data."""

    def __init__(self, view: "CodeChatView", item: dict):
        super().__init__()
        self.view, self.item, self.open, self.bubble, self.parts, self.cut = view, {}, False, None, [], False
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(12)
        self.set(item)

    def set(self, item: dict) -> None:
        if item == self.item:
            return
        self.item = item
        if item["kind"] == "assistant":
            self._assistant(item)
            return
        clear(self.lay)
        getattr(self, "_" + item["kind"], self._notice)(item)

    def _user(self, item):
        self.bubble = bubble = QFrame()
        bubble.setObjectName("mine")
        bubble.setStyleSheet(f"#mine {{ background: {P.RAISED}; border-radius: 16px; }}")
        inner = QVBoxLayout(bubble)
        inner.setContentsMargins(16, 11, 16, 11)
        inner.setSpacing(9)
        for f in item.get("files") or []:
            seen = QPixmap(str(self.view.session.picture_path(f["id"]))) if f["kind"] == "image" else QPixmap()
            if seen.isNull():
                inner.addWidget(file_tag(f["name"]))
            else:
                pic = QLabel()
                pic.setPixmap(seen.scaled(320, 240, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                pic.setToolTip(f["name"])
                inner.addWidget(pic)
        text = re.sub(r"(gösterdiğim yer: .*)\n```html\n.*\n```$", r"\1", item["text"])         # the piece of the page is for the model
        words = label(text, 16, wrap=True)
        words.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if not item["text"]:                                 # (shown before it has a parent it would be a window for a moment)
            words.hide()
        inner.addWidget(words)
        widest = max((QFontMetrics(words.font()).horizontalAdvance(x) for x in text.splitlines()), default=10)
        self.widest = max(widest + 36, 352 if item.get("files") else 0)
        self._fit_bubble()
        line = QHBoxLayout()
        line.setContentsMargins(0, 18, 0, 8)
        line.setSpacing(6)
        line.addStretch(1)
        self.back = glyph_button("undo", "Bu mesajın öncesine dön: sohbeti, kodu ya da ikisini geri al", 28, P.DIM)
        keep = self.back.sizePolicy()
        keep.setRetainSizeWhenHidden(True)                   # it comes with the mouse, and nothing moves
        self.back.setSizePolicy(keep)
        self.back.clicked.connect(lambda: self.view.back_to(item["id"]))
        line.addWidget(self.back, 0, Qt.AlignmentFlag.AlignVCenter)
        self.back.setVisible(False)
        line.addWidget(bubble)
        holder = QWidget()
        holder.setLayout(line)
        self.lay.addWidget(holder)

    def enterEvent(self, e):
        super().enterEvent(e)
        if self.bubble is not None and not self.view.session.busy and not self.item["text"].startswith("!"):
            self.back.show()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        if self.bubble is not None:
            self.back.hide()

    def _fit_bubble(self):
        if self.bubble is not None:
            self.bubble.setFixedWidth(max(60, min(580, self.widest, int(self.width() * 0.8) if self.isVisible() else 400)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_bubble()

    def showEvent(self, e):
        super().showEvent(e)
        self._fit_bubble()

    def _assistant(self, item):
        """Only what changed is drawn again, so an answer can grow on the screen while it is written."""
        now = pieces(item["text"])
        for i, piece in enumerate(now):
            if i < len(self.parts) and self.parts[i][0] == piece:
                continue
            kind, lang, text = piece
            if i < len(self.parts) and self.parts[i][0][0] == kind == "text":
                self.parts[i][1].say(text)
                self.parts[i] = (piece, self.parts[i][1])
                continue
            w = Words(text) if kind == "text" else CodeBox(lang or "kod", code_html(text), text)
            if i < len(self.parts):
                old = self.parts[i][1]
                self.lay.replaceWidget(old, w)
                old.hide()
                old.deleteLater()
                self.parts[i] = (piece, w)
            else:
                self.lay.addWidget(w)
                self.parts.append((piece, w))
        while len(self.parts) > len(now):
            old = self.parts.pop()[1]
            self.lay.removeWidget(old)
            old.hide()
            old.deleteLater()
        if item.get("cut") and not item.get("live") and not self.cut:
            self.cut = True
            self.lay.addWidget(label("Burada durduruldu", 13, P.DIM))

    def _notice(self, item):
        self.lay.addWidget(label(item.get("text", ""), 13, P.DIM, wrap=True))

    def _error(self, item):
        w = label(item["text"], 15, P.RED, wrap=True)
        w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lay.addWidget(w)

    def _plan(self, item):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(7)
        steps = [str(s) for s in item.get("steps") or []]
        now = next((i for i, s in enumerate(steps) if not s.lower().startswith("[x]")), -1)
        for i, s in enumerate(steps):
            done = s.lower().startswith("[x]")
            line = QHBoxLayout()
            line.setSpacing(10)
            mark = QLabel()
            mark.setFixedWidth(18)
            if done:
                mark.setPixmap(icon("check", P.GREEN, 16).pixmap(16, 16))
            else:
                mark.setText("○")
                mark.setFont(font(13))
                mark.setStyleSheet(f"color: {P.ACCENT if i == now else P.DIM};")
            line.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
            line.addWidget(label(re.sub(r"^\[.?\]\s*", "", s), 15, P.DIM if done else P.TEXT if i == now else P.SOFT, wrap=True), 1)
            lay.addLayout(line)
        self.lay.addWidget(box)

    # ── what is shown and handed over ─────────────────────────────────────
    def _design(self, item):
        card, lay = sheet()
        view, shot = self.view, item.get("shot")
        seen = QPixmap(str(view.session.picture_path(shot))) if shot else QPixmap()
        both = [(v["letter"], QPixmap(str(view.session.picture_path(v["shot"]))) if v.get("shot") else QPixmap()) for v in item.get("variants") or []]
        if len(both) > 1:
            line = QHBoxLayout()
            line.setSpacing(10)
            for letter, seen in both:
                col = QVBoxLayout()
                pic = QLabel("Yanda aç" if seen.isNull() else "")
                if not seen.isNull():
                    seen = seen.scaledToWidth(390, Qt.TransformationMode.SmoothTransformation)
                    seen.setDevicePixelRatio(2)
                    pic.setPixmap(seen)
                pic.setCursor(Qt.CursorShape.PointingHandCursor)
                pic.setToolTip(f"{letter} tasarımını yanda canlı aç")
                pic.mousePressEvent = lambda _e, x=letter: view.show_design(item["id"], x)
                col.addWidget(pic)
                col.addWidget(label(f"{letter} tasarımı", 13, P.SOFT))
                line.addLayout(col)
            line.addStretch(1)
            lay.addLayout(line)
        elif not seen.isNull():
            pic = QLabel()
            wide = 400                                # fits the narrow column beside the open page
            seen = seen.scaledToWidth(wide * 2, Qt.TransformationMode.SmoothTransformation)
            seen.setDevicePixelRatio(2)
            pic.setPixmap(seen)
            pic.setCursor(Qt.CursorShape.PointingHandCursor)
            pic.setToolTip("Yanda canlı aç")
            pic.mousePressEvent = lambda _e: view.show_design(item["id"])
            lay.addWidget(pic)
        lay.addWidget(label(item.get("note") or "Tasarım hazır. Beğendin mi?", 15, P.TEXT, 500, wrap=True))
        if item.get("problems"):
            lay.addWidget(label("Kalan sorunlar: " + "; ".join(item["problems"][:4]), 13, P.RED, wrap=True))
        if item.get("unseen"):
            lay.addWidget(label("Ajan bu sayfaya kendisi bakamadı; Chrome bulunamadı.", 13, P.DIM, wrap=True))
        line = QHBoxLayout()
        line.setSpacing(8)
        if not item.get("past"):
            for b in verdicts(view.verdict):
                line.addWidget(b)
        see = glyph_button("eye", "Yanda aç", 34)
        see.clicked.connect(lambda: view.show_design(item["id"]))
        line.addWidget(see)
        line.addStretch(1)
        lay.addLayout(line)
        self.lay.addWidget(card)

    def _crew(self, item):
        """The specialists at work: who, on what, with which model, doing what now."""
        card, lay = sheet()
        for m in item.get("members") or []:
            done, at_work = m["state"] == "bitti", m["state"] not in ("bitti", "yapamadı", "durduruldu", "bekliyor")
            line = QHBoxLayout()
            line.setSpacing(10)
            mark = QLabel()
            mark.setFixedWidth(16)
            mark.setPixmap(icon("check" if done else "close" if m["failed"] else "right", P.GREEN if done else P.RED if m["failed"] else P.ACCENT if at_work else P.DIM, 15).pixmap(15, 15))
            line.addWidget(mark)
            name = label(m["name"], 14, P.TEXT, 500)
            name.setToolTip(m["task"])
            line.addWidget(name)
            line.addWidget(label(shorten(m["state"], font(13), 220), 13, P.RED if m["failed"] else P.DIM), 1)
            line.addWidget(label(f"{model_name(m['brain'])[0]} · {m['steps']} adım" if m["brain"] else "", 12, P.DIM))
            lay.addLayout(line)
            if self.open and m["said"]:
                lay.addWidget(Words(m["said"]))
        if any(m["said"] and m["state"] in ("bitti", "yapamadı") for m in item.get("members") or []):
            more = button("Kapat" if self.open else "Ne buldular?", "quiet", 13, 28)

            def flip():
                self.open = not self.open
                clear(self.lay)
                self._crew(self.item)
            more.clicked.connect(flip)
            lay.addWidget(more, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addWidget(card)

    def _files(self, item):
        card, lay = sheet()
        if item.get("note"):
            lay.addWidget(label(item["note"], 15, wrap=True))
        for f in item["given"]:
            line = QHBoxLayout()
            line.setSpacing(6)
            line.addWidget(file_tag(f["path"].rsplit("/", 1)[-1] + (".zip" if f["folder"] else "")), 1)
            line.addWidget(label(size_text(f["size"]), 13, P.DIM))
            if not f["folder"]:
                open_ = button("Aç", "quiet", 13, 32)
                open_.clicked.connect(lambda _c, p=f["path"]: self.view.open_file(p))
                line.addWidget(open_)
            down = button("İndir", "plain", 13, 32, "download")
            down.clicked.connect(lambda _c, p=f["path"], b=down: self.view.download(p, b))
            line.addWidget(down)
            lay.addLayout(line)
        self.lay.addWidget(card)

    def _choice(self, item):
        card, lay = sheet()
        lay.addWidget(label(item["text"], 15, P.TEXT, 500, wrap=True))
        for text in item["options"]:
            b = button(shorten(text, font(14), 360), "plain", 14, 36)
            b.setToolTip(text)
            b.setEnabled(not item.get("past"))
            b.clicked.connect(lambda _c, t=text: self.view.say(t))
            lay.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        if not item.get("past"):
            lay.addWidget(label("Kendi cevabını aşağıya da yazabilirsin.", 13, P.DIM, wrap=True))
        self.lay.addWidget(card)

    # ── a step, inside its Group ──────────────────────────────────────────
    def _tool(self, item):
        status = item.get("status", "ok")
        doing, did, _many, glyph = STEPS.get(item["tool"], (item["tool"], item["tool"], "", "file"))
        body = bool(item.get("diff") or item.get("output") or item.get("shot"))
        head = QPushButton()
        head.setFixedHeight(28)
        head.setCursor(Qt.CursorShape.PointingHandCursor if body else Qt.CursorShape.ArrowCursor)
        head.setStyleSheet(f"QPushButton {{ background: transparent; border: none; border-radius: 6px; }} QPushButton:hover {{ background: {P.RAISED if body else 'transparent'}; }}")
        line = QHBoxLayout(head)
        line.setContentsMargins(6, 0, 6, 0)
        line.setSpacing(9)
        mark = QLabel()
        mark.setPixmap(icon(glyph, P.RED if status == "fail" else P.DIM, 15).pixmap(15, 15))
        name = (doing[:1].upper().replace("i", "İ") + doing[1:]) if status in ("run", "ask") else did
        parts = [mark, label(name, 14, P.SOFT)]
        target = label("", 13, P.DIM, mono=True)
        target.setText(shorten(" ".join(item.get("target", "").split()), target.font(), 420, Qt.TextElideMode.ElideMiddle))
        target.setToolTip(item.get("target", "")[:500])
        parts.append(target)
        parts += counts(item.get("add", 0), item.get("gone", 0))
        if status in ENDS:
            parts.append(label(ENDS[status].strip(" ·"), 13, P.RED if status == "fail" else P.DIM))
        for w in parts:
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            line.addWidget(w)
        line.addStretch(1)
        self.lay.setSpacing(4)
        self.lay.addWidget(head)
        if body:
            head.clicked.connect(self._toggle)
        if self.open and body:
            if item.get("diff"):
                self.lay.addWidget(CodeBox(None, diff_html(item["diff"]), item["diff"]))
            if item.get("output"):
                self.lay.addWidget(CodeBox(None, plain_html(item["output"]), item["output"], 280))
            seen = QPixmap(str(self.view.session.picture_path(item["shot"]))) if item.get("shot") else QPixmap()
            if not seen.isNull():
                pic = QLabel()
                pic.setPixmap(seen.scaled(560, 360, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self.lay.addWidget(pic)

    def _toggle(self):
        self.open = not self.open
        clear(self.lay)
        self._tool(self.item)

    # ── the end of a turn ─────────────────────────────────────────────────
    def _end(self, item):
        files = item.get("files") or []
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        said = self.view.last_words(item["id"])
        if said:
            line.addWidget(copier(said, "Yanıtı kopyala"))
        if files:
            line.addSpacing(4)
            names = files[0]["path"] if len(files) == 1 else f"{len(files)} dosya değişti"
            look = button(names, "quiet", 13, 28)
            look.setToolTip("Değişiklikleri göster\n" + "\n".join(f["path"] for f in files[:12]))
            look.clicked.connect(lambda: self.view.show_changes(item["id"]))
            line.addWidget(look)
            for w in counts(sum(f["add"] for f in files), sum(f["del"] for f in files)):
                line.addWidget(w)
            line.addSpacing(4)
            here = [f["path"] for f in files if (self.view.session.folder / f["path"]).is_file()]
            page = studio.main_page(self.view.session.folder, here) if not item.get("undone") else ""
            if page:
                see = button("Yanda aç", "quiet", 13, 28)
                see.clicked.connect(lambda: self.view.show_page(page))
                line.addWidget(see)
            if here and not item.get("undone"):
                down = glyph_button("download", "", 28, P.DIM)
                down.setToolTip("Dosyayı İndirilenler'e koyar" if len(here) == 1 else "Bütün projeyi .zip olarak İndirilenler'e koyar")
                down.clicked.connect(lambda: self.view.download(here[0] if len(here) == 1 else "", down))
                line.addWidget(down)
            if item.get("undo"):
                back = button("Geri al", "quiet", 13, 28)
                back.clicked.connect(lambda: self.view.undo(item["id"]))
                line.addWidget(back)
        if item["id"] == self.view.last_end():
            if item.get("stopped"):
                on = button("Sürdür", "quiet", 13, 28)
                on.clicked.connect(lambda: self.view.say("Kaldığın yerden devam et."))
                line.addWidget(on)
            once = glyph_button("again", "Yeniden dene", 28, P.DIM)
            once.setToolTip("Yeniden dene: son mesajını bir daha gönderir. Yapılan değişiklikler durur; istersen önce Geri al.")
            once.clicked.connect(lambda: self.view.say(self.view.session.again()))
            line.addWidget(once)
            if item.get("planned") and not self.view.answered(item["id"]) and said and not item.get("stopped") and not files:
                self._approve()
        note = "Geri alındı" if item.get("undone") else item["untried"] if item.get("untried") and not item.get("stopped") else "Çalıştırılıp denenmedi" if item.get("unproven") else "Durduruldu" if item.get("stopped") else ""
        below = files or item.get("untried")                 # a sentence gets a line of its own
        if note and not below:
            line.addWidget(label(note, 13, P.DIM))
        line.addStretch(1)
        if item.get("tried"):
            self.lay.addWidget(label("Denendi: " + " · ".join(item["tried"]), 13, P.DIM, wrap=True))
        if note and below:                                   # beside the names of the files it was cut off in a narrow talk
            self.lay.addWidget(label(note, 13, P.NUMBER if item.get("untried") and not item.get("undone") else P.DIM, wrap=True))
        if line.count() > 1:
            holder = QWidget()
            holder.setLayout(line)
            self.lay.addWidget(holder)


def counts(add: int, gone: int) -> list:
    return ([label(f"+{add}", 13, P.GREEN)] if add else []) + ([label(f"−{gone}", 13, P.RED)] if gone else [])


def sheet() -> tuple[QFrame, QVBoxLayout]:
    """A raised card for what the user is asked or given."""
    card = QFrame()
    card.setObjectName("sheet")
    card.setStyleSheet(f"#sheet {{ background: {P.RAISED}; border: 1px solid {P.LINE}; border-radius: 14px; }}")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(11)
    return card, lay


def size_text(n: int) -> str:
    return f"{n} bayt" if n < 1000 else f"{n / 1000:.0f} KB" if n < 1_000_000 else f"{n / 1_000_000:.1f} MB".replace(".", ",")


def file_tag(name: str) -> QWidget:
    w = QWidget()
    line = QHBoxLayout(w)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(8)
    mark = QLabel()
    mark.setPixmap(icon("file", P.SOFT, 17).pixmap(17, 17))
    line.addWidget(mark)
    line.addWidget(label(shorten(name, font(14), 280, Qt.TextElideMode.ElideMiddle), 14, P.SOFT), 1)
    return w


class Group(QWidget):
    """The steps between two pieces of writing, as one quiet line that opens. A question to the user always stands open below it."""

    def __init__(self, view: "CodeChatView"):
        super().__init__()
        self.view, self.rows, self.open = view, [], False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.head = button("", "quiet", 14, 30)
        self.head.setLayoutDirection(Qt.LayoutDirection.RightToLeft)        # the little arrow after the words
        self.head.setStyleSheet(self.head.styleSheet().replace("padding: 0 0px", "padding: 0 6px 0 0") + f"QPushButton {{ color: {P.DIM}; }} QPushButton:hover {{ background: transparent; color: {P.TEXT}; }}")
        self.head.clicked.connect(self.toggle)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(self.head)
        top.addStretch(1)
        lay.addLayout(top)
        self.body = QWidget()
        self.body.setObjectName("steps")
        self.body.setStyleSheet(f"#steps {{ border-left: 1px solid {P.LINE}; }}")
        self.steps = QVBoxLayout(self.body)
        self.steps.setContentsMargins(12, 0, 0, 0)
        self.steps.setSpacing(2)
        self.body.setVisible(False)
        lay.addWidget(self.body)
        self.ask = QVBoxLayout()
        lay.addLayout(self.ask)
        self._asking = None

    def add(self, row: Row) -> None:
        self.rows.append(row)
        self.steps.addWidget(row)
        self.refresh()

    def toggle(self) -> None:
        self.open = not self.open
        self.body.setVisible(self.open)
        self.refresh()

    def refresh(self) -> None:
        items = [r.item for r in self.rows]
        now = next((i for i in items if i.get("status") == "run"), None)
        if now is not None:
            doing = STEPS.get(now["tool"], (now["tool"],))[0]
            where = now.get("target", "").replace("\\", "/").rsplit("/", 1)[-1] if now["tool"] in ("read_file", "write_file", "edit_file") else now.get("target", "")
            text = (where + " " + doing).strip()
        else:
            text = summary(items)
        self.head.setText(shorten(" ".join(text.split()), self.head.font(), 620))
        self.head.setIcon(icon("down" if self.open else "right", P.DIM, 14))
        asked = next((i for i in items if i.get("status") == "ask"), None)
        if (asked or {}).get("id") != self._asking:
            self._asking = (asked or {}).get("id")
            clear(self.ask)
            if asked:
                self.ask.addWidget(question(self.view, asked))


def summary(items: list) -> str:
    """"2 dosya okudu, 1 düzenleme yaptı, 1 komut çalıştırdı" """
    if len(items) == 1:
        i = items[0]
        return f"{STEPS.get(i['tool'], ('', i['tool']))[1]}  {i.get('target', '')}{ENDS.get(i.get('status'), '')}"
    count: dict = {}
    for i in items:
        if i.get("status") != "ask":
            count[i["tool"]] = count.get(i["tool"], 0) + 1
    text = ", ".join(STEPS[t][2].format(n) if t in STEPS else t for t, n in count.items())
    return (text[:1].upper().replace("I", "İ") if text[:1] == "i" else text[:1].upper()) + text[1:]


def question(view, item: dict) -> QWidget:
    """What the agent waits for, with the whole of what it would do."""
    run, risky = item["tool"] in ("run", "shell"), item.get("why", "")
    title = (f"{item['target']} silinsin mi?" if item["tool"] == "delete_file" else "Bu uygulamayı başlatayım mı?" if item["tool"] == "start_app"
             else "Programı başlatayım mı?" if item["tool"] == "console" and item.get("ask") != "try" else "Ekranına bakayım mı?" if item["tool"] == "look_at_screen"
             else "Ekranda bunu yapayım mı?" if item["tool"] == "use_computer" and item.get("ask") == "send" else "Bilgisayarını fare ve klavyeyle kullanayım mı?" if item["tool"] == "use_computer"
             else "Bu siteyi internette yayınlayayım mı?" if item["tool"] == "publish_site" else "Bu projede yaptıklarımı çalıştırıp kendim deneyeyim mi?" if item.get("ask") == "try" else "Bu komut dikkat ister. Çalıştırayım mı?" if run and risky else "GitHub'a göndereyim mi?" if run and item.get("ask") == "send" else "Bu komutu çalıştırayım mı?" if run
             else "Bu adıma izin veriyor musun?" if item.get("ask") == "look" else "Bu aracı kullanayım mı?" if item["tool"] == "use_connected_tool" else f"{item['target']} dosyasını değiştireyim mi?")
    card = QFrame()
    card.setObjectName("ask")
    card.setStyleSheet(f"#ask {{ background: {P.RAISED}; border: 1px solid {P.LINE}; border-radius: 14px; }}")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(11)
    lay.addWidget(label(title, 15, P.TEXT, 500, wrap=True))
    if risky:
        lay.addWidget(label(risky[:1].upper().replace("I", "İ") + risky[1:], 13, P.NUMBER, wrap=True))
    if item.get("ask") == "screen":
        lay.addWidget(label("Pencerem kenara çekilir. Ekran görüntüsü, ekranı yorumlayan modele gider; şifre ve kart alanları karartılır."
                            + (" Fareyi oynatırsan ya da Durdur dersen bırakırım. Gönderme, satın alma, silme ve kurma ayrıca sorulur." if item["tool"] == "use_computer" else ""), 13, P.SOFT, wrap=True))
    if item.get("ask") == "try":
        lay.addWidget(label("Bu klasör burada başlamadı, içindeki kodu çalıştırmadan soruyorum. ‘Bir daha sorma’ dersen bu projede yazdığımı hep kendim denerim: programı açar, gerekirse beş saniye önceden haber verip fareyle kullanırım. "
                            "Kurma, gönderme ve silme yine sorulur.", 13, P.SOFT, wrap=True))
    if item.get("diff"):
        lay.addWidget(CodeBox(None, diff_html(item["diff"]), item["diff"], 320))
    else:
        text = item["target"] + (("\n" + item["output"]) if item["tool"] == "use_connected_tool" and item.get("output") else "")
        lay.addWidget(CodeBox(None, plain_html(text), text, 220))
    line = QHBoxLayout()
    line.setSpacing(8)
    for text, choice, kind in (("Evet", "yes", "main"), ("Evet, bir daha sorma", "always", "plain"), ("Hayır", "no", "quiet")):
        if choice == "always" and item.get("ask") in ("send", "delete", "look"):
            continue
        b = button(text, kind, 14, 34)
        b.clicked.connect(lambda _c, ch=choice: view.session.answer(item["id"], ch))
        line.addWidget(b)
    line.addStretch(1)
    lay.addLayout(line)
    feedback(view, item, lay)
    return card


class Column(QWidget):
    """The conversation. Its height is the one its width needs; the smaller guess of wrapped labels left an empty strip below."""

    def minimumSizeHint(self):
        return QSize(0, 0)


class Composer(QPlainTextEdit):
    sent = pyqtSignal()
    given = pyqtSignal(object)                        # QImage, or a list of file paths: pasted or dropped
    key = pyqtSignal(int)                             # arrows, Enter and Tab while the little menu is open
    menu_open = browsing = asking = False
    enter_sends = True
    turned = pyqtSignal()                             # Shift+Tab
    past = pyqtSignal(int)                            # ↑ 1, ↓ -1
    effort = pyqtSignal(int)                          # Shift+↑ 1, Shift+↓ -1 in the empty box
    picked = pyqtSignal(int)                          # 1, 2 or 3 while a question stands open and the box is empty

    def focusNextPrevChild(self, next_: bool) -> bool:
        if not next_:
            self.turned.emit()
            return True
        return super().focusNextPrevChild(next_)

    def insertFromMimeData(self, source):
        paths = [u.toLocalFile() for u in source.urls() if u.isLocalFile()]
        if paths:
            self.given.emit(paths)
        elif source.hasImage() and not source.hasText():
            self.given.emit(QImage(source.imageData()))
        else:
            self.insertPlainText(source.text())

    def canInsertFromMimeData(self, source):
        return source.hasImage() or source.hasUrls() or super().canInsertFromMimeData(source)

    def __init__(self):
        super().__init__()
        self.setFont(font(16))
        self.setTabChangesFocus(True)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setPlaceholderText("Ne yapmak istiyorsun?")
        self.setStyleSheet(f"QPlainTextEdit {{ background: transparent; color: {P.TEXT}; border: none; }}" + scroll_css())
        self.document().contentsChanged.connect(self._fit)
        self._fit()

    def _fit(self):
        lines = max(1, min(10, int(self.document().size().height())))
        self.setFixedHeight(lines * QFontMetrics(self.font()).lineSpacing() + 14)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def keyPressEvent(self, e):
        if self.menu_open and e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab, Qt.Key.Key_Escape):
            self.key.emit(e.key())
            return
        ctrl, shift = bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier), bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (ctrl or self.enter_sends and not shift):
            self.sent.emit()
            return
        if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and shift and not ctrl and not self.toPlainText():
            self.effort.emit(1 if e.key() == Qt.Key.Key_Up else -1)
            return
        one = self.document().blockCount() == 1 and self.document().firstBlock().layout().lineCount() <= 1
        if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and not (ctrl or shift) and (self.browsing or e.key() == Qt.Key.Key_Up and one):
            self.past.emit(1 if e.key() == Qt.Key.Key_Up else -1)
            return
        if self.asking and not self.toPlainText() and Qt.Key.Key_1 <= e.key() <= Qt.Key.Key_3:
            self.picked.emit(e.key() - Qt.Key.Key_1)
            return
        if e.text():
            self.browsing = False
        super().keyPressEvent(e)


class OneLine(QLabel):
    """A line that ends in … where the room ends."""

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(P.TEXT))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shorten(self.text(), self.font(), self.width()))


def _says(path: Path, want: str) -> bool:
    """Was this said in the conversation?"""
    try:
        return any(want in str(i.get("text", "")).casefold() for i in json.loads(path.read_text(encoding="utf-8"))["items"] if i["kind"] in ("user", "assistant"))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _free_name(home: Path, said: str) -> Path:
    """A folder that is not there yet, named after the first words that say something: "bana bir hesap makinesi yap" → hesap_makinesi."""
    words = [w for w in re.findall(r"[\w-]+", said.replace("İ", "i").lower()) if w not in ("bana", "bir", "benim", "için", "lütfen", "şu", "bu", "yap", "yaz", "oluştur")]
    name = "_".join(words[:4])[:40].strip("_-") or "yeni_proje"
    folder, n = home / name, 1
    while folder.exists():
        n += 1
        folder = home / f"{name}_{n}"
    return folder


class CodeChatView(Steer, QWidget):
    event_sig = pyqtSignal(object, str, object)       # session, kind, data
    models_sig = pyqtSignal(list, str)
    taken_sig = pyqtSignal(object, object, str)       # session, attachment, problem
    hint_sig = pyqtSignal(str, int, str)              # path, where, what a model would write there
    saved_sig = pyqtSignal(object, str, str)          # button, where the download is, problem
    later_sig = pyqtSignal(object)                    # a call to be made on the window's own thread
    closed = pyqtSignal()                             # back to FRIDAY, inside its window

    def __init__(self, parent=None, store: Path | None = None, brains=None, inside: bool = False):
        super().__init__(parent)
        self.store = Path(store) if store else engine.data_dir() / "sohbetler"
        self._brains = brains
        self.session: engine.Session | None = None
        self.settings, self.usage = Settings(self.store.parent), Usage(self.store.parent)
        self.inside, self.page = inside, None
        self.ready: list[dict] = []                   # attachments waiting for the next message
        self.rows: dict[str, Row] = {}
        self.names: list[str] = []                    # the models there are, best first
        self._mode, self._model, self._temporary = self.settings["mode"], self.settings["model"], False      # for the next conversation
        self._made: Path | None = None                # a project folder this window made and nothing has used yet
        self._busy_since, self._what = 0.0, ""
        self.setObjectName("chat")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.outer = QHBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self._wear()
        self.event_sig.connect(self._on_event)
        self.models_sig.connect(self._on_models)
        self.taken_sig.connect(self._taken)
        page = weakref.ref(self)

        def listener(s, kind, data):
            if (me := page()) is not None:
                me.event_sig.emit(s, kind, data)
        self._listener = listener
        hub.listen(listener)
        weakref.finalize(self, hub.unlisten, listener)         # not on `destroyed`: gui/globe_view.py says why
        self.saved_sig.connect(self._saved)
        self.later_sig.connect(self._call)
        self._steer_start()
        self._remarks: dict[str, list] = {}           # words about places of a change, not sent yet
        self.hint_sig.connect(lambda path, at, text: self.bench.editor.run("ide.suggestion", path, at, text))
        self.setAcceptDrops(True)
        self._clock = QTimer(self)
        self._clock.setInterval(500)
        self._clock.timeout.connect(self._tick)
        self.bench: Bench | None = None               # made when it is first opened; it lives on when the window is drawn anew, with its shells
        self._once = Once()
        self._build()
        if not inside:                                         # inside, FRIDAY's window owns Esc and passes it on: two would cancel each other
            QShortcut(QKeySequence("Escape"), self, self.escape, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._own_keys: dict[str, QShortcut] = {}
        self.lay_keys()
        if store is None:                                      # the real conversations, not a trial's
            from code_chat import planned
            planned.start()
        from code_chat.settings_page import tidy
        tidy(self.store, self.settings["keep_days"])
        self.refresh_list()
        self._show(None)
        last = engine.sessions(self.store)[:1] if self.settings["reopen"] else []
        if last:
            self.open_path(last[0]["path"])
        threading.Thread(target=self._find_models, daemon=True, name="kod-modelleri").start()

    def lay_keys(self) -> None:
        """The keys as the owner has them now; settings call this after a change."""
        does = {"new": self.new, "settings": self.show_settings, "find_here": self.find_here, "past": self.search_past, "details": self.flip_details, "todo": self.flip_todo, "git": lambda: self._do_git(""), "mode": self.next_mode,
                "effort_up": lambda: self.step_effort(1), "effort_down": lambda: self.step_effort(-1), **{k: lambda k=k: self.do(k) for k in ("files", "commands", "find", "terminal", "bench")}}
        for name, keys in commands.keys(self.settings["keys"]).items():
            if name not in self._own_keys:
                self._own_keys[name] = QShortcut(QKeySequence(), self, does[name], context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self._own_keys[name].setKey(QKeySequence(keys))

    def _wear(self):
        wear(self.settings["theme"], self.settings["text_size"])
        self.setStyleSheet(f"#chat {{ background: {P.PAGE}; }} #chat .QWidget, #chat QLabel {{ background: transparent; }} QToolTip {{ background: {P.RAISED}; color: {P.TEXT}; border: 1px solid {P.LINE}; padding: 4px 6px; }}")

    def rebuild(self):
        """Theme or text size changed: draw everything again, with what was being written."""
        words, ready, page = self.entry.toPlainText(), list(self.ready), self.page
        self.page = None
        self._wear()
        self.finder.hide()
        self.finder.deleteLater()
        if self.bench is not None:
            self.bench.setParent(None)
        while self.outer.count():
            w = self.outer.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self._build()
        self._show(self.session)
        self.entry.setPlainText(words)
        self.ready[:] = ready
        self._draw_chips()
        if page is not None:
            self.show_settings(page.section)
            page.deleteLater()

    # ── building ──────────────────────────────────────────────────────────
    def _build(self):
        split = QSplitter(Qt.Orientation.Horizontal, self)
        split.setHandleWidth(1)
        split.setStyleSheet(f"QSplitter {{ background: transparent; }} QSplitter::handle {{ background: {P.LINE}; }}")
        self.outer.addWidget(split)
        self.split = split
        split.addWidget(self._build_side())
        self.middle = self._build_middle()
        split.addWidget(self.middle)
        split.addWidget(self._build_panel())
        self.panel.hide()
        split.setSizes([264, 900, 500])
        split.setStretchFactor(1, 1)
        for i in range(3):
            split.setCollapsible(i, False)
        self.finder = Finder(self)
        self.finder.chosen.connect(lambda path, line: self.open_code(path, line))
        self.finder.commands = self._commands()
        if self.settings["ide"]:
            self.show_bench(True)

    def _build_side(self):
        side = QWidget()
        side.setObjectName("side")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        side.setStyleSheet(f"#side {{ background: {P.SIDE}; }}")
        side.setMinimumWidth(210)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(8, 12, 8, 10)
        lay.setSpacing(2)
        left = "QPushButton { text-align: left; padding: 0 8px; }"
        if self.inside:
            home = button(" FRIDAY'e dön", "quiet", 14, 36, "back")
            home.setToolTip("Geri dön; çalışan iş sürer")
            home.clicked.connect(self.closed.emit)
            home.setStyleSheet(home.styleSheet() + left)
            lay.addWidget(home)
        new = button(" Yeni sohbet", "quiet", 14, 36, "plus")
        new.setToolTip("Ctrl+N")
        new.setStyleSheet(new.styleSheet() + left + f"QPushButton {{ color: {P.TEXT}; }}")
        new.clicked.connect(self.new)
        lay.addWidget(new)
        pick = QHBoxLayout()
        pick.setContentsMargins(0, 8, 0, 2)
        pick.setSpacing(4)
        self.sides = {}
        for key, text in (("talks", "Sohbetler"), ("files", "Dosyalar")):
            b = self.sides[key] = button(text, "quiet", 13, 30)
            b.setCheckable(True)
            b.setStyleSheet(b.styleSheet() + f"QPushButton:checked {{ background: {P.RAISED}; color: {P.TEXT}; }}")
            b.clicked.connect(lambda _c, k=key: self.show_side(k))
            pick.addWidget(b)
        pick.addStretch(1)
        lay.addLayout(pick)
        self.explorer = Explorer(self.settings)
        self.explorer.opened.connect(self.open_code)
        self.explorer.told.connect(self.tell)
        self.explorer.moved.connect(lambda a, b: self.bench and self.bench.editor.run("ide.moved", a, b))
        self.explorer.changed.connect(lambda: self.bench and self.bench.refresh_index())
        lay.addWidget(self.explorer, 1)
        self.talks = QWidget()
        lay.addWidget(self.talks, 1)
        outer, lay = lay, QVBoxLayout(self.talks)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        find = QHBoxLayout()
        find.setContentsMargins(8, 2, 4, 2)
        find.setSpacing(6)
        mark = QLabel()
        mark.setPixmap(icon("search", P.SOFT, 18).pixmap(18, 18))
        find.addWidget(mark)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Sohbetlerde ara")
        self.search.setFont(font(14))
        self.search.setFixedHeight(34)
        self.search.setClearButtonEnabled(True)
        self.search.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {P.TEXT}; }}")
        self.search.textChanged.connect(self.refresh_list)
        find.addWidget(self.search, 1)
        lay.addLayout(find)
        self.recent = label("Sohbetler", 12, P.DIM)
        self.recent.setContentsMargins(8, 18, 0, 4)
        lay.addWidget(self.recent)
        self.list = QListWidget()
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setFont(font(14))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.setStyleSheet(f"QListWidget {{ background: transparent; border: none; outline: none; color: {P.SOFT}; }}"
                                f"QListWidget::item {{ border-radius: 8px; padding: 7px 8px; }}"
                                f"QListWidget::item:hover {{ background: {P.PAGE}; color: {P.TEXT}; }}"
                                f"QListWidget::item:selected {{ background: {P.RAISED}; color: {P.TEXT}; }}" + scroll_css())
        self.list.itemClicked.connect(lambda i: self.open_path(i.data(Qt.ItemDataRole.UserRole)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        lay.addWidget(self.list, 1)
        gear = button(" Ayarlar", "quiet", 14, 36, "gear")
        gear.setToolTip("Ctrl+,")
        gear.setStyleSheet(gear.styleSheet() + left)
        gear.clicked.connect(lambda: self.show_settings())
        outer.addWidget(gear)
        self.show_side("talks")
        return side

    def _build_middle(self):
        mid = QWidget()
        mid.setMinimumWidth(460)
        lay = QVBoxLayout(mid)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(20, 9, 12, 9)
        bar.setSpacing(6)
        self.title = OneLine()
        self.title.setFont(font(14, 500))
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bar.addWidget(self.title, 1)
        self.temp_btn = button("Geçici sohbet", "quiet", 13, 30)
        self.temp_btn.setCheckable(True)
        self.temp_btn.setToolTip("Bilgisayara kaydedilmez, hafızaya yazılmaz; ayrılınca silinir. Dosya değişiklikleri kalır")
        self.temp_btn.setStyleSheet(self.temp_btn.styleSheet() + f"QPushButton:checked {{ background: {P.HOVER}; color: {P.TEXT}; }}")
        self.temp_btn.toggled.connect(self._set_temporary)
        bar.addWidget(self.temp_btn)
        self.bench_btn = button("Editör", "quiet", 13, 30)
        self.bench_btn.setCheckable(True)
        self.bench_btn.setToolTip("Dosyalar, editör ve terminal (Ctrl+E)")
        self.bench_btn.setStyleSheet(self.bench_btn.styleSheet() + f"QPushButton:checked {{ background: {P.HOVER}; color: {P.TEXT}; }}")
        self.bench_btn.clicked.connect(lambda on: self.show_bench(on))
        bar.addWidget(self.bench_btn)
        self.changes_btn = button("değişiklik", "quiet", 13, 30)        # with words from the start: an empty one gets no room beside them
        self.changes_btn.clicked.connect(self._changes_pressed)
        bar.addWidget(self.changes_btn)
        self.reveal_btn = glyph_button("folder", "Proje klasörünü aç", 30)
        self.reveal_btn.clicked.connect(self._reveal)
        self.down_btn = glyph_button("download", "Projeyi .zip olarak indir", 30)
        self.down_btn.clicked.connect(lambda: self.download("", self.down_btn))
        bar.addWidget(self.down_btn)
        bar.addWidget(self.reveal_btn)
        top = QWidget()
        top.setLayout(bar)
        top.setFixedHeight(48)
        lay.addWidget(top)

        self.above = QWidget()                        # with below: holds the box in the middle while there is no talk yet
        lay.addWidget(self.above, 5)
        self.hello = label("Ne üzerinde çalışalım?", 28, P.TEXT, 400)
        self.hello.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hello.setContentsMargins(0, 0, 0, 22)
        lay.addWidget(self.hello)

        self.area = QScrollArea()
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea { background: transparent; }" + scroll_css())
        self.column = Column()
        self.column.setObjectName("body")
        self.column.setStyleSheet("#body { background: transparent; }")
        self.talk = QVBoxLayout(self.column)
        self.talk.setSpacing(14)
        self.waiting = Waiting()
        self.talk.addWidget(self.waiting)
        self.talk.addStretch(1)
        self.area.viewport().installEventFilter(self)
        self.area.setWidget(self.column)
        self._stick = True
        sb = self.area.verticalScrollBar()
        sb.rangeChanged.connect(lambda _a, most: sb.setValue(most) if self._stick else None)
        sb.valueChanged.connect(self._scrolled)
        lay.addWidget(self.area, 1000)

        low = QHBoxLayout()
        low.setContentsMargins(20, 0, 20, 0)
        low.addStretch(1)
        dock = self.dock = QWidget()
        dock.setMaximumWidth(READ_WIDTH + 32)
        dock.installEventFilter(self)
        low.addWidget(dock, 1000)
        low.addStretch(1)
        dl = QVBoxLayout(dock)
        dl.setContentsMargins(0, 6, 0, 0)
        dl.setSpacing(8)
        self.queue = label("", 13, P.DIM, wrap=True)
        self.queue.setContentsMargins(16, 0, 16, 0)
        self.queue.hide()
        dl.addWidget(self.queue)
        self.todo = label("", 13, P.SOFT)
        self.todo.setContentsMargins(16, 0, 16, 0)
        self.todo.setToolTip("Yapılacaklar (Ctrl+T)")
        self.todo.hide()
        dl.addWidget(self.todo)
        self.popup = QListWidget()
        self.popup.setFont(font(14))
        self.popup.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.popup.setStyleSheet(f"QListWidget {{ background: {P.RAISED}; color: {P.SOFT}; border: 1px solid {P.LINE}; border-radius: 12px; padding: 5px; outline: none; }}"
                                 f"QListWidget::item {{ padding: 6px 9px; border-radius: 7px; }} QListWidget::item:selected {{ background: {P.HOVER}; color: {P.TEXT}; }}" + scroll_css())
        self.popup.itemClicked.connect(lambda _i: self._pick())
        self.popup.hide()
        dl.addWidget(self.popup)
        dl.addWidget(self._build_box())
        self.note = label("", 12, P.DIM, wrap=True)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setMinimumHeight(24)
        dl.addWidget(self.note)
        self._build_status(dl)
        lay.addLayout(low)
        self.below = QWidget()
        lay.addWidget(self.below, 7)
        return mid

    def _build_box(self):
        box = QFrame()
        box.setObjectName("dock")
        box.setStyleSheet(f"#dock {{ background: {P.RAISED}; border: 1px solid {P.LINE}; border-radius: 20px; }}")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 13, 11, 10)
        lay.setSpacing(6)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(6)
        self.chips.addStretch(1)
        lay.addLayout(self.chips)
        self.entry = Composer()
        self.entry.sent.connect(self.send)
        self.entry.given.connect(self.take)
        self.entry.key.connect(self._menu_key)
        self.entry.textChanged.connect(self._suggest)
        self.entry.textChanged.connect(self._draw_send)
        self.entry.turned.connect(self.next_mode)
        self.entry.past.connect(self.look_back)
        self.entry.effort.connect(self.step_effort)
        self.entry.picked.connect(self._pick_answer)
        lay.addWidget(self.entry)
        row = QHBoxLayout()
        row.setSpacing(2)
        self.plus = glyph_button("plus", "Resim ya da dosya ekle. Yapıştırabilir ya da sürükleyebilirsin", 34)
        self.plus.clicked.connect(self._choose_files)
        row.addWidget(self.plus)
        self.folder_btn = self._chooser(self._folder_menu)
        self.folder_btn.setIcon(icon("folder", P.SOFT, 16))
        self.folder_btn.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.mode_btn, self.model_btn = self._chooser(self._mode_menu), self._chooser(self._model_menu)
        row.addWidget(self.folder_btn)
        row.addWidget(self.mode_btn)
        row.addStretch(1)
        row.addWidget(self.model_btn)
        self.spark = glyph_button("spark", "İsteğimi açık yaz: kısa yazdığını anlaşılır bir işe çevirir, göndermeden önce okursun", 34)
        self.spark.clicked.connect(lambda: self._do_improve(""))
        row.addWidget(self.spark)
        self.mic = glyph_button("mic", "Konuşarak yaz: basınca dinler, yeniden basınca kutuya yazar", 34)
        self.mic.clicked.connect(self.speak)
        row.addWidget(self.mic)
        row.addSpacing(6)
        self.stop_btn = QPushButton()
        self.stop_btn.setToolTip("Durdur (Esc)")
        self.stop_btn.setIcon(icon("stop", P.TEXT, 20))
        self.stop_btn.setStyleSheet(round_css(False))
        self.stop_btn.clicked.connect(self.stop)
        self.send_btn = QPushButton()
        self.send_btn.setToolTip("Gönder (Enter)")
        self.send_btn.clicked.connect(self.send)
        for b in (self.stop_btn, self.send_btn):
            b.setFixedSize(34, 34)
            b.setIconSize(QSize(19, 19))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(b)
        lay.addLayout(row)
        return box

    def _chooser(self, fill) -> QPushButton:
        b = button("", "quiet", 13, 34)
        b.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        b.setIcon(icon("down", P.DIM, 13))
        b.setIconSize(QSize(15, 15))
        b.setStyleSheet(b.styleSheet().replace("padding: 0 0px", "padding: 0 9px"))
        b.clicked.connect(lambda: fill(b))
        return b

    def _build_panel(self):
        self.panel = QWidget()
        self.panel.setObjectName("panel")
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.panel.setStyleSheet(f"#panel {{ background: {P.PAGE}; }}")
        self.panel.setMinimumWidth(320)
        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(18, 9, 10, 10)
        head = QHBoxLayout()
        head.setSpacing(4)
        self.tabs = {}
        for key, text in (("preview", "Önizleme"), ("changes", "Değişiklikler"), ("git", "Git")):
            b = self.tabs[key] = button(text, "quiet", 14, 30)
            b.setCheckable(True)
            b.setStyleSheet(b.styleSheet() + f"QPushButton:checked {{ background: {P.HOVER}; color: {P.TEXT}; }}")
            b.clicked.connect(lambda _c, k=key: self.show_tab(k))
            head.addWidget(b)
        head.addStretch(1)
        shut = glyph_button("close", "Kapat", 30)
        shut.clicked.connect(self.panel.hide)
        head.addWidget(shut)
        pl.addLayout(head)
        self.preview = Preview(self.settings)
        self.preview.wish.connect(self.wish)
        self.preview.ai.connect(self._about_code)
        self.preview.told.connect(self.tell)
        self.preview.answered.connect(self.verdict)
        self.preview.take.connect(lambda path: self.download(path.split("/")[0] if path.startswith("tasarim-") else path, self.preview.down_btn))
        pl.addWidget(self.preview, 1)
        holder = QWidget()
        self.files = QVBoxLayout(holder)
        self.files.setContentsMargins(0, 4, 8, 0)
        self.files.setSpacing(6)
        self.changes_area = plain_scroll(holder)
        pl.addWidget(self.changes_area, 1)
        self.git = GitSide(self)
        pl.addWidget(self.git, 1)
        self.show_tab("changes")
        return self.panel

    def show_tab(self, key: str) -> None:
        self._tab = key
        for k, b in self.tabs.items():
            b.setChecked(k == key)
        self.preview.setVisible(key == "preview")
        self.changes_area.setVisible(key == "changes")
        self.git.setVisible(key == "git")

    def show_git(self) -> None:
        self.show_tab("git")
        self.panel.show()

    def _changes_pressed(self) -> None:
        if self.panel.isVisible() and self._tab == "changes":
            self.panel.hide()
        else:
            self._show_changes()

    def _show_changes(self) -> None:
        first = self.panel.isHidden()
        self.show_tab("changes")
        self.panel.show()
        if first and self.bench is not None and self.bench.isVisible():
            self._make_room(0.46)

    # ── files, editor, terminal ───────────────────────────────────────────
    def show_side(self, key: str) -> None:
        for k, b in self.sides.items():
            b.setChecked(k == key)
        self.explorer.setVisible(key == "files")
        self.talks.setVisible(key == "talks")
        if key == "files":
            self.explorer.set_folder(self.session.folder if self.session else None)

    def tell(self, text: str) -> None:
        self.note.setText(text)

    def show_bench(self, on: bool) -> None:
        """The editor between the files and the talk."""
        if on and self.bench is None:
            b = self.bench = Bench(self.settings, self.store.parent)
            b.command.connect(self.do)
            b.told.connect(self.tell)
            b.show_page.connect(self.show_page)
            b.found.connect(lambda title, rows: self.finder.ask("list", title, rows))
            b.edited.connect(self.explorer_soon)
            b.reveal.connect(lambda rel: (self.show_side("files"), self.explorer.reveal(rel)))
            b.ai.connect(self._about_code)
            b.rename.connect(self._rename_name)
            b.suggest.connect(self._suggest_code)
        if self.bench is not None:
            if self.split.indexOf(self.bench) < 0 and on:
                self.bench.wear()
                self.split.insertWidget(1, self.bench)
                self.split.setCollapsible(1, False)
            self.bench.setVisible(on)
        self.middle.setMinimumWidth(400 if on else 460)
        self.bench_btn.setChecked(on)
        if self.settings["ide"] != on:
            self.settings.set(ide=on)
        if on:
            self._bind()
            self.show_side("files" if self.session else "talks")
            side, room = 240, max(900, self.width())
            if self.panel.isHidden():
                self.split.setSizes([side, int((room - side) * 0.58), int((room - side) * 0.42), 0])

    def _bind(self) -> None:
        """The files on the left and the editor belong to the folder of the talk."""
        folder = self.session.folder if self.session else None
        self.explorer.set_folder(folder)
        if self.bench is not None and self.settings["ide"]:
            self.bench.set_folder(folder)
            self.finder.index = self.bench.index() if folder else None
            if folder:
                self.bench.refresh_index()
        elif folder:
            self.finder.index = index.of(folder, self.store.parent / "dizin")
        else:
            self.finder.index = None

    def explorer_soon(self) -> None:
        if not self.explorer.isHidden():
            self.explorer.soon()

    def open_code(self, path: str, line: int = 0) -> None:
        if self.session is None:
            return
        self.show_bench(True)
        self.bench.open_file(path, line)

    def _commands(self) -> list:
        s = self.settings

        def flip(key):
            s.set(**{key: not s[key]})
            if self.bench:
                self.bench.wear()

        def size(by):
            s.set(editor_size=max(10, min(26, s["editor_size"] + by)))
            if self.bench:
                self.bench.wear()
        page = lambda js: (lambda: self.bench and self.bench.editor.run(js))                                   # noqa: E731
        from code_chat import pty
        return [("Dosya bul", "Ctrl+P", lambda: self.do("files")), ("Projede ara", "Ctrl+Shift+F", lambda: self.do("find")), ("İşlev ya da sınıf bul", "", lambda: self.finder.ask("symbols")), ("Kaydet", "Ctrl+S", page("ide.save")),
                ("Hepsini kaydet", "", page("ide.saveAll")), ("Editörü aç ya da kapat", "Ctrl+E", lambda: self.do("bench")), ("Terminali aç ya da kapat", "Ctrl+`", lambda: self.do("terminal")),
                *((f"Yeni terminal: {name}", "", lambda n=name, a=argv: self.new_terminal(n, a)) for name, argv in pty.shells()), ("Önizlemeyi aç", "", lambda: self.session and self._preview_now()),
                ("Değişiklikleri göster", "", self._changes_pressed), ("Yeni sohbet", "Ctrl+N", self.new), ("Yeni dosya", "", lambda: self.explorer._new(False)), ("Yeni klasör", "", lambda: self.explorer._new(True)), ("Projeyi indir (.zip)", "", lambda: self.download("")),
                ("Otomatik kaydetmeyi aç ya da kapat", "", lambda: flip("autosave")), ("Mini haritayı aç ya da kapat", "", lambda: flip("minimap")), ("Uzun satırları alta kaydır", "", lambda: flip("wrap")),
                ("Kod yazısını büyüt", "", lambda: size(1)), ("Kod yazısını küçült", "", lambda: size(-1)), ("Ayarlar", "Ctrl+,", self.show_settings), ("Durdur", "Esc", self.stop)]

    def _preview_now(self) -> None:
        page = studio.main_page(self.session.folder, [r for r in (self.bench.now if self.bench else "", "index.html") if r])
        self.show_page(page) if page else self.tell("Bu projede doğrudan açılacak bir sayfa yok.")

    def new_terminal(self, name="", argv=None) -> None:
        self.show_bench(True)
        first = not self.bench.terminal_open()
        self.bench.show_terminal(True)
        if not first or name and self.bench._next > 1:
            self.bench.new_terminal(name, argv)

    def do(self, name: str) -> None:
        """A key or a command, from Qt or from the pages."""
        if not self._once(name) or self.page is not None:
            return
        if name in ("files", "commands", "find"):
            if self.finder.isVisible():
                self.finder.hide()
                return
            if self.session is None and name != "commands":
                self.tell("Önce aşağıdan bir proje klasörü seç.")
                return
            self._bind()
            self.finder.ask({"find": "text"}.get(name, name))
        elif name == "bench":
            self.show_bench(self.bench is None or self.bench.isHidden())
        elif name == "terminal":
            on = self.bench is None or self.bench.isHidden() or not self.bench.terminal_open()
            if on:
                self.show_bench(True)
            self.bench.show_terminal(on)
            if not on:
                self.bench.editor.focus()

    def find_here(self) -> None:
        if self.bench is not None and self.bench.editor.focused():
            self.bench.editor.run("ide.find")
        elif self.explorer.isVisible():
            self.explorer.filter.setFocus()
        else:
            self.show_side("talks")
            self.search.setFocus()

    def _about_code(self, d: dict) -> None:
        """The user marked code in the editor and said what to do with it."""
        fence = "`" * max(3, max((len(x) for x in re.findall(r"`+", d["text"])), default=0) + 1)
        where = f"@{d['path']} satır {d['from']}" + (f"–{d['to']}" if d["to"] > d["from"] else "")
        self.say(f"{d['words']}\n\n{where}" + (f"\n{fence}\n{d['text'][:20_000]}\n{fence}\nYalnız bu bölümle ilgilen; başka yeri ancak bunun için zorunluysa değiştir." if d["text"] else ""))

    def _rename_name(self, word: str, path: str) -> None:
        new, ok = QInputDialog.getText(self, "Adını değiştir", f"“{word}” için yeni ad:", text=word)
        new = new.strip()
        if not ok or not new or new == word or self.session is None:
            return
        self.bench.save_all()
        ix = self.bench.index()
        try:
            ix.refresh()
            texts = ix.rename(word, new, path)
        except (ValueError, OSError) as exc:
            self.tell(str(exc))
            return
        if QMessageBox.question(self, "Adını değiştir", f"“{word}” → “{new}”\n{len(texts)} dosyada değişecek:\n" + "\n".join(list(texts)[:12]) + ("\n…" if len(texts) > 12 else "")
                                + "\n\nAynı adı taşıyan başka şeyler varsa onlar da değişir. Geri alınabilir.") == QMessageBox.StandardButton.Yes:
            self.tell(self.session.hand_edit(texts, f"“{word}” adı “{new}” yapıldı."))
            self.bench.look_again()

    def _suggest_code(self, d: dict) -> None:
        def work():
            try:
                brains = self._brains() if self._brains else engine.load_agent().brains()
                off = set(self.settings["off"])
                text = engine.suggestion([b for b in brains if b.name not in off], d["path"], d["before"], d["after"])
            except Exception as exc:                  # noqa: BLE001 - no suggestion; the reason is said under the box
                print(f"[KodAjani] öneri: {type(exc).__name__}: {str(exc)[:200]}")
                text = ""
            self.hint_sig.emit(d["path"], d["at"], text)
        threading.Thread(target=work, daemon=True, name="kod-oneri").start()

    # ── designs and files of the agent ────────────────────────────────────
    def show_design(self, item_id: str, letter: str = "") -> None:
        item = next((i for i in self.session.items if i["id"] == item_id), None) if self.session else None
        if item is None:
            return
        if letter:
            item = {**item, "at": letter}
        self._open_preview(item, self.session.picture_path(item["shot"]) if item.get("shot") else None)

    def show_page(self, path: str) -> None:
        self._open_preview({"path": path, "past": True}, None)

    def _make_room(self, share: float) -> None:
        """Four columns: the talk keeps what it needs, the editor gives up room for the panel."""
        side, whole = 210, self.split.width()
        rest = whole - side - 400
        self.split.setSizes([side, int(rest * (1 - share)), 400, int(rest * share)])

    def _open_preview(self, item: dict, picture) -> None:
        first = self.panel.isHidden()
        self.preview.show_item(self.session.folder, item, picture)
        self.tabs["preview"].show()
        self.show_tab("preview")
        self.panel.show()
        if first and self.bench is not None and self.bench.isVisible():
            self._make_room(0.5)
        elif first:                                   # the page gets the larger half; the list of talks keeps its width
            side, room = self.split.sizes()[0], self.split.width()
            mine = max(460, int((room - side) * 0.44))
            sizes = [side, mine, room - side - mine]
            if self.split.count() > 3:                # the hidden editor
                sizes.insert(1, 0)
            self.split.setSizes(sizes)

    def verdict(self, what: str) -> None:
        """The answer to a design."""
        if what == "change":
            self.entry.setPlaceholderText("Tasarımda neyi değiştireyim?")
            self.entry.setFocus()
        else:
            letter = self.preview.letter if what == "yes" else ""
            if letter:                                       # one of two: the talk goes on with that one
                self.session.pick_design(letter)
            self.say((f"{letter} tasarımını seçtim (tasarim-{letter.lower()}). " if letter else "") + (studio.LIKED if what == "yes" else studio.AGAIN))

    def say(self, text: str) -> None:
        """A button that speaks for the user. What is half written in the box stays there."""
        if self.session and self.session.send(text):
            self._stick = True
            if not self._clock.isActive():
                self._busy("Hazırlanıyor")

    def open_file(self, path: str) -> None:
        if path.lower().endswith((*studio.PAGES, ".svg")):
            self.show_page(path)
            return
        p = (self.session.folder / path).resolve()
        if not p.is_file():
            self.note.setText(f"{path} artık yok.")
        elif p.suffix.lower() in studio.OPENED:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        else:                                         # a program is not started from here; its folder is shown
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.parent)))

    def download(self, path: str, b=None) -> None:
        """A file, or with '' the whole project as .zip, into Downloads. A big folder takes a while, so it is packed beside the window."""
        if not self.session:
            return
        source = self.session.folder / path if path else self.session.folder
        if b is not None:
            b.setEnabled(False)
        self.note.setText("İndiriliyor…")

        def work():
            try:
                self.saved_sig.emit(b, str(studio.take_away(source)), "")
            except OSError as exc:
                self.saved_sig.emit(b, "", str(exc)[:200])
        threading.Thread(target=work, daemon=True, name="kod-indir").start()

    def _saved(self, b, where: str, problem: str) -> None:
        try:
            if b is not None:
                b.setEnabled(True)
        except RuntimeError:                          # the row was drawn again meanwhile
            pass
        self.note.setText(f"İndirilemedi: {problem}" if problem else f"İndirildi: {Path(where).name} · {Path(where).parent}")

    def eventFilter(self, thing, e):
        if e.type() == QEvent.Type.Resize and thing is self.area.viewport():
            side = max(24, (e.size().width() - READ_WIDTH) // 2)
            self.talk.setContentsMargins(side, 4, side, 26)
        elif e.type() == QEvent.Type.Resize and thing is self.dock and getattr(self, "_narrow", None) not in (None, e.size().width() < 600):
            QTimer.singleShot(0, self._draw_choices)
        return super().eventFilter(thing, e)

    # ── folder, permission, model ─────────────────────────────────────────
    def _popup_at(self, m, b) -> None:
        at = b.mapToGlobal(b.rect().topLeft())
        at.setY(at.y() - m.sizeHint().height() - 4)       # above the button: the box stands at the bottom
        m.popup(at)

    def _folder_menu(self, b):
        m = menu(self)
        if self.session and self.session.items:
            m.addAction(str(self.session.folder)).setEnabled(False)
            m.addAction("Klasörü aç", self._reveal)
            m.addAction("Başka klasörde yeni sohbet…", self._choose_folder)
        else:
            seen = list(dict.fromkeys(s["folder"] for s in engine.sessions(self.store) if Path(s["folder"]).is_dir()))[:6]
            for f in seen:
                m.addAction(Path(f).name, lambda f=f: self.open_folder(f)).setToolTip(f)
            if seen:
                m.addSeparator()
            m.addAction("Klasör seç…", self._choose_folder)
            m.addAction("Yeni proje olarak başla", self._no_folder)
        self._popup_at(m, b)

    def _mode_menu(self, b):
        m = menu(self)
        for key, tip in ((engine.ASK, "Her dosya değişikliği ve komuttan önce sorar"), (engine.EDITS, "Dosyaları düzenler, komuttan önce sorar"),
                         (engine.FULL, "Sormadan çalışır; yalnız GitHub'a göndermeyi ve bağlantıları sorar"), (engine.PLAN, "Hiçbir şeyi değiştirmez, inceler ve plan yazar")):
            a = m.addAction(engine.MODES[key] + ("\t✓" if key == self._mode else ""), lambda k=key: self._set_mode(k))
            a.setToolTip(tip)
        self._popup_at(m, b)

    def _model_menu(self, b):
        m = menu(self)
        m.addAction("Otomatik" + ("\t✓" if not self._model else ""), lambda: self._set_model("")).setToolTip("Sırayla en iyisi; yanıt vermezse sıradaki sürdürür")
        if self.names:
            m.addSeparator()
        for n in self.names:
            what, who = model_name(n)
            m.addAction(f"{what}\t{'✓' if n == self._model else who}", lambda n=n: self._set_model(n))
        m.addSeparator()
        m.addAction("Model ayarları…", lambda: self.show_settings("modeller"))
        self._popup_at(m, b)

    def fresh(self) -> bool:
        """Is nothing said on this page yet? Then a new default counts for it too."""
        return not (self.session and self.session.items)

    def _set_mode(self, mode):
        self._mode = mode
        if self.session:
            self.session.mode = mode
        self._draw_choices()

    def _set_model(self, name):
        self._model = name
        if self.session:
            self.session.model = name
        self._draw_choices()

    def _draw_choices(self):
        s = self.session
        folder = s.folder.name if s and s.folder != self._made else "Yeni proje"
        narrow = self._narrow = self.dock.width() < 600              # beside an open panel: whole short words instead of cut long ones
        self.folder_btn.setText("" if narrow else " " + shorten(folder, self.folder_btn.font(), 170))
        self.folder_btn.setToolTip(str(s.folder) if s else "Klasör seçmezsen Masaüstü'ndeki proje klasöründe yeni bir proje açılır")
        self.mode_btn.setText(({"ask": "Sorar", "edits": "Düzenler", "full": "Tam yetki", "plan": "Plan"}[self._mode] if narrow else engine.MODES[self._mode]) + " ")
        self.mode_btn.setToolTip(engine.MODES[self._mode] + ". Shift+Tab ile değişir")
        self._draw_facts()
        self.model_btn.setText((model_name(self._model)[0] if self._model else "Otomatik") + " ")

    def _find_models(self):
        try:
            names = [b.name for b in (self._brains() if self._brains else engine.load_agent().brains())]
            self.models_sig.emit(list(dict.fromkeys(names)), "")
        except Exception as exc:                      # noqa: BLE001 - shown under the box
            self.models_sig.emit([], f"{type(exc).__name__}: {str(exc)[:160]}")

    def _on_models(self, names, problem):
        self.names = names
        self.note.setText("" if names else problem or "Henüz bir model yok. Ayarlar → Modeller'den ücretsiz bir anahtar ekle.")
        self._draw_choices()
        if self.page is not None and self.page.section == "modeller":
            self.page.show_section("modeller")

    # ── conversations ─────────────────────────────────────────────────────
    def refresh_list(self):
        self.list.clear()
        want = self.search.text().strip().casefold()
        rows = [s for s in engine.sessions(self.store) if not want or want in f"{s['title']} {Path(s['folder']).name}".casefold() or len(want) > 2 and _says(s["path"], want)]
        self.recent.setText("Bulunanlar" if want and rows else "Bulunamadı" if want else "Sohbetler")
        self.recent.setVisible(bool(rows or want))
        for s in rows:
            live = hub.get(s["id"])
            item = QListWidgetItem(("●  " if live and live.busy else "") + " ".join(s["title"].split()))
            item.setData(Qt.ItemDataRole.UserRole, str(s["path"]))
            item.setToolTip(f"{s['title'][:300]}\n{s['folder']}\n{time.strftime('%d.%m.%Y %H:%M', time.localtime(s['updated']))}")
            self.list.addItem(item)
            if self.session and s["id"] == self.session.id:
                self.list.setCurrentItem(item)

    def _list_menu(self, pos):
        item = self.list.itemAt(pos)
        if item is None:
            return
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        m = menu(self)
        m.addAction("Adını değiştir…", lambda: self._rename(path))
        m.addAction("Yazı olarak kaydet…", lambda: self._write_out(path))
        m.addSeparator()
        m.addAction("Sil", lambda: self._delete(path))
        m.popup(self.list.mapToGlobal(pos))

    def _rename(self, path: Path):
        try:
            s = hub.get(path.stem) or engine.Session.load(path)
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Kod Ajanı", f"Bu sohbet açılamadı: {exc}")
            return
        name, ok = QInputDialog.getText(self, "Adını değiştir", "Yeni ad", text=s.title)
        if ok and name.strip():
            s.title = " ".join(name.split())[:200]
            s.save()
            if s is self.session:
                self.title.setText(s.title)
            self.refresh_list()

    def _write_out(self, path: Path):
        from code_chat.settings_page import written
        to = QFileDialog.getSaveFileName(self, "Kaydet", str(Path.home() / "sohbet.md"), "Yazı (*.md)")[0]
        if to:
            try:
                Path(to).write_text(written(json.loads(path.read_text(encoding="utf-8"))), encoding="utf-8")
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Kod Ajanı", f"Kaydedilemedi: {exc}")

    def forget_all(self):
        """Every conversation goes, with its copies and attachments. The page asked first."""
        self._show(None)
        for row in engine.sessions(self.store):
            hub.forget(row["id"])
            row["path"].unlink(missing_ok=True)
            for tail in (".geri", ".ekler"):
                shutil.rmtree(self.store / (row["id"] + tail), ignore_errors=True)
        self.refresh_list()

    def _set_temporary(self, on):
        self._temporary = on
        if self.session and not self.session.items:
            self.session.temporary = on

    def _delete(self, path: Path):
        live = hub.get(path.stem)
        if live and live.busy:
            QMessageBox.information(self, "Kod Ajanı", "Bu sohbet çalışıyor; önce durdur.")
            return
        if QMessageBox.question(self, "Sohbeti sil", "Bu sohbet ve geri alma kopyaları silinsin mi? Proje dosyalarına dokunulmaz.") != QMessageBox.StandardButton.Yes:
            return
        try:
            (live or engine.Session.load(path)).delete()
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, "Kod Ajanı", f"Silinemedi: {exc}")
        hub.forget(path.stem)
        if self.session and self.session.id == path.stem:
            self._show(None)
        self.refresh_list()

    def new(self):
        """An empty page; the folder is chosen in the box, or a new project is made when the first message goes."""
        self._show(None)
        self.list.clearSelection()
        self.entry.setFocus()

    def _choose_folder(self):
        start = str(self.session.folder.parent) if self.session else str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Proje klasörü", start)
        if folder:
            self.open_folder(folder)

    def _no_folder(self):
        if self.session and not self.session.items and self.session.folder != self._made:
            self._show(None)

    def open_folder(self, folder) -> bool:
        why = engine.refusal(Path(folder))
        if why:
            QMessageBox.information(self, "Kod Ajanı", why)
            return False
        s = self.session
        if s and not s.items and not s.busy:          # nothing was said yet: the same page, with what was attached to it
            self._unmake()
            s.folder = Path(folder).resolve()
            self._draw_choices()
            self._bind()
        else:
            self._show(self._start(folder))
        self.entry.setFocus()
        return True

    def _start(self, folder):
        s = hub.start(folder, self.store, self._brains)
        s.mode, s.model, s.temporary = self._mode, self._model, self._temporary
        return s

    def _begin(self):
        """The first message or file without a chosen folder: a new project, named after what was written."""
        from core.identity import projects_home
        folder = _free_name(projects_home(), self.entry.toPlainText())
        try:
            folder.mkdir(parents=True)
        except OSError as exc:
            QMessageBox.warning(self, "Kod Ajanı", f"Proje klasörü açılamadı: {exc}")
            return None
        self._made = folder.resolve()
        self.session = self._start(folder)
        hub.current["id"] = self.session.id
        self._draw_choices()
        return self.session

    def _unmake(self):
        """Take back a folder made for a talk that never began. Only an empty one can go."""
        if self._made is not None:
            try:
                self._made.rmdir()
            except OSError:
                self._made = None                     # something is in it: it stays
        self._made = None

    def open_path(self, path):
        try:
            s = hub.open_path(path, self._brains)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, "Kod Ajanı", f"Bu sohbet açılamadı: {exc}")
            return
        self._show(s)

    def show_session(self, session_id: str, page: str = "") -> None:
        """Bring one conversation up (FRIDAY's voice started it). page: "design" opens what was made, "A" / "B" one of two."""
        s = hub.get(session_id)
        if s is not None and s is not self.session:
            self._show(s)
        if s is not None and page == "changes":
            self._show_changes()
        elif s is not None and page:
            many, letter = arena.designs(s.folder), page if page in ("A", "B") else arena.read(s.folder).get("pick") or ""
            if many:
                self._open_preview({"path": "", "variants": many, "at": letter or many[0]["letter"], "past": True}, None)
            elif (s.folder / "index.html").is_file():
                self.show_page("index.html")

    def _show(self, s):
        if s is not self.session and self.session is not None and not self.session.items and not self.session.busy:
            self._unmake()
            hub.forget(self.session.id)
        elif s is not self.session and self.session is not None and self.session.temporary and not self.session.busy:
            self.session.delete()
            hub.forget(self.session.id)
        self.session = s
        self.git.set_folder(s.folder if s else None)
        hub.current["id"] = s.id if s else ""
        QTimer.singleShot(0, self._bind)
        self._mode, self._model = (s.mode, s.model) if s else (self.settings["mode"], self.settings["model"])
        self._temporary = bool(s and s.temporary)
        self.temp_btn.setChecked(self._temporary)
        self.entry.enter_sends = self.settings["enter_sends"]
        self.ready.clear()
        self._draw_chips()
        self.popup.hide()
        self.entry.menu_open = False
        self.rows.clear()
        self._stick = True
        while self.talk.count() > 2:                  # the waiting line and the stretch stay
            w = self.talk.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.panel.hide()
        self.tabs["preview"].hide()
        self.show_tab("changes")
        self.changes_btn.hide()
        self.queue.hide()
        self.title.setText(s.title if s else "")
        self._draw_choices()
        items = list(s.items) if s else []
        if len(items) > SHOWN:
            self.talk.insertWidget(0, label(f"Önceki {len(items) - SHOWN} satır gösterilmiyor; ajan hatırlıyor.", 13, P.DIM))
        for item in items[-SHOWN:]:
            self._put(item)
        last = next((i for i in reversed(items) if i["kind"] == "end" and i.get("files")), None)
        if last:
            self._fill_changes(last)
        shown = next((i for i in reversed(items) if i["kind"] == "design"), None)
        if shown and not shown.get("past"):           # it still waits for an answer
            self.show_design(shown["id"])
        self._draw_page()
        if s and s.busy:
            self._busy("Çalışıyor")
        else:
            self._idle()
        self.refresh_list()

    def _draw_page(self):
        """Nothing said yet: the box stands in the middle under one question. After that the talk has the room."""
        fresh = not self.rows
        for w in (self.above, self.hello, self.below):
            w.setVisible(fresh)
        self.area.setVisible(not fresh)
        self.reveal_btn.setVisible(not fresh)
        self.down_btn.setVisible(not fresh)
        self.temp_btn.setVisible(fresh or bool(self.session and self.session.temporary))
        self.temp_btn.setEnabled(fresh)
        self.entry.setPlaceholderText("Ne yapmak istiyorsun?" if fresh else "Yanıtla…")

    # ── talking ───────────────────────────────────────────────────────────
    def send(self):
        text = self.entry.toPlainText().strip()
        if not text and not self.ready:
            return
        if text and not self.ready and self.command(text):
            self._sent_words.append(text)
            if self.entry.toPlainText().strip() == text:     # a command may have put words of its own there
                self.entry.clear()
            return
        text = commands.rewritten(text, {k["name"] for k in self._skills().all(self.session.folder if self.session else None) if k["on"]})
        s = self.session or self._begin()
        if s and not s.items and s.folder == self._made and s.folder.name.startswith("yeni_proje"):      # made for a file, before anything was written
            named = _free_name(s.folder.parent, text)
            try:
                if not named.name.startswith("yeni_proje"):
                    s.folder = self._made = s.folder.rename(named)
            except OSError as exc:
                print(f"[KodAjani] klasör adı kaldı: {type(exc).__name__}")
        if s and s.send(text, [f["id"] for f in self.ready], typed=True):
            self._sent_words.append(text)
            self._back_at, self.entry.browsing = -1, False
            self._made = None                         # the project is in use from here on
            self._bind()
            self.entry.clear()
            self.ready.clear()
            self._draw_chips()
            self._draw_choices()
            self._stick = True
            if not self._clock.isActive():
                self._busy("Hazırlanıyor")

    def stop(self):
        if self.session and self.session.busy:
            self.session.stop()
            self._what = "Durduruluyor"
            self._tick()

    def undo(self, item_id):
        if self.session:
            said = self.session.undo(item_id)
            if self.session.busy:
                self.note.setText(said)

    def last_end(self) -> str:
        return next((i["id"] for i in reversed(self.session.items) if i["kind"] == "end"), "") if self.session else ""

    def last_words(self, end_id: str) -> str:
        """The answer that stands above this end line."""
        out, items = "", self.session.items if self.session else []
        for i in items:
            if i["id"] == end_id:
                return out
            out = "" if i["kind"] == "user" else i["text"] if i["kind"] == "assistant" else out
        return ""

    def _reveal(self):
        if self.session:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.session.folder)))

    # ── files and pictures ────────────────────────────────────────────────
    def _choose_files(self):
        self.take(QFileDialog.getOpenFileNames(self, "Resim ya da dosya ekle")[0])

    def take(self, given):
        """Paths, or a picture from the clipboard. Reading a long PDF takes a while, so it is done beside the window."""
        if isinstance(given, list) and not given:
            return
        s = self.session or self._begin()
        if isinstance(given, QImage):
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            given.save(buffer, "PNG")
            jobs = [lambda d=bytes(buffer.data()): s.attach_picture(d)]
        else:
            jobs = [lambda p=p: s.attach(p) for p in given[:20]]
        if not s.busy:
            self.note.setText("Ekleniyor…")

        def work():
            for job in jobs:
                try:
                    self.taken_sig.emit(s, job(), "")
                except extras.CannotRead as exc:
                    self.taken_sig.emit(s, None, str(exc))
                except Exception as exc:              # noqa: BLE001 - said under the box
                    self.taken_sig.emit(s, None, f"Eklenemedi: {str(exc)[:200]}")
        threading.Thread(target=work, daemon=True, name="kod-ek").start()

    def _taken(self, s, got, problem):
        if s is not self.session:
            return
        if not s.busy:
            self.note.setText(problem)
        elif problem:
            QMessageBox.information(self, "Kod Ajanı", problem)
        if got:
            self.ready.append(got)
            self._draw_chips()

    def _draw_chips(self):
        while self.chips.count() > 1:
            w = self.chips.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for f in self.ready:
            name = QFontMetrics(font(13)).elidedText(f["name"], Qt.TextElideMode.ElideMiddle, 170)
            b = button(name + "   ×", "plain", 13, 34)
            b.setToolTip(f["name"] + "\nÇıkarmak için tıkla")
            if f["kind"] == "image":
                b.setIcon(QIcon(str(self.session.picture_path(f["id"]))))
                b.setIconSize(QSize(22, 22))
            b.clicked.connect(lambda _c, i=f["id"]: self._drop_chip(i))
            self.chips.insertWidget(self.chips.count() - 1, b)

    def _drop_chip(self, file_id):
        self.ready[:] = [f for f in self.ready if f["id"] != file_id]
        self._draw_chips()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if len(paths) == 1 and Path(paths[0]).is_dir():
            self.open_folder(paths[0])
        else:
            self.take(paths)
        e.acceptProposedAction()

    # ── "/" for skills, "@" for files of the project ──────────────────────
    def _suggest(self):
        before = self.entry.toPlainText()[:self.entry.textCursor().position()]
        m = re.search(r"(?:^/([\w-]*)|(?:^|\s)@([^\s@]*))$", before)
        rows = []
        if m:
            if m.group(1) is not None:
                rows = commands.listed(m.group(1), self._skills().all(self.session.folder if self.session else None))
            elif self.session:
                want = m.group(2).lower()
                rows = [("@" + f, "") for f in self._project_files() if want in f.lower()]
                rows.sort(key=lambda r: (want not in r[0].rsplit("/", 1)[-1].lower(), len(r[0])))
        self.popup.clear()
        for word, about in rows[:60]:
            item = QListWidgetItem(shorten(word + (f"   {about}" if about else ""), self.popup.font(), max(300, self.popup.width() - 60), Qt.TextElideMode.ElideRight))
            item.setToolTip(about)
            item.setData(Qt.ItemDataRole.UserRole, word)
            self.popup.addItem(item)
        self.entry.menu_open = bool(rows)
        self.popup.setVisible(bool(rows))
        if rows:
            self.popup.setCurrentRow(0)
            self.popup.setFixedHeight(min(8, len(rows)) * self.popup.sizeHintForRow(0) + 14)

    def _project_files(self) -> list[str]:
        folder, now = self.session.folder, time.monotonic()
        if getattr(self, "_files_of", None) != folder or now - self._files_at > 15:
            out = []
            for root, dirs, files in os.walk(folder):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ("node_modules", "venv", "__pycache__", "dist", "build"))
                out += [(Path(root) / f).relative_to(folder).as_posix() for f in sorted(files) if not f.startswith(".")]
                if len(out) > 4000:
                    break
            self._files_of, self._files_at, self._files_list = folder, now, out
        return self._files_list

    def _menu_key(self, key):
        n = self.popup.count()
        if key == Qt.Key.Key_Escape:
            self.popup.hide()
            self.entry.menu_open = False
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.popup.setCurrentRow((self.popup.currentRow() + (1 if key == Qt.Key.Key_Down else -1)) % n)
        else:
            self._pick()

    def _call(self, fn) -> None:
        fn()

    def back_to(self, item_id: str) -> None:
        p = next((p for p in self.session.points() if p["id"] == item_id), None) if self.session and not self.session.busy else None
        if p:
            self._rewind_how(p)

    def answered(self, end_id: str) -> bool:
        """Has the user written something since this turn ended?"""
        for i in reversed(self.session.items if self.session else []):
            if i["id"] == end_id:
                return False
            if i["kind"] == "user":
                return True
        return False

    def _refresh_ends(self) -> None:
        for row in list(self.rows.values()):
            if row.item["kind"] == "end" and row.item["id"] in self.rows:
                item, row.item = row.item, {}
                row.set(item)

    def _pick_answer(self, n: int) -> None:
        ask = self.session and self.session._ask
        item = next((i for i in self.session.items if i["id"] == ask["id"]), None) if ask else None
        if item:
            choices = ["yes", "no"] if item.get("ask") in ("send", "delete", "look") else ["yes", "always", "no"]
            if n < len(choices):
                self.session.answer(item["id"], choices[n])

    def _pick(self):
        item = self.popup.currentItem()
        if item is None:
            return
        cursor = self.entry.textCursor()
        before = self.entry.toPlainText()[:cursor.position()]
        back = len(re.search(r"[/@][^\s@]*$", before).group(0))
        cursor.movePosition(cursor.MoveOperation.Left, cursor.MoveMode.KeepAnchor, back)
        cursor.insertText(item.data(Qt.ItemDataRole.UserRole) + " ")
        self.popup.hide()
        self.entry.menu_open = False
        self.entry.setFocus()

    def _skills(self):
        return self.session.skills if self.session else extras.Skills(self.store.parent / "eklentiler")

    def show_settings(self, section: str = "genel"):
        from code_chat.settings_page import SettingsPage
        if self.page is not None:
            self.page.show_section(section)
            return
        self.page = page = SettingsPage(self, self, section)
        page.closed.connect(self._settings_closed)
        page.relook.connect(self.rebuild, Qt.ConnectionType.QueuedConnection)
        page.opened.connect(self.open_folder)
        page.models_changed.connect(lambda: threading.Thread(target=self._find_models, daemon=True, name="kod-modelleri").start())
        self.split.hide()
        self.outer.addWidget(page)

    def _settings_closed(self):
        if self.page is not None:
            self.page.hide()
            self.page.deleteLater()
            self.page = None
        self.entry.enter_sends = self.settings["enter_sends"]
        self.split.show()
        if self.settings["ide"] or self.bench is not None and not self.bench.isHidden():
            self.show_bench(self.settings["ide"])
        if self.bench is not None:
            self.bench.wear()
        self.refresh_list()
        self.entry.setFocus()

    def escape(self):
        """Esc: the open list, then the settings page, then the running work; with none of them, back to FRIDAY."""
        if self.entry.menu_open:
            self._menu_key(Qt.Key.Key_Escape)
        elif self.finder.isVisible():
            self.finder.hide()
        elif self.page is not None:
            self.page.close_page()
        elif self.bench is not None and (self.bench.editor.focused() or self.bench.terminal is not None and self.bench.terminal.focused()):
            pass                                      # Esc belongs to the editor and to the shell
        elif self.session and self.session.busy:
            self.stop()
        elif not self.inside and self.twice():
            pass
        elif self.inside:
            self.closed.emit()

    def _call_out(self):
        """Work ended or waits for a yes while the user looks elsewhere."""
        window = self.window()
        if self.settings["notify"] and not window.isActiveWindow():
            QApplication.alert(window)

    # ── what the engine reports ───────────────────────────────────────────
    def _on_event(self, s, kind, data):
        if kind in ("aside", "hand"):                        # the mouse is one: whichever talk uses it
            self.step_aside(data) if kind == "aside" else self.show_hand(s, data)
            return
        if kind == "state" and not data["busy"] or kind == "title":
            QTimer.singleShot(0, self.refresh_list)
        if kind == "state" and not data["busy"] or kind == "item" and data.get("status") == "ask":
            self._call_out()
        if s is not self.session:
            if kind == "state" and not data["busy"] and s.temporary:      # left while it worked: nothing of it stays
                s.delete()
                hub.forget(s.id)
            return
        if kind == "item":
            self._put(data)
            self.entry.asking = s._ask is not None
            if data["kind"] in ("plan", "end"):
                self._draw_todo()
            if data["kind"] == "user":                         # what was the last end is not any more: its plan is answered
                self._refresh_ends()
            if data["kind"] == "end" and data.get("files"):
                self._fill_changes(data)
            if data["kind"] == "design":
                if not data.get("past"):
                    self.show_design(data["id"])
                elif self.preview.item.get("id") == data["id"]:
                    self.preview.set_asking(False)
            if data["kind"] == "tool" and data.get("status") == "ok" and data["tool"] in ("write_file", "edit_file", "save_attachment", "make_image"):
                self.preview.changed()
                self._watch_it_grow(data)
            if data["kind"] == "user":
                self._grown = False
            if data["kind"] == "end" or data["kind"] == "tool" and data.get("status") in ("ok", "fail") and data["tool"] in ("write_file", "edit_file", "run", "delete_file", "move_file", "make_image", "export_page", "save_attachment", "try_page", "shell", "console", "use_computer"):
                self.explorer_soon()
                if self.bench is not None:
                    self.bench.look_again()
                    if data["kind"] == "end" and data.get("files"):
                        self.bench.refresh_index()
        elif kind == "drop":
            row = self.rows.pop(data, None)
            if row is not None:
                row.hide()
                row.deleteLater()
        elif kind == "state":
            self._busy(data["what"]) if data["busy"] else self._idle()
        elif kind == "title":
            self.title.setText(data)
        elif kind == "mode":
            self._set_mode(data)
        elif kind == "queued":
            self.queue.setVisible(bool(data))
            self.queue.setText("Sırada: " + " · ".join(" ".join(x.split())[:120] for x in data))
        elif kind == "unsent":
            now = self.entry.toPlainText()
            self.entry.setPlainText(data["text"] + ("\n" + now if now else ""))
            self.ready = [s.files[f] for f in data["files"] if f in s.files] + self.ready
            self._draw_chips()
        elif kind == "problem":
            self.note.setText(data)
        elif kind == "reload":
            self._show(s)
        elif kind in ("jobs", "goal"):
            self._draw_facts()
            if "Arka plan işleri" in self._cards and self._cards["Arka plan işleri"] in self.rows:
                self._do_tasks("")

    def _put(self, item):
        row = self.rows.get(item["id"])
        if row is not None:
            row.set(item)
            if item["kind"] == "tool":
                row.group.refresh()
            return
        first = not self.rows
        row = self.rows[item["id"]] = Row(self, item)
        at = self.talk.count() - 2
        if item["kind"] == "tool":
            last = self.talk.itemAt(at - 1).widget() if at else None
            if not isinstance(last, Group):
                last = Group(self)
                self.talk.insertWidget(at, last)
            row.group = last
            last.add(row)
            if self.settings["details"] and not last.open:
                last.toggle()
        else:
            self.talk.insertWidget(at, row)
        if first:
            self._draw_page()

    def _busy(self, what):
        if not self._clock.isActive():
            self._busy_since = time.monotonic()
            self._clock.start()
        self._what = what.split(" · ")[0]
        self.note.setText("")
        self._draw_send()
        self._tick()

    def _idle(self):
        self._clock.stop()
        self.waiting.say("")
        full = self.session.context() if self.session else 0
        if full >= 50:
            self.note.setText(f"Bu sohbetin %{full} kadarı dolu. Dolunca en eski adımlar özetlenir; yeni bir iş için yeni sohbet aç.")
        elif not self.note.text().startswith("Henüz bir model yok"):
            self.note.setText("")
        self.entry.asking = False
        self._draw_todo()
        self._draw_facts()
        self._draw_send()

    def _draw_send(self):
        busy, words = bool(self.session and self.session.busy), bool(self.entry.toPlainText().strip() or self.ready)
        self.stop_btn.setVisible(busy)
        self.send_btn.setVisible(not busy or words)
        self.send_btn.setToolTip("Sıraya ekle (Enter)" if busy else "Gönder (Enter)")
        self.send_btn.setStyleSheet(round_css(words))
        self.send_btn.setIcon(icon("up", P.SIDE if words else P.DIM, 19))

    def _tick(self):
        secs = int(time.monotonic() - self._busy_since)
        live = self.session and any(i.get("live") for i in self.session.items[-2:])
        asks = self.session and self.session._ask
        took = f"  {secs // 60} dk {secs % 60} sn" if secs >= 60 else f"  {secs} sn" if secs >= 3 else ""
        self.waiting.say("" if live or asks else self._what + took)

    def _scrolled(self, value):
        sb = self.area.verticalScrollBar()
        self._stick = value >= sb.maximum() - 60

    # ── the changed files ─────────────────────────────────────────────────
    def show_changes(self, item_id):
        item = next((i for i in self.session.items if i["id"] == item_id), None) if self.session else None
        if item:
            self._fill_changes(item)
            self._show_changes()

    def open_rival(self, item_id: str, n: int, page: str) -> None:
        """One solution of a race, still outside the project, in the owner's own browser."""
        folder = self.session.race_folder(item_id, n)
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl(studio.shelf(folder).url(page)))
        else:
            self.tell("Bu çözüm artık durmuyor.")

    def _remark(self, item, path: str, part: str) -> None:
        """A word about one place of a change; they are gathered and sent together."""
        text, ok = QInputDialog.getMultiLineText(self, "Yorum", f"{path} için ne değişsin ya da ne soruyorsun?")
        if ok and text.strip():
            self._remarks.setdefault(item["id"], []).append((path, part, text.strip()[:2000]))
            self._fill_changes(item)

    def _send_remarks(self, item) -> None:
        rows = self._remarks.pop(item["id"], [])
        if rows:
            self.say("Değişikliklere şu yorumları yazdım; her birini yerine getir ya da cevapla:\n\n" + "\n\n".join(f"{n}. {path}: {text}\n```diff\n{part[:1500]}\n```" for n, (path, part, text) in enumerate(rows, 1)))
        self._fill_changes(item)

    def _judge(self, item_id: str, fn) -> None:
        said = fn()
        item = next(i for i in self.session.items if i["id"] == item_id)
        QTimer.singleShot(0, lambda: self._fill_changes(item))        # after the click is over: the button goes with the drawing
        if said:
            self.tell(said)
        if self.bench is not None:
            self.bench.look_again()
        self.explorer_soon()

    def _compare(self, item_id: str, path: str) -> None:
        item = next(i for i in self.session.items if i["id"] == item_id)
        try:
            before, now = self.session._before(item, path) or b"", (self.session.folder / path).read_bytes() if (self.session.folder / path).is_file() else b""
        except OSError as exc:
            self.tell(str(exc))
            return
        self.show_bench(True)
        self.bench.editor.run("ide.diff", path, before.decode("utf-8", "replace").replace("\r\n", "\n"), now.decode("utf-8", "replace").replace("\r\n", "\n"))

    def _fill_changes(self, item):
        clear(self.files)
        files = item.get("files") or []
        self.changes_btn.setText(f"{len(files)} değişiklik")
        self.changes_btn.show()
        waiting = self._remarks.get(item["id"]) or []
        if waiting:
            send = button(f"{len(waiting)} yorumu gönder", "main", 13, 30)
            send.setToolTip("\n".join(f"{p}: {t}" for p, _d, t in waiting))
            send.clicked.connect(lambda: QTimer.singleShot(0, lambda: self._send_remarks(item)))
            self.files.addWidget(send, 0, Qt.AlignmentFlag.AlignLeft)
        for f in files:
            row = QHBoxLayout()
            row.setSpacing(8)
            name = button(shorten(f["path"], font(14), 300, Qt.TextElideMode.ElideMiddle), "quiet", 14, 30)
            name.setToolTip(f["path"] + "\nKlasörde göster")
            name.setStyleSheet(name.styleSheet() + f"QPushButton {{ color: {P.TEXT}; padding: 0 6px; margin-left: -6px; }}")
            name.clicked.connect(lambda _c, p=f["path"]: QDesktopServices.openUrl(QUrl.fromLocalFile(str((self.session.folder / p).parent))))
            row.addWidget(name)
            for w in counts(f["add"], f["del"]):
                row.addWidget(w)
            if f.get("new"):
                row.addWidget(label("yeni", 13, P.DIM))
            row.addStretch(1)
            state, mine = f.get("state"), f["path"] in (item.get("undo") or {})
            if state == "back" or state == "kept":
                row.addWidget(label("geri alındı" if state == "back" else "kabul edildi", 13, P.DIM if state == "back" else P.GREEN))
            acts = QHBoxLayout()
            acts.setContentsMargins(0, 0, 0, 2)
            acts.setSpacing(2)
            if mine:
                see = button("Karşılaştır", "quiet", 13, 28)
                see.setToolTip("Eski ve yeni hâlini editörde yan yana açar")
                see.clicked.connect(lambda _c, p=f["path"]: self._compare(item["id"], p))
                acts.addWidget(see)
                if state != "kept":
                    yes = button("Kabul et", "quiet", 13, 28)
                    yes.clicked.connect(lambda _c, p=f["path"]: self._judge(item["id"], lambda: self.session.accept(item["id"], p)))
                    acts.addWidget(yes)
                no = button("Reddet", "quiet", 13, 28)
                no.setToolTip("Bu dosyayı eski hâline döndürür")
                no.clicked.connect(lambda _c, p=f["path"]: self._judge(item["id"], lambda: self.session.undo(item["id"], p)))
                acts.addWidget(no)
                acts.addStretch(1)
            holder = QWidget()
            row.setContentsMargins(0, 8, 0, 0)
            holder.setLayout(row)
            self.files.addWidget(holder)
            if mine:
                tools = QWidget()
                tools.setLayout(acts)
                self.files.addWidget(tools)
            if f["diff"] and state != "back":
                parts = re.split(r"(?m)^(?=@@ )", f["diff"])[1:]
                if len(parts) < 2 or len(parts) > 30 or not mine or f.get("new"):
                    self.files.addWidget(CodeBox(None, diff_html(f["diff"]), f["diff"], 460))
                    self.files.addWidget(self._remark_btn(item, f["path"], f["diff"]), 0, Qt.AlignmentFlag.AlignRight)
                    continue
                for n, part in enumerate(parts):      # each place on its own, to be refused on its own
                    self.files.addWidget(CodeBox(None, diff_html(part), part, 300))
                    no = button("Bu parçayı reddet", "quiet", 12, 26)
                    no.clicked.connect(lambda _c, p=f["path"], k=n: self._judge(item["id"], lambda: self.session.reject_part(item["id"], p, k)))
                    line = QWidget()
                    side = QHBoxLayout(line)
                    side.setContentsMargins(0, 0, 0, 0)
                    side.setSpacing(2)
                    side.addWidget(self._remark_btn(item, f["path"], part))
                    side.addWidget(no)
                    self.files.addWidget(line, 0, Qt.AlignmentFlag.AlignRight)
        self.files.addStretch(1)

    def _remark_btn(self, item, path: str, part: str) -> QPushButton:
        b = button("Yorum yaz", "quiet", 12, 26)
        b.setToolTip("Bu yer için ajana söyleyeceğini yaz; birkaç yorum birikince birlikte gönderilir")
        b.clicked.connect(lambda: self._remark(item, path, part))
        return b

    def shutdown(self) -> None:
        if self.session and not self.session.items and not self.session.busy:
            self._unmake()
        if self.bench is not None:
            self.bench.save_all()
            end = time.monotonic() + 1.5
            while self.bench.dirty and self.settings["autosave"] and time.monotonic() < end:
                QApplication.processEvents()
                time.sleep(0.01)
            self.bench.shutdown()
        self.explorer.set_folder(None)
        self.panel.hide()                             # the page in it stops with it
        studio.stop_apps()
        control.stop_jobs()
        self._loop_clock.stop()
        self._watch_clock.stop()
        self._mic_clock.stop()
        if self._recorder is not None:
            self._recorder.stop()
            self._recorder = None
            self._unhush()
        if self._strip is not None:
            self._strip.close()
        hub.unlisten(self._listener)
        for s in hub.busy():
            s.stop()
            worker = s._worker
            if worker:
                worker.join(4)
