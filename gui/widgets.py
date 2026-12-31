"""The window's own small parts: the conversation, the place a file is dropped on, plates, rings, rows and buttons.

They are painted and not styled: a stylesheet cannot cut a corner, and what is painted takes the core's colours at the moment it is painted. Each says in `draw`
what it looks like; `Painted` opens the painter, and redraws when the mouse comes or goes for the ones that are pressed.
"""
from __future__ import annotations

import os
import time
from collections import deque
from pathlib import Path

from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QConicalGradient, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient, QTextBlockFormat, QTextCharFormat
from PyQt6.QtWidgets import QApplication, QFileDialog, QFrame, QMenu, QPushButton, QSizePolicy, QTextEdit, QVBoxLayout, QWidget

from core import turkish
from core.identity import BACKUP_DIRS
from core.swallowed import note as _swallowed
from gui.icons import paint_icon
from gui.style import blend, chamfer, px_font, scroll_css, with_alpha
from gui.theme import _OS, C, qcol

BOLD, MEDIUM = QFont.Weight.DemiBold, QFont.Weight.Medium
MIDDLE, LEFT, RIGHT = Qt.AlignmentFlag.AlignCenter, Qt.AlignmentFlag.AlignVCenter, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
LONG = 5000                                      # a folder with more files than this is not counted to its end


def sentence(text: str) -> str:
    """'SİSTEM DURUMU' → 'Sistem durumu' (Turkish letters right): Gece Moru writes like a sentence."""
    t = str(text or "")
    if not t or t != t.upper() or len(t) <= 4:          # CPU, GPU, AĞ stay as they are
        return t
    low = t.replace("I", "ı").replace("İ", "i").lower()
    first = low[0]
    first = "İ" if first == "i" else "I" if first == "ı" else first.upper()
    return first + low[1:]


def _pal(colour):
    """A name of the core's palette ("GREEN") or a colour as it is. Looked up when painted, so it changes with the core."""
    return getattr(C, colour, None) if isinstance(colour, str) and colour and not colour.startswith("#") else colour


class Painted(QWidget):
    HAND = False                                 # pressed with the mouse: shows a hand and lights up

    def __init__(self, parent=None):
        super().__init__(parent)
        if self.HAND:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def draw(self, p: QPainter, W: int, H: int) -> None:
        raise NotImplementedError

    def paintEvent(self, _):
        p = QPainter(self)
        if p.isActive():
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.draw(p, self.width(), self.height())
            p.end()

    def enterEvent(self, e):
        super().enterEvent(e)
        if self.HAND:
            self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        if self.HAND:
            self.update()


def _write(p: QPainter, box: QRectF, words: str, font: QFont, colour, align=LEFT, cut=Qt.TextElideMode.ElideRight) -> None:
    """Words in a box, cut short with … when they are longer."""
    p.setFont(font)
    p.setPen(QPen(qcol(colour) if isinstance(colour, str) else colour))
    p.drawText(box, align, p.fontMetrics().elidedText(words, cut, int(box.width())))


def _dot(p: QPainter, x: float, y: float, r: float, colour) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(qcol(colour) if isinstance(colour, str) else colour))
    p.drawEllipse(QPointF(x, y), r, r)


def _across(x0: float, y0: float, x1: float, y1: float, *stops) -> QBrush:
    fade = QLinearGradient(x0, y0, x1, y1)
    for at, colour in stops:
        fade.setColorAt(at, qcol(colour) if isinstance(colour, str) else colour)
    return QBrush(fade)


# ── the conversation ─────────────────────────────────────────────────────────
class LogWidget(QTextEdit):
    """What was said, a small name with the hour over each line. Lines come from any thread as "Who: words" and are written out one after the other."""

    _sig = pyqtSignal(str)
    LINES = 1200                                 # what is older falls off the top
    _NOTES = {"sys": ("sys", "SİSTEM"), "err": ("err", "HATA"), "file": ("file", "DOSYA"), "quiz": ("sys", "SINAV")}
    _LOOKS = {"you": ("WHITE", "WHITE"), "ai": ("PRI", "TEXT"), "err": ("RED", "RED"), "file": ("GREEN", "TEXT"), "sys": ("TEXT_DIM", "TEXT_MED")}      # (name, words)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFont(px_font(15))
        self.document().setMaximumBlockCount(self.LINES)
        self.document().setDocumentMargin(10)
        self.setStyleSheet(f"QTextEdit {{ background: transparent; border: none; color: {C.TEXT}; selection-background-color: {C.PRI_GHO}; }} " + scroll_css())
        self._waiting: list[str] = []
        self._text, self._pos, self._letters = "", 0, QTextCharFormat()
        self._tmr = QTimer(self)
        self._tmr.setInterval(20)
        self._tmr.timeout.connect(self._step)
        self._sig.connect(self._take)

    def append_log(self, text: str):
        from core.redact import clean            # the log is on screen, in screenshots and copied out
        self._sig.emit(clean(text))

    def _take(self, text: str):
        self._waiting.append(text)
        if not self._tmr.isActive():
            self._begin()

    def _split(self, text: str) -> tuple[str, str, str]:
        """(what kind of line it is, the name over it, its words)"""
        who, colon, words = text.partition(":")
        key, words = who.strip().lower() if colon else "", words.strip()
        if key == "you":
            return "you", "SİZ", words
        if key == "friday":
            return "ai", "FRIDAY", words
        if key in self._NOTES:
            return *self._NOTES[key], words
        try:                                     # a line made for the console never reaches the user as it is
            from core.chat_text import humanize
            words = humanize(text)
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
            words = text.strip()
        return "err" if "err" in text.lower() else "sys", "SİSTEM", words

    def _begin(self):
        kind, name, self._text = self._split(self._waiting.pop(0))
        self._pos = 0
        over, under = (getattr(C, colour) for colour in self._LOOKS[kind])
        head, body = QTextBlockFormat(), QTextBlockFormat()
        head.setTopMargin(0 if self.document().isEmpty() else 15)
        body.setTopMargin(4)
        body.setLineHeight(125, 1)
        cursor = self._end()
        if self.document().isEmpty():
            cursor.setBlockFormat(head)
        else:
            cursor.insertBlock(head)
        cursor.insertText(name, self._letter(px_font(10, BOLD, spacing=1.6), over))
        cursor.insertText("   " + time.strftime("%H:%M:%S"), self._letter(px_font(10, mono=True), C.TEXT_DIM))
        cursor.insertBlock(body)
        self._letters = self._letter(px_font(15), under)
        self._show(cursor)
        self._tmr.start()

    @staticmethod
    def _letter(font: QFont, colour: str) -> QTextCharFormat:
        out = QTextCharFormat()
        out.setFont(font)
        out.setForeground(QBrush(qcol(colour)))
        return out

    def _end(self):
        cursor = self.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        return cursor

    def _show(self, cursor) -> None:
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def _step(self):
        """A few letters at a time, more of them when much is waiting: a long answer does not lag behind, and the page is not laid out anew for every letter."""
        left = len(self._text) - self._pos
        if left > 0:
            many = max(3, left // 25, 40 * len(self._waiting))
            cursor = self._end()
            cursor.insertText(self._text[self._pos:self._pos + many], self._letters)
            self._show(cursor)
            self._pos += many
        elif self._waiting:
            self._begin()
        else:
            self._tmr.stop()


# ── files ────────────────────────────────────────────────────────────────────
_FILE_ICONS = {"image": ("🖼", "#7cc8ff"), "video": ("🎬", "#ff8a4c"), "audio": ("🎵", "#c98bff"), "pdf": ("📄", "#ff6464"), "word": ("📝", "#6aa0ff"), "excel": ("📊", "#5ccf7a"),
               "pptx": ("📊", "#ff8f5a"), "code": ("💻", "#ffd35c"), "archive": ("📦", "#ffab73"), "text": ("📃", "#b9b9c4"), "data": ("🔧", "#9adfff"), "folder": ("📁", "#ffd35c"),
               "unknown": ("📎", "#9a9aa6")}
_KIND_OF = {ending: kind for kind, endings in {
    "image": "jpg jpeg png gif webp bmp tiff svg ico", "video": "mp4 avi mov mkv wmv flv webm m4v", "audio": "mp3 wav ogg m4a aac flac wma opus", "pdf": "pdf", "word": "doc docx",
    "excel": "xls xlsx ods", "pptx": "ppt pptx", "code": "py js ts jsx tsx html css java c cpp cs go rs rb php swift kt sh sql lua", "archive": "zip rar tar gz 7z bz2 xz",
    "text": "txt md rst log", "data": "csv tsv json xml"}.items() for ending in endings.split()}
# What nobody means by "this project": what it was built from and into, and its history. The same as the coding agent leaves out.
_LEFT_OUT = frozenset((".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env", "__pycache__", ".mypy_cache", ".pytest_cache", "dist", "build", ".idea", ".vscode", ".next",
                       "target", *BACKUP_DIRS))


def _file_category(path: Path) -> str:
    return "folder" if path.is_dir() else _KIND_OF.get(path.suffix.lower()[1:], "unknown")


def _fmt_size(size: int) -> str:
    amount, units = float(size), ["B", "KB", "MB", "GB"]
    while amount >= 1024 and len(units) > 1:
        amount, units = amount / 1024, units[1:]
    return f"{amount:.0f} B" if units[0] == "B" else f"{amount:.1f} {units[0]}"


def _count_files(folder: Path, most: int = LONG) -> int:
    many = 0
    for _where, folders, files in os.walk(folder):
        folders[:] = [name for name in folders if name not in _LEFT_OUT]
        many += len(files)
        if many >= most:                         # a whole drive let fall here must not hold the window up
            return most
    return many


class FileDropZone(Painted):
    """A slim row to drop a file or a folder on, or to press and choose one; then it shows which, with a cross at the end to take it away again."""

    HAND = True
    CROSS = 34                                   # as wide as the cross's place
    file_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setFixedHeight(46)
        self._current_file: str | None = None
        self._folder_files = 0
        self._over, self._dash = False, 0.0
        self._march = QTimer(self)               # the dashes walk only while something is over the row
        self._march.setInterval(40)
        self._march.timeout.connect(self._walk)

    def _walk(self):
        if self._over or self.underMouse():
            self._dash = (self._dash + 0.8) % 20
            self.update()
        else:
            self._march.stop()

    def enterEvent(self, e):
        super().enterEvent(e)
        self._march.start()

    # what is chosen
    def current_file(self) -> str | None:
        return self._current_file

    def clear_file(self):
        self._current_file = None
        self.update()

    def _set_file(self, path: str):
        self._current_file, self._folder_files = path, _count_files(Path(path)) if Path(path).is_dir() else 0
        self.update()
        self.file_selected.emit(path)

    def _browse(self):
        """Qt has no window that takes a file as well as a folder, so it is asked first; a folder is for writing code."""
        menu, home = QMenu(self), str(Path.home())
        menu.setStyleSheet(f"QMenu {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }} QMenu::item {{ padding: 6px 18px; }} "
                           f"QMenu::item:selected {{ background: {C.PRI_GHO}; }}")
        a_file, a_folder = menu.addAction("📄  Dosya seç…"), menu.addAction("📁  Klasör seç…  (kod için)")
        chosen, path = menu.exec(QCursor.pos()), ""
        if chosen is a_folder:
            path = QFileDialog.getExistingDirectory(self, "FRIDAY için proje klasörü seç", home)
        elif chosen is a_file:
            kinds = (("Bütün dosyalar", "*"), ("Resimler", "*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg"), ("Belgeler", "*.pdf *.docx *.txt *.md *.pptx"),
                     ("Tablolar ve veri", "*.csv *.xlsx *.json *.xml"), ("Kod", "*.py *.js *.ts *.html *.css *.java *.cpp *.go"), ("Ses", "*.mp3 *.wav *.ogg *.m4a *.aac *.flac"),
                     ("Video", "*.mp4 *.avi *.mov *.mkv *.wmv *.webm"), ("Arşivler", "*.zip *.rar *.tar *.gz *.7z"))
            path, _kind = QFileDialog.getOpenFileName(self, "FRIDAY için dosya seç", home, ";;".join(f"{name} ({ends})" for name, ends in kinds))
        if path:
            self._set_file(path)

    # the mouse
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self._current_file and e.position().x() > self.width() - self.CROSS:
            self.clear_file()
        else:
            self._browse()

    def _hold(self, over: bool) -> None:
        self._over = over
        self.update()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._march.start()
            self._hold(True)

    def dragLeaveEvent(self, _):
        self._hold(False)

    def dropEvent(self, e):
        self._hold(False)
        path = next((url.toLocalFile() for url in e.mimeData().urls()), "")
        if path and Path(path).exists():
            self._set_file(path)

    # what it looks like
    def draw(self, p, W, H):
        hot, full = self.underMouse(), bool(self._current_file)
        edge, ground = (qcol(C.GREEN), blend(C.GREEN, 0.07)) if full else (qcol(C.PRI), blend(C.PRI, 0.14)) if self._over else (
            blend(C.PRI, 0.75 if hot else 0.38), blend(C.PRI, 0.08 if hot else 0.04))
        pen = QPen(edge, 1, Qt.PenStyle.SolidLine if full else Qt.PenStyle.DashLine)
        pen.setDashOffset(self._dash)
        p.setPen(pen)
        p.setBrush(QBrush(ground))
        p.drawPolygon(chamfer(QRectF(0.5, 0.5, W - 1, H - 1), 7))
        if full:
            self._draw_file(p, W, H)
        elif self._over:
            _write(p, QRectF(0, 0, W, H), "YÜKLEMEK İÇİN BIRAK", px_font(12, BOLD, spacing=2), C.PRI, MIDDLE)
        else:
            paint_icon(p, "plus", QRectF(10, H / 2 - 10, 20, 20), qcol(C.PRI) if hot else blend(C.PRI, 0.8))
            _write(p, QRectF(36, 0, W - 44, H), "Dosya ya da klasör sürükle · ya da tıkla", px_font(11, BOLD, spacing=1.4), C.TEXT if hot else C.TEXT_MED)

    def _draw_file(self, p, W, H):
        path = Path(self._current_file)
        kind = _file_category(path)
        try:
            about = f"KLASÖR  ·  {self._folder_files}{'+' if self._folder_files >= LONG else ''} dosya" if kind == "folder" else (
                f"{path.suffix.upper()[1:] or 'DOSYA'}  ·  {_fmt_size(path.stat().st_size)}")
        except OSError:                          # taken away in the meantime
            about = "dosya artık yerinde değil"
        sign, colour = _FILE_ICONS[kind]
        _write(p, QRectF(8, 0, 26, H), sign, QFont("Segoe UI Emoji" if _OS == "Windows" else "Arial", 13), colour, MIDDLE)
        room = W - 40 - self.CROSS
        _write(p, QRectF(40, 4, room, H / 2 - 3), path.name, px_font(12, BOLD), C.WHITE, cut=Qt.TextElideMode.ElideMiddle)
        _write(p, QRectF(40, H / 2, room, H / 2 - 4), about, px_font(10, mono=True), C.TEXT_DIM)
        paint_icon(p, "close", QRectF(W - self.CROSS + 7, H / 2 - 10, 20, 20), with_alpha(C.RED, 0.8))


# ── plates ───────────────────────────────────────────────────────────────────
class HoloPanel(Painted):
    """A dark plate with two cut corners, its edge lit from the top left; a title over it with a small mark at the right. What stands in it goes into `body`, small
    buttons beside the title come by `add_header_widget`. flat: no plate, only the title, for a part of another plate."""

    HEADER, RADIUS = 34, 16

    def __init__(self, title: str = "", code: str = "", parent=None, pad: int = 12, flat: bool = False):
        super().__init__(parent)
        self._title, self._code, self._flat = str(title or ""), str(code or ""), bool(flat)
        self._beside: list[QWidget] = []
        side = (2 if flat else pad) + 2
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(side, self.HEADER + 4 if title else side - 2, side, side)
        self.body.setSpacing(8)

    def set_title(self, text: str) -> None:
        self._title = str(text or "")
        self.update()

    def set_code(self, text: str) -> None:
        self._code = str(text or "")
        self.update()

    def add_header_widget(self, widget: QWidget) -> None:
        widget.setParent(self)
        self._beside.append(widget)
        widget.show()
        self._place()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def _place(self) -> float:
        """Put the title's buttons in their places, from the right; what is left of the row ends where this says."""
        x = float(self.width() - (6 if self._flat else 14))
        for widget in reversed(self._beside):
            if not widget.isHidden():
                x -= widget.width()
                widget.move(int(x), (self.HEADER - widget.height()) // 2 + 1)
                x -= 6
        return x

    def draw(self, p, W, H):
        left, middle = 4.0 if self._flat else 16.0, self.HEADER / 2 + 1
        if not self._flat:
            p.setBrush(QBrush(with_alpha(C.PANEL, 0.95)))
            p.setPen(QPen(_across(0, 0, W, H, (0.0, C.PRI), (0.22, C.BORDER), (0.75, C.BORDER), (1.0, C.ACC)), 1.2))
            p.drawPolygon(chamfer(QRectF(0.7, 0.7, W - 1.4, H - 1.4), min(self.RADIUS, H / 4)))
        if not self._title:
            return
        right = self._place()
        if self._code:
            words, font = sentence(self._code), px_font(10, BOLD)
            p.setFont(font)
            wide = p.fontMetrics().horizontalAdvance(words) + 18
            mark = QRectF(right - wide, middle - 10, wide, 20)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(with_alpha(C.PRI, 0.14)))
            p.drawPolygon(chamfer(mark, 5))
            _write(p, mark, words, font, C.PRI_DIM, MIDDLE)
            right -= wide
        _write(p, QRectF(left, middle - 11, max(10.0, right - left - 8), 22), sentence(self._title), px_font(12.5 if self._flat else 14, BOLD, spacing=0.2), C.TEXT_MED if self._flat else C.TEXT)
        if not self._flat:
            p.setPen(QPen(_across(left, 0, W - left, 0, (0.0, with_alpha(C.PRI, 0.30)), (1.0, with_alpha(C.ACC, 0.0))), 1))
            p.drawLine(QLineF(left, self.HEADER, W - left, self.HEADER))


class PanelText:
    """A plate's title ("title") or mark ("code"), written to and read like a label."""

    def __init__(self, panel: HoloPanel, which: str = "title"):
        self._panel, self._which = panel, which

    def setText(self, text) -> None:             # noqa: N802 - Qt's way of naming
        (self._panel.set_title if self._which == "title" else self._panel.set_code)(text)

    def text(self) -> str:
        return self._panel._title if self._which == "title" else self._panel._code


# ── figures ──────────────────────────────────────────────────────────────────
class RingGauge(Painted):
    """A ring that fills up to its figure, which stands in the middle; red when it is nearly full."""

    HOT = 85

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self._label, self._share, self._text = label, 0.0, "--"
        self.setMinimumSize(68, 92)

    def set_value(self, pct: float, text: str) -> None:
        now = max(0.0, min(100.0, float(pct))), text
        if now != (self._share, self._text):
            self._share, self._text = now
            self.update()

    def draw(self, p, W, H):
        unknown, foot = self._text in ("N/A", "--"), 18
        r, middle = min(W - 6, H - foot - 6) / 2, QPointF(W / 2, (H - foot) / 2)
        ring = QRectF(middle.x() - r + 4, middle.y() - r + 4, 2 * r - 8, 2 * r - 8)

        def pen(brush):
            return QPen(brush, 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen(QBrush(with_alpha(C.PRI, 0.14))))
        p.drawEllipse(ring)
        if self._share > 0 and not unknown:
            light = QConicalGradient(middle, 90)
            hot = self._share > self.HOT
            light.setColorAt(0.0, qcol(C.RED if hot else C.ACC))
            light.setColorAt(1.0, qcol(C.RED if hot else C.PRI))
            p.setPen(pen(QBrush(light)))
            p.drawArc(ring, 90 * 16, -int(57.6 * self._share))
        _write(p, QRectF(middle.x() - r, middle.y() - 0.3 * r, 2 * r, 0.6 * r), "—" if unknown else self._text, px_font(max(11, 0.34 * r), BOLD), C.TEXT_DIM if unknown else C.WHITE, MIDDLE)
        _write(p, QRectF(0, H - foot, W, foot), sentence(self._label), px_font(11, MEDIUM), C.TEXT_DIM, MIDDLE)


class Sparkline(Painted):
    """The last values as a line that moves along. It is as high as the highest of them, but `floor` at least: a quiet line stays low."""

    def __init__(self, samples: int = 60, floor: float = 0.25, parent=None):
        super().__init__(parent)
        self._seen: deque = deque(maxlen=max(2, samples))
        self._floor = floor
        self.setMinimumHeight(48)

    def push(self, value: float) -> None:
        self._seen.append(max(0.0, float(value)))
        self.update()

    def draw(self, p, W, H):
        p.setPen(QPen(with_alpha(C.PRI, 0.10), 1))
        p.drawLine(QLineF(0, H - 1, W, H - 1))
        if len(self._seen) < 2:
            return
        step, high = W / (self._seen.maxlen - 1), 1.15 * max(self._floor, *self._seen)
        points = [QPointF(W - step * back, H - 3 - (H - 8) * value / high) for back, value in enumerate(reversed(self._seen))]        # the newest is at the right edge
        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)
        under = QPainterPath(line)
        under.lineTo(points[-1].x(), H)
        under.lineTo(points[0].x(), H)
        p.fillPath(under, _across(0, 0, 0, H, (0.0, with_alpha(C.ACC, 0.28)), (1.0, with_alpha(C.PRI, 0.0))))
        p.setPen(QPen(_across(0, 0, W, 0, (0.0, C.PRI), (1.0, C.ACC)), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line)
        _dot(p, points[0].x(), points[0].y(), 2.5, C.WHITE)


class DataRow(Painted):
    """One fact: its name at the left, what it is at the right."""

    def __init__(self, key: str, value: str = "--", colour: str | None = None, parent=None):
        super().__init__(parent)
        self._key, self._value, self._colour = key, value, colour
        self.setFixedHeight(24)

    def set_value(self, value: str, colour: str | None = None) -> None:
        if (value, colour) != (self._value, self._colour):
            self._value, self._colour = value, colour
            self.update()

    def draw(self, p, W, H):
        name = sentence(self._key)
        _write(p, QRectF(0, 0, W, H), name, px_font(12), C.TEXT_DIM)
        left = p.fontMetrics().horizontalAdvance(name) + 18
        _write(p, QRectF(left, 0, max(10, W - left), H), self._value, px_font(12, BOLD), _pal(self._colour) or C.TEXT, RIGHT)


# ── buttons ──────────────────────────────────────────────────────────────────
class IconButton(QPushButton):
    """A small plate with a drawing on it and, when it was given some, words beside it. `_hero` makes it the round light of the microphone, `_hero_off` puts that out."""

    _hero = _hero_off = False
    _corners = ("tl", "br")

    def __init__(self, kind: str, size: int = 32, text: str = "", colour: str | None = None, parent=None):
        super().__init__(parent)
        self._kind, self._words, self._colour, self._small = kind, str(text or ""), colour, not text
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self.setFixedHeight(size)
        if self._small:
            self.setFixedWidth(size)
        else:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_look(self, kind: str | None = None, text: str | None = None, colour: str | None = None) -> None:
        self._kind = self._kind if kind is None else kind
        self._colour = colour
        self.setText(self._words if text is None else text)

    def setText(self, text) -> None:             # noqa: N802 - Qt's way of naming; Qt itself is not told, or it would write the words too
        self._words = str(text or "")
        self.update()

    def text(self) -> str:
        return self._words

    def paintEvent(self, _):
        p = QPainter(self)
        if p.isActive():
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            (self._draw_light if self._hero else self._draw_plate)(p, self.width(), self.height(), self.underMouse() or self.isDown())
            p.end()

    def _draw_light(self, p, W, H, hot):
        live, every = not self._hero_off, ("tl", "tr", "br", "bl")
        p.setPen(QPen(with_alpha(C.ACC if live else C.MUTED_C, 0.95 if hot else 0.6), 1.3))
        p.drawPolygon(chamfer(QRectF(1, 1, W - 2, H - 2), 0.27 * W, every))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(qcol(C.PANEL2 if not live else C.PRI_DIM if hot else C.PRI)))
        p.drawPolygon(chamfer(QRectF(0.1 * W, 0.1 * W, 0.8 * W, H - 0.2 * W), 0.22 * W, every))
        paint_icon(p, self._kind, QRectF(0.32 * W, 0.32 * H, 0.36 * W, 0.36 * H), qcol(C.DARK if live else C.TEXT_DIM))

    def _draw_plate(self, p, W, H, hot):
        on = self.isChecked()
        p.setPen(QPen(qcol(C.PRI if on or hot or self.hasFocus() else C.BORDER), 1.2))
        p.setBrush(QBrush(qcol(C.PRI) if on else with_alpha(C.PANEL2 if hot else C.PANEL, 0.92)))
        p.drawPolygon(chamfer(QRectF(0.7, 0.7, W - 1.4, H - 1.4), min(12.0, 0.22 * H), self._corners))
        ink = qcol(C.DARK if on else C.WHITE if hot else C.TEXT_DIM if not self.isEnabled() else _pal(self._colour) or C.TEXT)
        if self._small:
            paint_icon(p, self._kind, QRectF(0.28 * W, 0.28 * H, 0.44 * W, 0.44 * H), ink)
        else:
            paint_icon(p, self._kind, QRectF(14, (H - 15) / 2, 15, 15), ink)
            _write(p, QRectF(38, 0, max(10, W - 50), H), self._words, px_font(11, BOLD, spacing=1.6), ink)


# ── the window's edges ───────────────────────────────────────────────────────
class StateChip(Painted):
    """What she is doing now, with a light in its colour."""

    _SHOWN = {"LISTENING": ("Dinliyor", "GREEN"), "SPEAKING": ("Konuşuyor", "ACC"), "THINKING": ("Düşünüyor", "ACC2"), "PROCESSING": ("İşliyor", "ACC2"), "MUTED": ("Sessiz", "MUTED_C"),
              "TEXT_READY": ("Yazılı komut", "PRI"), "PTT_READY": ("Bas-konuş", "PRI_DIM"), "INITIALISING": ("Sistemler açılıyor", "PRI"), "ONLINE": ("Çevrimiçi", "PRI"),
              "IDLE": ("Çevrimiçi", "PRI"), "SLEEPING": ("Uykuda", "PRI")}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state, self._note = "INITIALISING", ""
        self.setFixedSize(220, 36)

    def set_note(self, note: str) -> None:
        """Something that holds for longer, beside the state ("SESSİZ MOD"); "" takes it away."""
        note = str(note or "").strip()
        note = turkish.upper(note[:1]) + turkish.lower(note[1:])
        if note != self._note:
            self._note = note
            self.setToolTip(note)
            self.update()

    def set_state(self, state: str) -> None:
        state = str(state or "").upper()
        if state != self._state:
            self._state = state
            self.update()

    def draw(self, p, W, H):
        words, colour = self._SHOWN.get(self._state, (self._state, "PRI"))
        light, at = qcol(getattr(C, colour)), QPointF(22, H / 2)
        p.setBrush(QBrush(with_alpha(C.PANEL, 0.92)))
        p.setPen(QPen(with_alpha(light, 0.55), 1))
        p.drawPolygon(chamfer(QRectF(0.6, 0.6, W - 1.2, H - 1.2), 10))
        glow = QRadialGradient(at, 11)
        glow.setColorAt(0, with_alpha(light, 0.85))
        glow.setColorAt(1, with_alpha(light, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(at, 11, 11)
        _dot(p, at.x(), at.y(), 3.2, C.WHITE)
        _write(p, QRectF(40, 0, W - 52, H), f"{words} · {self._note}" if self._note else words, px_font(11 if self._note else 13, BOLD, spacing=0.4), C.TEXT, MIDDLE)


class HeaderBar(QWidget):
    """The strip at the top with the clock. What is behind the middle shows through it."""


class DockBar(QWidget):
    """The row of buttons at the bottom; each of them is a plate of its own, so the row has none."""


class StatusStrip(Painted):
    """The lowest line: lights with their names at the left, a few words at the right. What does not fit is left out."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(26)
        self._items: list[tuple[str, str]] = []
        self._words = ""

    def set_items(self, items) -> None:
        items = [(str(name), str(colour)) for name, colour in items]
        if items != self._items:
            self._items = items
            self.update()

    def set_right(self, text: str) -> None:
        self._words = str(text or "")
        self.update()

    def draw(self, p, W, H):
        p.fillRect(self.rect(), with_alpha(C.DARK, 0.6))
        p.setPen(QPen(with_alpha(C.PRI, 0.14), 1))
        p.drawLine(QLineF(0, 0.5, W, 0.5))
        font, x = px_font(10.5, MEDIUM, spacing=0.3), 14.0
        _write(p, QRectF(0, 0, W - 14, H), self._words, font, C.TEXT_DIM, RIGHT)
        wide = p.fontMetrics().horizontalAdvance
        end = W - wide(self._words) - 24
        for name, colour in self._items:
            if x + 11 + wide(name) > end:
                break
            _dot(p, x + 3, H / 2, 2.6, _pal(colour) or C.PRI)
            _write(p, QRectF(x + 11, 0, wide(name) + 4, H), name, font, C.TEXT_MED)
            x += wide(name) + 34


class CommandFrame(Painted):
    """The line one writes on; brighter while the cursor is in it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(40)
        if (app := QApplication.instance()) is not None:
            app.focusChanged.connect(self._look_again)

    def _look_again(self, *_who):
        try:
            self.update()
        except RuntimeError as exc:              # the window is closing and this is gone already
            _swallowed(exc)

    def draw(self, p, W, H):
        at = QApplication.focusWidget()
        writing = at is not None and self.isAncestorOf(at)
        p.setPen(QPen(_across(0, 0, W, 0, (0.0, C.PRI), (1.0, C.PRI if writing else C.BORDER)), 1.6 if writing else 1.2))
        p.drawLine(QLineF(0, H - 1, W, H - 1))


# ── rows of a list ───────────────────────────────────────────────────────────
class _Row(Painted):
    """One thing of a list; `clicked` gives its id."""

    HAND = True
    clicked = pyqtSignal(str)
    TALL = 40

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self.TALL)
        self._of: dict | None = None

    def _set(self, what: dict | None) -> None:
        self._of = what
        self.update()

    def pressed(self, x: float) -> None:
        self.clicked.emit(self._of["id"])

    def mousePressEvent(self, e):
        if self._of and e.button() == Qt.MouseButton.LeftButton:
            self.pressed(e.position().x())

    def draw(self, p, W, H):
        if self._of:
            if self.underMouse():
                p.fillRect(self.rect(), blend(C.PRI, 0.08))
            self.draw_row(p, W, self._of)


class RoutineRow(_Row):
    """A routine: its name, when it comes next, and a switch at the right that turns it on and off."""

    toggled = pyqtSignal(str, bool)
    SWITCH_W = 30

    def set_routine(self, routine: dict | None) -> None:
        self._set(routine)

    def pressed(self, x):
        if x >= self.width() - self.SWITCH_W - 6:
            self.toggled.emit(self._of["id"], not self._of.get("enabled"))
        else:
            super().pressed(x)

    def draw_row(self, p, W, routine):
        on, x = bool(routine.get("enabled")), W - self.SWITCH_W
        light = qcol(C.GREEN if on else C.TEXT_DIM)
        _dot(p, 5, 11, 3, light)
        p.setPen(QPen(blend(light, 0.75 if on else 0.45), 1))
        p.setBrush(QBrush(blend(light, 0.22 if on else 0.05)))
        p.drawRoundedRect(QRectF(x + 0.5, 4.5, self.SWITCH_W - 1, 13), 6.5, 6.5)
        _dot(p, W - 7.5 if on else x + 7.5, 11, 4.2, light)
        _write(p, QRectF(14, 1, max(10, x - 22), 20), routine.get("name") or "", px_font(11, BOLD), C.WHITE if on else C.TEXT_DIM)
        _write(p, QRectF(14, 21, W - 14, 16), routine.get("_when") or "", px_font(10), C.TEXT_DIM)


class TaskRow(_Row):
    """A job in the background: its name, how much of its time is used, and what it told last."""

    TALL = 46
    _SHOWN = {"running": ("", "PRI"), "queued": ("SIRADA", "TEXT_DIM"), "scheduled": ("", "ACC2"), "waiting_quota": ("BEKLİYOR", "ACC"), "done": ("BİTTİ", "GREEN"), "failed": ("HATA", "RED"),
              "cancelled": ("DURDU", "TEXT_DIM")}

    def set_task(self, task: dict | None) -> None:
        self._set(task)

    def _state_text(self, task: dict) -> str:
        status = task["status"]
        if status == "running":
            return f"{task['used']['seconds'] / 60:.0f}/{task['budget']['minutes']}m"
        if status == "scheduled":
            return time.strftime("%H:%M", time.localtime(task.get("not_before") or 0))
        return self._SHOWN.get(status, (status.upper(),))[0]

    def draw_row(self, p, W, task):
        status, state = task["status"], self._state_text(task)
        light = qcol(getattr(C, self._SHOWN.get(status, ("", "PRI"))[1]))
        _dot(p, 5, 10, 3, light)
        font = px_font(10, mono=True)
        p.setFont(font)
        wide = p.fontMetrics().horizontalAdvance(state) + 4
        _write(p, QRectF(W - wide, 1, wide, 18), state, font, light, RIGHT)
        _write(p, QRectF(14, 1, max(10, W - wide - 22), 18), task.get("title") or "", px_font(11, BOLD), C.WHITE)
        used = 1.0 if status == "done" else min(1.0, task["used"]["seconds"] / max(1.0, 60.0 * task["budget"]["minutes"]))
        p.fillRect(QRectF(14, 22, W - 14, 3), blend(C.PRI, 0.12))
        p.fillRect(QRectF(14, 22, (W - 14) * used, 3), light)
        whatever = status in ("failed", "waiting_quota")          # then the last line says why, whatever its kind
        told = next((event.get("text") or "" for event in reversed(task.get("events") or []) if whatever or event.get("kind") in ("progress", "tool", "note", "finding")), "")
        _write(p, QRectF(14, 27, W - 14, 16), told, px_font(10), C.TEXT_DIM)
