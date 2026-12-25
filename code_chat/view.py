"""The screen of Kod Ajanı: conversations on the left, the talk in the middle, the changed files on the right.

`CodeChatView` is one plain QWidget with no window of its own, so FRIDAY can place it inside its window later;
`__main__.py` shows it alone. Everything the engine reports arrives through one signal, on the Qt thread.
"""
from __future__ import annotations

import html
import re
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QBuffer, QEvent, QIODevice, QPointF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QFontMetrics, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut, QTextDocument, QTextOption
from PyQt6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
                             QSplitter, QToolButton, QVBoxLayout, QWidget)

from code_chat import engine, extras, hub
from gui.style import MONO_CSS, btn_css, px_font, scroll_css
from gui.theme import C

SHOWN = 250                       # rows of a long conversation drawn at once
READ_WIDTH = 860
NAMES = {"read_file": "Okudu", "list_files": "Klasöre baktı", "search": "Aradı", "fetch_url": "Sayfa okudu",
         "write_file": "Yazdı", "edit_file": "Düzenledi", "run": "Çalıştırdı", "review_changes": "Farkı gözden geçirdi", "use_skill": "Eklentiyi okudu",
         "read_attachment": "Eki okudu", "save_attachment": "Eki projeye koydu", "find_connected_tools": "Bağlantılarda aradı",
         "use_connected_tool": "Bağlantıyı kullandı"}
MARKS = {"run": ("●", "PRI"), "ok": ("✓", "GREEN"), "fail": ("✕", "RED"), "no": ("⊘", "ACC"), "ask": ("?", "ACC"),
         "stop": ("■", "TEXT_DIM")}


_KEYWORDS = frozenset((
    "import from export default function const let var return if else elif for while in of "
    "class def async await try except catch finally raise throw new with as type interface "
    "pass break continue yield lambda None True False null true false self this public private "
    "static void int str bool float string number enum struct fn pub use mod impl match"
).split())
_TOKEN = re.compile(r"(#.*$|//.*$|/\*.*?\*/|\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*'|`[^`]*`|\b\d+(?:\.\d+)?\b|\b\w+\b|\s+|.)")


def _colour(token: str) -> str:
    if token.startswith(("#", "//", "/*")):
        return C.TEXT_DIM
    if token[:1] in "\"'`":
        return C.GREEN
    if token[:1].isdigit() or token in _KEYWORDS:
        return C.ACC
    return C.PRI_DIM if token[:1].isupper() and token.isidentifier() else C.TEXT


def tokens(line: str) -> list[tuple[str, str]]:
    """(text, colour) pieces of one code line: right for the languages written most, harmless for the rest."""
    return [(m.group(0), _colour(m.group(0))) for m in _TOKEN.finditer(line)]


def _label(text="", px=14, colour=None, bold=False, mono=False) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setFont(px_font(px, QFont.Weight.DemiBold if bold else QFont.Weight.Normal, mono))
    w.setStyleSheet(f"color: {colour or C.TEXT}; background: transparent; border: none;")
    return w


def _button(text, kind="dim", px=13, height=32) -> QPushButton:
    b = QPushButton(text)
    b.setFont(px_font(px, QFont.Weight.DemiBold))
    b.setFixedHeight(height)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setStyleSheet(btn_css(kind, "center") if kind != "primary" else
                    f"QPushButton {{ background: {C.PRI}; color: {C.DARK}; border: none; border-radius: 14px; padding: 0 16px; }}"
                    f"QPushButton:hover {{ background: {C.PRI_DIM}; }}"
                    f"QPushButton:disabled {{ background: {C.PANEL2}; color: {C.TEXT_DIM}; }}")
    return b


def _counts(add: int, gone: int) -> list:
    return ([_label(f"+{add}", 13, C.GREEN)] if add else []) + ([_label(f"−{gone}", 13, C.RED)] if gone else [])


class OneLine(QLabel):
    """A line that ends in … where the room ends."""

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(C.TEXT))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   QFontMetrics(self.font()).elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width()))


class Choice(QComboBox):
    def paintEvent(self, e):                          # a styled combo box loses its arrow
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(C.TEXT_DIM), 1.6))
        x, y = self.width() - 16, self.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


def _clear(layout) -> None:
    while layout.count():
        w = layout.takeAt(0).widget()
        if w is not None:
            w.hide()
            w.deleteLater()


def code_html(text: str) -> str:
    return "<br>".join("".join(f'<span style="color:{colour}">{_keep(piece)}</span>' for piece, colour in tokens(line))
                       for line in text.expandtabs(4).splitlines())


def _keep(text: str) -> str:
    return html.escape(text).replace(" ", "&nbsp;")


def diff_html(diff: str, limit: int = 400) -> str:
    out, lines = [], diff.splitlines()
    for line in lines[:limit]:
        if line.startswith("@@ -0,0"):                # a new file has no place to name
            continue
        if line.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
            out.append(f'<div style="color:{C.TEXT_DIM}">··· satır {m.group(1) if m else ""}</div>')
        else:
            back, colour = {"+": ("#0c3326", C.GREEN), "-": ("#3a1518", C.RED)}.get(line[:1], ("transparent", C.TEXT_MED))
            out.append(f'<div style="background-color:{back};color:{colour}">{_keep(line.expandtabs(4)) or "&nbsp;"}</div>')
    if len(lines) > limit:
        out.append(f'<div style="color:{C.TEXT_DIM}">… {len(lines) - limit} satır daha</div>')
    return "".join(out)


class CodeBox(QFrame):
    """Monospace text that keeps its lines: it scrolls sideways instead of wrapping."""

    def __init__(self, title: str, body_html: str, plain: str, tall: int = 380):
        super().__init__()
        self.setObjectName("box")
        self.setStyleSheet(f"#box {{ background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 10px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 3, 1, 3)
        lay.setSpacing(0)
        if title is not None:
            top = QHBoxLayout()
            top.setContentsMargins(12, 5, 6, 2)
            top.addWidget(_label(title, 12, C.TEXT_DIM), 1)
            copy = QToolButton()
            copy.setText("Kopyala")
            copy.setFont(px_font(12))
            copy.setCursor(Qt.CursorShape.PointingHandCursor)
            copy.setStyleSheet(f"QToolButton {{ color: {C.TEXT_DIM}; background: transparent; border: none; padding: 3px 8px; }}"
                               f"QToolButton:hover {{ color: {C.WHITE}; }}")

            def done():
                QApplication.clipboard().setText(plain)
                copy.setText("Kopyalandı")
                QTimer.singleShot(1400, copy, lambda: copy.setText("Kopyala"))
            copy.clicked.connect(done)
            top.addWidget(copy)
            lay.addLayout(top)
        text = QLabel()
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setFont(px_font(13, mono=True))
        text.setText(f"<div style=\"font-family:{MONO_CSS}\">{body_html}</div>")
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.setStyleSheet(f"color: {C.TEXT}; background: transparent; padding: 4px 12px;")
        text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        area = QScrollArea()
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }" + scroll_css().replace(
            "QScrollBar:horizontal { height: 0; }", f"QScrollBar:horizontal {{ background: transparent; height: 7px; }}"
            f"QScrollBar::handle:horizontal {{ background: {C.BORDER_A}; border-radius: 3px; min-width: 24px; }}"
            "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }"
            "QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }"))
        area.setWidget(text)
        high = min(tall, text.sizeHint().height() + 2)
        area.setFixedHeight(high)
        area.horizontalScrollBar().rangeChanged.connect(lambda _a, more: area.setFixedHeight(high + (9 if more else 0)))
        lay.addWidget(area)


class Words(QLabel):
    """Markdown words. HTML in a model's answer is shown as text, never run."""

    def __init__(self, text: str, colour=None):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(px_font(15))
        self.setWordWrap(True)
        self.setStyleSheet(f"color: {colour or C.TEXT}; background: transparent;")
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.linkActivated.connect(lambda u: QDesktopServices.openUrl(QUrl(u)) if u.startswith(("https://", "http://")) else None)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.say(text)

    def say(self, text: str) -> None:
        doc = QTextDocument()
        doc.setDefaultFont(px_font(15))
        doc.setMarkdown(text, QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML)
        body = re.sub(r"<img[^>]*>", "", doc.toHtml())
        body = body.replace("font-family:'monospace'", f"font-family:{MONO_CSS}; color:{C.PRI_DIM}")
        body = re.sub(r'(<p style=" *)margin-top:\d+px; margin-bottom:\d+px', r"\1margin-top:5px; margin-bottom:5px", body)
        self.setText(f"<style>a {{ color: {C.PRI}; }}</style>" + body)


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


class Row(QWidget):
    """One item of the conversation. set() redraws it from its data."""

    def __init__(self, view: "CodeChatView", item: dict):
        super().__init__()
        self.view, self.item, self.open, self.bubble, self.parts, self.cut = view, {}, None, None, [], False
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.set(item)

    def set(self, item: dict) -> None:
        if item == self.item:
            return
        if item.get("status") != self.item.get("status"):
            self.open = None
        self.item = item
        if item["kind"] == "assistant":
            self._assistant(item)
            return
        _clear(self.lay)
        getattr(self, "_" + item["kind"], self._notice)(item)

    def _user(self, item):
        bubble = QFrame()
        bubble.setObjectName("mine")
        bubble.setStyleSheet(f"#mine {{ background: {C.PRI_GHO}; border-radius: 14px; }}")
        words = _label(item["text"], 15)
        words.setVisible(bool(item["text"]))
        words.setWordWrap(True)
        words.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        inner = QVBoxLayout(bubble)
        inner.setContentsMargins(16, 10, 16, 10)
        for f in item.get("files") or []:
            seen = QPixmap(str(self.view.session.picture_path(f["id"]))) if f["kind"] == "image" else QPixmap()
            if seen.isNull():
                inner.addWidget(_label("📄 " + f["name"], 13, C.PRI_DIM))
            else:
                pic = QLabel()
                pic.setPixmap(seen.scaled(300, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                pic.setToolTip(f["name"])
                inner.addWidget(pic)
        inner.addWidget(words)
        widest = max((QFontMetrics(words.font()).horizontalAdvance(x) for x in item["text"].splitlines()), default=10)
        self.bubble, self.widest = bubble, max(widest + 40, 340 if item.get("files") else 0)
        self._fit_bubble()
        line = QHBoxLayout()
        line.setContentsMargins(0, 10, 0, 4)
        line.addStretch(1)
        line.addWidget(bubble)
        holder = QWidget()
        holder.setLayout(line)
        self.lay.addWidget(holder)

    def _fit_bubble(self):
        if self.bubble is not None:
            self.bubble.setFixedWidth(max(60, min(620, self.widest, int(self.width() * 0.85) if self.isVisible() else 400)))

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
            self.lay.addWidget(_label("… burada durduruldu", 13, C.TEXT_DIM))

    def _notice(self, item):
        w = _label(item.get("text", ""), 13, C.TEXT_DIM)
        w.setWordWrap(True)
        self.lay.addWidget(w)

    def _error(self, item):
        w = _label(item["text"], 14, C.RED)
        w.setWordWrap(True)
        w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        w.setStyleSheet(f"color: {C.RED}; background: {C.PANEL}; border: 1px solid {C.RED}; border-radius: 10px; padding: 10px 14px;")
        self.lay.addWidget(w)

    def _plan(self, item):
        box = QFrame()
        box.setObjectName("plan")
        box.setStyleSheet(f"#plan {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 10px; }}")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 10, 14, 10)
        steps = item.get("steps") or []
        done = sum(str(s).lower().startswith("[x]") for s in steps)
        lay.addWidget(_label(f"Plan · {done}/{len(steps)}", 13, C.TEXT_DIM, True))
        for s in steps:
            ok = str(s).lower().startswith("[x]")
            w = _label(("✓  " if ok else "○  ") + re.sub(r"^\[.?\]\s*", "", str(s)), 14, C.TEXT_DIM if ok else C.TEXT)
            w.setWordWrap(True)
            lay.addWidget(w)
        self.lay.addWidget(box)

    def _tool(self, item):
        status = item.get("status", "ok")
        mark, colour = MARKS.get(status, MARKS["ok"])
        body = item.get("diff") or item.get("output") or ""
        if self.open is None:
            self.open = status == "ask" or bool(item.get("diff")) and item["diff"].count("\n") < 40 and status != "no" \
                or status == "fail" and item["tool"] == "run"
        head = QPushButton()
        head.setFlat(True)
        head.setFixedHeight(26)
        head.setCursor(Qt.CursorShape.PointingHandCursor if body else Qt.CursorShape.ArrowCursor)
        head.setStyleSheet("QPushButton { background: transparent; border: none; }")
        line = QHBoxLayout(head)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        name = NAMES.get(item["tool"], item["tool"])
        if status == "ask":
            name = ("GitHub'a göndereyim mi?" if item["tool"] == "run" and item.get("ask") == "send" else "Bu komutu çalıştırayım mı?" if item["tool"] == "run"
                    else "Bu aracı kullanayım mı?" if item["tool"] == "use_connected_tool" else "Bu değişikliği yapayım mı?")
        elif status in ("no", "stop"):
            name = {"run": "Komut", "write_file": "Dosya yazma", "edit_file": "Düzenleme", "use_connected_tool": "Bağlantı", "save_attachment": "Ek"}.get(item["tool"], name)
            name += " · reddedildi" if status == "no" else " · durduruldu"
        elif status == "run":
            name = {"run": "Çalıştırıyor", "write_file": "Yazıyor", "edit_file": "Düzenliyor", "read_file": "Okuyor",
                    "search": "Arıyor"}.get(item["tool"], name)
        parts = [_label(mark, 13, getattr(C, colour), True), _label(name, 14, C.TEXT_MED, True)]
        target = _label("", 13, C.TEXT_DIM, mono=True)
        target.setText(QFontMetrics(target.font()).elidedText(" ".join(item.get("target", "").split()), Qt.TextElideMode.ElideMiddle, 460))
        target.setToolTip(item.get("target", "")[:500])
        parts.append(target)
        if item.get("add") or item.get("gone"):
            parts += _counts(item.get("add", 0), item.get("gone", 0))
        if body:
            parts.append(_label("▾" if self.open else "▸", 13, C.TEXT_DIM))
        for w in parts:
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            line.addWidget(w)
        line.addStretch(1)
        self.lay.addWidget(head)
        if body:
            def toggle():
                self.open = not self.open
                item_now = self.item
                _clear(self.lay)
                self._tool(item_now)
            head.clicked.connect(toggle)
        if self.open and body:
            if item.get("diff"):
                self.lay.addWidget(CodeBox(None, diff_html(item["diff"]), item["diff"]))
            if item.get("output"):
                text = item["output"]
                self.lay.addWidget(CodeBox("gidecek bilgi" if item["tool"] == "use_connected_tool" and status == "ask" else "çıktı", "<br>".join(_keep(x.expandtabs(4)) for x in text.splitlines()), text, 260))
        if status == "ask":
            if item["tool"] == "run":
                self.lay.addWidget(CodeBox(None, _keep(item["target"]), item["target"], 90))
            row = QHBoxLayout()
            row.setSpacing(8)
            for text, choice, kind in (("Evet", "yes", "primary"),
                                       ("Evet, bu programı hep çalıştır" if item["tool"] == "run" else "Evet, düzenlemeleri sorma", "always", "choice"),
                                       ("Hayır", "no", "dim")):
                if choice == "always" and item.get("ask") == "send":
                    continue
                b = _button(text, kind)
                b.clicked.connect(lambda _c, ch=choice: self.view.session.answer(item["id"], ch))
                row.addWidget(b)
            row.addStretch(1)
            holder = QWidget()
            holder.setLayout(row)
            row.setContentsMargins(0, 2, 0, 6)
            self.lay.addWidget(holder)

    def _end(self, item):
        files = item.get("files") or []
        if not files:
            if item.get("stopped"):
                self.lay.addWidget(_label("■ Durduruldu", 13, C.TEXT_DIM))
            return
        box = QFrame()
        box.setObjectName("end")
        box.setStyleSheet(f"#end {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 10px; }}")
        line = QHBoxLayout(box)
        line.setContentsMargins(14, 8, 10, 8)
        line.setSpacing(10)
        add, gone = sum(f["add"] for f in files), sum(f["del"] for f in files)
        names = QVBoxLayout()
        names.setSpacing(2)
        top = f"{len(files)} dosya değişti" + (" · geri alındı" if item.get("undone") else " · durduruldu" if item.get("stopped") else "")
        names.addWidget(_label(top, 14, C.TEXT, True))
        if item.get("unproven") and not item.get("undone"):
            names.addWidget(_label("Bu kod çalıştırılıp denenmedi.", 13, C.ACC))
        line.addLayout(names, 1)
        for w in _counts(add, gone):
            line.addWidget(w)
        page = next((f["path"] for f in files if f["path"].lower().endswith((".html", ".htm"))), "")
        if page and not item.get("undone"):
            see = _button("Sayfayı aç", "choice", 13, 30)
            see.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.view.session.folder / page))))
            line.addWidget(see)
        look = _button("İncele", "choice", 13, 30)
        look.clicked.connect(lambda: self.view.show_changes(item["id"]))
        line.addWidget(look)
        if item.get("undo"):
            back = _button("Geri al", "dim", 13, 30)
            back.clicked.connect(lambda: self.view.undo(item["id"]))
            line.addWidget(back)
        self.lay.addWidget(box)


class Column(QWidget):
    """The conversation. Its height is the one its width needs; the smaller guess of wrapped labels left an empty strip below."""

    def minimumSizeHint(self):
        return QSize(0, 0)


class Composer(QPlainTextEdit):
    sent = pyqtSignal()
    given = pyqtSignal(object)                        # QImage, or a list of file paths: pasted or dropped
    key = pyqtSignal(int)                             # arrows, Enter and Tab while the little menu is open
    menu_open = False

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
        self.setFont(px_font(15))
        self.setTabChangesFocus(True)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setPlaceholderText("Ne yapalım? Enter gönderir, Shift+Enter alt satıra geçer")
        self.setStyleSheet(f"QPlainTextEdit {{ background: transparent; color: {C.TEXT}; border: none; }}" + scroll_css())
        self.document().contentsChanged.connect(self._fit)
        self._fit()

    def _fit(self):
        lines = max(2, min(9, int(self.document().size().height())))
        self.setFixedHeight(lines * QFontMetrics(self.font()).lineSpacing() + 14)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def keyPressEvent(self, e):
        if self.menu_open and e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab, Qt.Key.Key_Escape):
            self.key.emit(e.key())
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.sent.emit()
            return
        super().keyPressEvent(e)


class CodeChatView(QWidget):
    event_sig = pyqtSignal(object, str, object)       # session, kind, data
    models_sig = pyqtSignal(list, str)
    taken_sig = pyqtSignal(object, object, str)       # session, attachment, problem
    closed = pyqtSignal()                             # "Kapat" inside FRIDAY's window

    def __init__(self, parent=None, store: Path | None = None, brains=None, inside: bool = False):
        super().__init__(parent)
        self.store = Path(store) if store else engine.data_dir() / "sohbetler"
        self._brains = brains
        self.session: engine.Session | None = None
        self.inside = inside
        self.ready: list[dict] = []                   # attachments waiting for the next message
        self.rows: dict[str, Row] = {}
        self._busy_since, self._what = 0.0, ""
        self._changes_of = ""
        self.setObjectName("chat")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(f"#chat {{ background: {C.BG}; }} QToolTip {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER}; }}")
        self.event_sig.connect(self._on_event)
        self.models_sig.connect(self._on_models)
        self.taken_sig.connect(self._taken)
        self._listener = lambda s, kind, data: self.event_sig.emit(s, kind, data)
        hub.listen(self._listener)
        self.destroyed.connect(lambda *_a, f=self._listener: hub.unlisten(f))
        self.setAcceptDrops(True)
        self._build()
        self._clock = QTimer(self)
        self._clock.setInterval(500)
        self._clock.timeout.connect(self._tick)
        QShortcut(QKeySequence("Escape"), self, self.stop, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence("Ctrl+N"), self, self.new, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.refresh_list()
        self._show(None)
        threading.Thread(target=self._find_models, daemon=True, name="kod-modelleri").start()

    # ── building ──────────────────────────────────────────────────────────
    def _build(self):
        split = QSplitter(Qt.Orientation.Horizontal, self)
        split.setHandleWidth(1)
        split.setStyleSheet(f"QSplitter::handle {{ background: {C.BORDER}; }}")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(split)

        side = QWidget()
        side.setObjectName("side")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        side.setStyleSheet(f"#side {{ background: {C.PANEL}; }}")
        lay = QVBoxLayout(side)
        lay.setContentsMargins(12, 16, 12, 12)
        lay.setSpacing(12)
        lay.addWidget(_label("Kod Ajanı", 18, C.TEXT, True))
        new = _button("Yeni sohbet", "primary", 14, 36)
        new.setToolTip("Ctrl+N")
        new.clicked.connect(self.new)
        lay.addWidget(new)
        self.list = QListWidget()
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setStyleSheet(f"QListWidget {{ background: transparent; outline: none; }}"
                                f"QListWidget::item {{ border-radius: 8px; margin: 1px 0; }}"
                                f"QListWidget::item:hover {{ background: {C.PANEL2}; }}"
                                f"QListWidget::item:selected {{ background: {C.PRI_GHO}; }}" + scroll_css())
        self.list.itemClicked.connect(lambda i: self.open_path(i.data(Qt.ItemDataRole.UserRole)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        lay.addWidget(self.list, 1)
        more = _button("Modeller ve eklentiler", "dim", 13, 34)
        more.clicked.connect(self.show_extras)
        lay.addWidget(more)
        split.addWidget(side)

        mid = QWidget()
        lay = QVBoxLayout(mid)
        lay.setContentsMargins(0, 0, 0, 14)
        lay.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(20, 10, 16, 10)
        bar.setSpacing(8)
        self.title = OneLine()
        self.title.setFont(px_font(15, QFont.Weight.DemiBold))
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bar.addWidget(self.title, 1)
        self.folder_btn = _button("", "dim", 13, 30)
        self.folder_btn.setToolTip("Proje klasörünü aç")
        self.folder_btn.clicked.connect(self._reveal)
        bar.addWidget(self.folder_btn)
        self.changes_btn = _button("Değişiklikler", "choice", 13, 30)
        self.changes_btn.clicked.connect(lambda: self.panel.setVisible(self.panel.isHidden()))
        bar.addWidget(self.changes_btn)
        if self.inside:
            shut_all = _button("Kapat", "dim", 13, 30)
            shut_all.setToolTip("FRIDAY'e dön; çalışan iş sürer")
            shut_all.clicked.connect(self.closed.emit)
            bar.addWidget(shut_all)
        lay.addLayout(bar)

        self.area = QScrollArea()
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea { background: transparent; }" + scroll_css())
        body = Column()
        body.setObjectName("body")
        body.setStyleSheet("#body { background: transparent; }")
        self.column = body
        self.talk = QVBoxLayout(body)
        self.talk.setSpacing(10)
        self.talk.addStretch(1)
        self.area.viewport().installEventFilter(self)
        self.area.setWidget(body)
        self._stick = True
        sb = self.area.verticalScrollBar()
        sb.rangeChanged.connect(lambda _a, top: sb.setValue(top) if self._stick else None)
        sb.valueChanged.connect(self._scrolled)
        lay.addWidget(self.area, 1)

        low = QHBoxLayout()
        low.setContentsMargins(20, 0, 20, 0)
        low.addStretch(1)
        dock = QWidget()
        dock.setMaximumWidth(READ_WIDTH)
        low.addWidget(dock, 1000)
        low.addStretch(1)
        dl = QVBoxLayout(dock)
        dl.setContentsMargins(0, 6, 0, 0)
        dl.setSpacing(6)
        self.status = _label("", 13, C.PRI_DIM)
        dl.addWidget(self.status)
        self.popup = QListWidget()
        self.popup.setFont(px_font(14))
        self.popup.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.popup.setStyleSheet(f"QListWidget {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_A}; border-radius: 10px; padding: 4px; outline: none; }}"
                                 f"QListWidget::item {{ padding: 5px 8px; border-radius: 6px; }} QListWidget::item:selected {{ background: {C.PRI_GHO}; }}" + scroll_css())
        self.popup.itemClicked.connect(lambda _i: self._pick())
        self.popup.hide()
        dl.addWidget(self.popup)
        self.queue = _label("", 13, C.TEXT_DIM)
        self.queue.setWordWrap(True)
        self.queue.hide()
        dl.addWidget(self.queue)
        box = QFrame()
        box.setObjectName("dock")
        box.setStyleSheet(f"#dock {{ background: {C.PANEL}; border: 1px solid {C.BORDER_A}; border-radius: 16px; }}")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 10, 10, 10)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(6)
        self.chips.addStretch(1)
        bl.addLayout(self.chips)
        self.entry = Composer()
        self.entry.sent.connect(self.send)
        self.entry.given.connect(self.take)
        self.entry.key.connect(self._menu_key)
        self.entry.textChanged.connect(self._suggest)
        bl.addWidget(self.entry)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.plus = _button("+", "dim", 17, 32)
        self.plus.setFixedWidth(40)
        self.plus.setStyleSheet(self.plus.styleSheet().replace("padding: 0 10px;", "padding: 0;"))
        self.plus.setToolTip("Resim ya da dosya ekle (yapıştırabilir ya da sürükleyebilirsin)")
        self.plus.clicked.connect(self._choose_files)
        row.addWidget(self.plus)
        self.mode = self._combo([(v, k) for k, v in engine.MODES.items()], 205)
        self.mode.setCurrentIndex(self.mode.findData(engine.EDITS))
        for i, tip in enumerate(("Her dosya değişikliği ve komuttan önce sorar", "Dosyaları sormadan düzenler, komuttan önce sorar",
                                 "Hiç sormaz; komutları da kendisi çalıştırır", "Hiçbir şeyi değiştirmez, inceler ve plan yazar")):
            self.mode.setItemData(i, tip, Qt.ItemDataRole.ToolTipRole)
        self.mode.activated.connect(self._mode_changed)
        row.addWidget(self.mode)
        self.model = self._combo([("Model: otomatik", "")], 210)
        self.model.activated.connect(self._model_changed)
        row.addWidget(self.model)
        self.full = _label("", 12, C.TEXT_DIM)
        self.full.setToolTip("Bağlam: modelin bu sohbetten aklında tuttuğu yer. Dolunca en eski adımlar özetlenir.")
        row.addWidget(self.full)
        row.addStretch(1)
        self.stop_btn = _button("Durdur", "dim", 14, 34)
        self.stop_btn.setToolTip("Esc")
        self.stop_btn.clicked.connect(self.stop)
        row.addWidget(self.stop_btn)
        self.send_btn = _button("Gönder", "primary", 14, 34)
        self.send_btn.clicked.connect(self.send)
        row.addWidget(self.send_btn)
        bl.addLayout(row)
        dl.addWidget(box)
        lay.addLayout(low)
        split.addWidget(mid)

        self.panel = QWidget()
        self.panel.setObjectName("panel")
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.panel.setStyleSheet(f"#panel {{ background: {C.PANEL}; }}")
        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(14, 14, 10, 12)
        head = QHBoxLayout()
        self.panel_title = _label("Değişiklikler", 15, C.TEXT, True)
        head.addWidget(self.panel_title, 1)
        shut = _button("Kapat", "dim", 12, 30)
        shut.clicked.connect(self.panel.hide)
        head.addWidget(shut)
        pl.addLayout(head)
        pa = QScrollArea()
        pa.setFrameShape(QFrame.Shape.NoFrame)
        pa.setWidgetResizable(True)
        pa.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }" + scroll_css())
        holder = QWidget()
        self.files = QVBoxLayout(holder)
        self.files.setContentsMargins(0, 0, 6, 0)
        self.files.setSpacing(6)
        pa.setWidget(holder)
        pl.addWidget(pa, 1)
        split.addWidget(self.panel)
        self.panel.hide()
        split.setSizes([250, 900, 460])
        split.setStretchFactor(1, 1)
        side.setMinimumWidth(190)
        mid.setMinimumWidth(480)
        self.panel.setMinimumWidth(300)
        for i in range(3):
            split.setCollapsible(i, False)

    def eventFilter(self, thing, e):
        if e.type() == QEvent.Type.Resize and thing is self.area.viewport():
            side = max(20, (e.size().width() - READ_WIDTH) // 2)
            self.talk.setContentsMargins(side, 6, side, 20)
        return super().eventFilter(thing, e)

    def _combo(self, rows, width):
        c = Choice()
        c.setFont(px_font(13))
        c.setFixedHeight(32)
        c.setMinimumWidth(width)
        c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        c.setStyleSheet(f"QComboBox {{ background: {C.PANEL2}; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 10px; padding: 0 10px; }}"
                        f"QComboBox:hover {{ border-color: {C.PRI}; }} QComboBox::drop-down {{ border: none; width: 22px; }}"
                        f"QComboBox QAbstractItemView {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER_A};"
                        f" selection-background-color: {C.PRI_GHO}; outline: none; }}")
        for text, data in rows:
            c.addItem(text, data)
        return c

    # ── models ────────────────────────────────────────────────────────────
    def _find_models(self):
        try:
            names = [b.name for b in (self._brains() if self._brains else engine.load_agent().brains())]
            self.models_sig.emit(list(dict.fromkeys(names)), "")
        except Exception as exc:                      # noqa: BLE001 - shown under the box
            self.models_sig.emit([], f"{type(exc).__name__}: {str(exc)[:160]}")

    def _on_models(self, names, problem):
        while self.model.count() > 1:
            self.model.removeItem(1)
        for n in names:
            self.model.addItem(n, n)
        self.model.setToolTip("Otomatik: sırayla en iyisi; yanıt vermezse sıradaki model devam eder")
        self._pick_model()
        if not names and not (self.session and self.session.busy):
            self.status.setText("Kod modeli bulunamadı: " + (problem or "soldaki 'Modeller ve eklentiler'den ücretsiz bir anahtar ekle."))

    def _pick_model(self):
        want = self.session.model if self.session else ""
        self.model.setCurrentIndex(max(0, self.model.findData(want)))

    # ── conversations ─────────────────────────────────────────────────────
    def refresh_list(self):
        self.list.clear()
        now = time.time()
        for s in engine.sessions(self.store):
            live = hub.get(s["id"])
            ago = now - s["updated"]
            when = "çalışıyor" if live and live.busy else "şimdi" if ago < 60 else f"{int(ago // 60)} dk" if ago < 3600 else \
                f"{int(ago // 3600)} sa" if ago < 86400 else f"{int(ago // 86400)} gün"
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, str(s["path"]))
            item.setToolTip(f"{s['title']}\n{s['folder']}")
            cell = QWidget()
            cell.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            cell.setObjectName("cell")
            cell.setStyleSheet("#cell { background: transparent; border: none; }")
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(10, 7, 8, 7)
            cl.setSpacing(2)
            for text, px, colour in ((s["title"], 14, C.TEXT), (f"{Path(s['folder']).name} · {when}", 12, C.TEXT_DIM)):
                w = _label(text, px, colour)
                w.setText(QFontMetrics(w.font()).elidedText(text, Qt.TextElideMode.ElideRight, 196))
                cl.addWidget(w)
            item.setSizeHint(QSize(100, cell.sizeHint().height()))
            self.list.addItem(item)
            self.list.setItemWidget(item, cell)
            if self.session and s["id"] == self.session.id:
                self.list.setCurrentItem(item)

    def _list_menu(self, pos):
        item = self.list.itemAt(pos)
        if item is None:
            return
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        menu = QMenu(self)
        menu.setStyleSheet(f"QMenu {{ background: {C.PANEL2}; color: {C.TEXT}; border: 1px solid {C.BORDER}; }} QMenu::item:selected {{ background: {C.PRI_GHO}; }}")
        if menu.exec(self.list.mapToGlobal(pos)) if menu.addAction("Sohbeti sil") else None:
            live = hub.get(path.stem)
            if live and live.busy:
                QMessageBox.information(self, "Kod Ajanı", "Bu sohbet çalışıyor; önce durdur.")
                return
            if QMessageBox.question(self, "Sohbeti sil", "Bu sohbet ve geri alma kopyaları silinsin mi? Proje dosyalarına dokunulmaz.") \
                    != QMessageBox.StandardButton.Yes:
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
        start = str(self.session.folder.parent) if self.session else str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Proje klasörünü seç (yeni proje için boş bir klasör aç)", start)
        if folder:
            self.open_folder(folder)

    def open_folder(self, folder) -> bool:
        why = engine.refusal(Path(folder))
        if why:
            QMessageBox.information(self, "Kod Ajanı", why)
            return False
        s = hub.start(folder, self.store, self._brains)
        s.model = self.model.currentData() or ""
        self._show(s)
        self.entry.setFocus()
        return True

    def open_path(self, path):
        try:
            s = hub.open_path(path, self._brains)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, "Kod Ajanı", f"Bu sohbet açılamadı: {exc}")
            return
        self._show(s)

    def show_session(self, session_id: str) -> None:
        """Bring one conversation up (FRIDAY's voice started it)."""
        s = hub.get(session_id)
        if s is not None and s is not self.session:
            self._show(s)

    def _show(self, s):
        self.session = s
        hub.current["id"] = s.id if s else ""
        self.ready.clear()
        self._draw_chips()
        self.popup.hide()
        self.entry.menu_open = False
        self.rows.clear()
        self._stick = True
        while self.talk.count() > 1:
            w = self.talk.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.panel.hide()
        self.changes_btn.hide()
        self.queue.hide()
        for w in (self.folder_btn, self.send_btn, self.entry, self.mode, self.plus):
            w.setEnabled(s is not None)
        self.folder_btn.setVisible(s is not None)
        self.title.setText(s.title or "Yeni sohbet" if s else "")
        if s is None:
            hello = _label("Bir proje klasörü seç, ne istediğini yaz.\nAjan dosyaları okur, düzenler, çalıştırıp dener; her adımı burada görürsün.", 16, C.TEXT_MED)
            hello.setWordWrap(True)
            hello.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hello.setContentsMargins(0, 150, 0, 14)
            self.talk.insertWidget(0, hello)
            b = _button("Proje klasörü seç", "primary", 15, 42)
            b.setFixedWidth(220)
            b.clicked.connect(self.new)
            self.talk.insertWidget(1, b, 0, Qt.AlignmentFlag.AlignHCenter)
            self._idle()
            return
        self.folder_btn.setText(s.folder.name)
        self.folder_btn.setToolTip(f"{s.folder}\nKlasörü aç")
        self.mode.setCurrentIndex(self.mode.findData(s.mode))
        self._pick_model()
        items = list(s.items)
        if len(items) > SHOWN:
            self.talk.insertWidget(0, _label(f"Önceki {len(items) - SHOWN} satır gösterilmiyor; ajan hatırlıyor.", 13, C.TEXT_DIM))
        for item in items[-SHOWN:]:
            self._put(item)
        self.full.setText(f"Bağlam %{s.context()}" if s.history else "")
        last = next((i for i in reversed(items) if i["kind"] == "end" and i.get("files")), None)
        if last:
            self._fill_changes(last)
        if s.busy:
            self._busy("Çalışıyor")
        else:
            self._idle()
        self.refresh_list()

    # ── talking ───────────────────────────────────────────────────────────
    def send(self):
        text = self.entry.toPlainText().strip()
        if self.session and (text or self.ready) and self.session.send(text, [f["id"] for f in self.ready]):
            self.entry.clear()
            self.ready.clear()
            self._draw_chips()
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
                self.status.setText(said)

    # ── files and pictures ────────────────────────────────────────────────
    def _choose_files(self):
        self.take(QFileDialog.getOpenFileNames(self, "Resim ya da dosya ekle")[0])

    def take(self, given):
        """Paths, or a picture from the clipboard. Reading a long PDF takes a while, so it is done beside the window."""
        s = self.session
        if s is None or isinstance(given, list) and not given:
            return
        if isinstance(given, QImage):
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            given.save(buffer, "PNG")
            jobs = [lambda d=bytes(buffer.data()): s.attach_picture(d)]
        else:
            jobs = [lambda p=p: s.attach(p) for p in given[:20]]
        if not s.busy:
            self.status.setText("Ekleniyor…")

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
            self.status.setText(problem)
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
            name = QFontMetrics(px_font(13)).elidedText(f["name"], Qt.TextElideMode.ElideMiddle, 170)
            b = _button(name + "  ✕", "choice", 13, 30)
            b.setToolTip(f["name"] + "\nÇıkarmak için tıkla")
            if f["kind"] == "image":
                from PyQt6.QtGui import QIcon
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
        if m and self.session:
            if m.group(1) is not None:
                rows = [("/" + k["name"], k["about"]) for k in self.session.skills.all(self.session.folder) if k["on"] and m.group(1).lower() in k["name"]]
            else:
                want = m.group(2).lower()
                rows = [("@" + f, "") for f in self._project_files() if want in f.lower()]
                rows.sort(key=lambda r: (want not in r[0].rsplit("/", 1)[-1].lower(), len(r[0])))
        self.popup.clear()
        for word, about in rows[:8]:
            item = QListWidgetItem(word + (f"   {about}" if about else ""))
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
            import os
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

    def show_extras(self):
        from code_chat.panels import ExtrasWindow
        skills = self.session.skills if self.session else extras.Skills(self.store.parent / "eklentiler")
        window = ExtrasWindow(self, skills, self.session.folder if self.session else None, _button, _label,
                              [self.model.itemData(i) for i in range(1, self.model.count())])
        window.changed.connect(lambda: threading.Thread(target=self._find_models, daemon=True, name="kod-modelleri").start())
        window.exec()

    def _mode_changed(self):
        if self.session:
            self.session.mode = self.mode.currentData()

    def _model_changed(self):
        if self.session:
            self.session.model = self.model.currentData() or ""

    def _reveal(self):
        if self.session:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.session.folder)))

    # ── what the engine reports ───────────────────────────────────────────
    def _on_event(self, s, kind, data):
        if kind == "state" and not data["busy"] or kind == "title":
            if s is self.session or kind == "state":
                QTimer.singleShot(0, self.refresh_list)
        if s is not self.session:
            return
        if kind == "item":
            self._put(data)
            if data["kind"] == "end" and data.get("files"):
                self._fill_changes(data)
        elif kind == "drop":
            row = self.rows.pop(data, None)
            if row is not None:
                row.hide()
                row.deleteLater()
        elif kind == "state":
            self.full.setText(f"Bağlam %{s.context()}")
            self._busy(data["what"]) if data["busy"] else self._idle()
        elif kind == "title":
            self.title.setText(data)
        elif kind == "mode":
            self.mode.setCurrentIndex(self.mode.findData(data))
        elif kind == "queued":
            self.queue.setVisible(bool(data))
            self.queue.setText("Sırada: " + " · ".join(" ".join(x.split())[:120] for x in data))
        elif kind == "unsent":
            now = self.entry.toPlainText()
            self.entry.setPlainText(data["text"] + ("\n" + now if now else ""))
            self.ready = [s.files[f] for f in data["files"] if f in s.files] + self.ready
            self._draw_chips()
        elif kind == "problem":
            self.status.setText(data)

    def _put(self, item):
        row = self.rows.get(item["id"])
        if row is not None:
            row.set(item)
            return
        row = self.rows[item["id"]] = Row(self, item)
        self.talk.insertWidget(self.talk.count() - 1, row)

    def _busy(self, what):
        if not self._clock.isActive():
            self._busy_since = time.monotonic()
            self._clock.start()
        self._what = what
        self.stop_btn.show()
        self.send_btn.setText("Sıraya ekle")
        self._tick()

    def _idle(self):
        self._clock.stop()
        self.status.setText("")
        self.stop_btn.hide()
        self.send_btn.setText("Gönder")

    def _tick(self):
        secs = int(time.monotonic() - self._busy_since)
        self.status.setText(f"● {self._what} · {secs // 60} dk {secs % 60} sn" if secs >= 60 else f"● {self._what} · {secs} sn")

    def _scrolled(self, value):
        sb = self.area.verticalScrollBar()
        self._stick = value >= sb.maximum() - 60

    # ── the changed files ─────────────────────────────────────────────────
    def show_changes(self, item_id):
        item = next((i for i in self.session.items if i["id"] == item_id), None) if self.session else None
        if item:
            self._fill_changes(item)
            self.panel.show()

    def _fill_changes(self, item):
        _clear(self.files)
        files = item.get("files") or []
        self.changes_btn.setText(f"Değişiklikler · {len(files)}")
        self.changes_btn.show()
        for f in files:
            row = QHBoxLayout()
            name = _label("", 13, C.TEXT, mono=True)
            name.setText(QFontMetrics(name.font()).elidedText(f["path"], Qt.TextElideMode.ElideMiddle, 250))
            name.setToolTip(f["path"])
            row.addWidget(name, 1)
            if f.get("new"):
                row.addWidget(_label("yeni", 12, C.PRI_DIM))
            for w in _counts(f["add"], f["del"]):
                row.addWidget(w)
            look = _button("Göster", "dim", 12, 30)
            look.setToolTip("Klasörde göster")
            look.clicked.connect(lambda _c, p=f["path"]: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str((self.session.folder / p).parent))))
            row.addWidget(look)
            holder = QWidget()
            row.setContentsMargins(0, 6, 0, 0)
            holder.setLayout(row)
            self.files.addWidget(holder)
            if f["diff"]:
                self.files.addWidget(CodeBox(None, diff_html(f["diff"]), f["diff"], 420))
        self.files.addStretch(1)

    def shutdown(self) -> None:
        hub.unlisten(self._listener)
        for s in hub.busy():
            s.stop()
            worker = s._worker
            if worker:
                worker.join(4)
