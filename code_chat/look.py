"""How Kod Ajanı looks: quiet greys, one accent, plain type, line icons.

FRIDAY's own window is a glowing HUD; reading and writing for an hour needs a calm page. So this screen has its own few colours
instead of gui/theme's palette, and nothing on it glows, pulses or carries a frame it does not need.
"""
from __future__ import annotations

import html
import re

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget


class P:
    PAGE = "#212124"
    SIDE = "#1a1a1c"
    RAISED = "#2b2b2f"            # the box one writes in, the user's own messages, menus
    HOVER = "#333338"
    LINE = "#3a3a40"
    CODE = "#19191b"
    TEXT = "#ececee"
    SOFT = "#b9b9c0"
    DIM = "#8b8b94"
    ACCENT = "#6cb6d9"
    GREEN = "#7cc48f"
    RED = "#e5847c"
    ADD = "#20352a"
    CUT = "#3d2526"
    STRONG = "#ffffff"            # the main button under the pointer
    WORD = "#b79ae0"
    NUMBER = "#d9a86c"


_DARK = {k: v for k, v in vars(P).items() if k.isupper()}
_LIGHT = dict(PAGE="#fbfbfa", SIDE="#f2f2f0", RAISED="#ffffff", HOVER="#e8e8e5", LINE="#dcdcd8", CODE="#f3f3f1", TEXT="#232325", SOFT="#4d4d52", DIM="#75757c",
              ACCENT="#22769c", GREEN="#23794a", RED="#b53b32", ADD="#ddf2e3", CUT="#fae0dd", STRONG="#000000", WORD="#7340b0", NUMBER="#96590c")
_scale = [1.0]


def wear(theme: str, percent: int = 100) -> None:
    """Take these colours ("koyu", "acik" or "sistem") and this text size. What is drawn already keeps the old ones: the screen is built again."""
    if theme == "sistem":
        from PyQt6.QtGui import QGuiApplication
        theme = "acik" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light else "koyu"
    light = theme == "acik"
    for k, v in (_LIGHT if light else _DARK).items():
        setattr(P, k, v)
    if not light:                                  # the page takes the tint of the core FRIDAY wears; nothing on it glows
        from core.look import WINDOW
        from memory.config_manager import get_core_style
        own = WINDOW[get_core_style()]
        for k, name in (("PAGE", "BG"), ("SIDE", "DARK"), ("RAISED", "PANEL"), ("HOVER", "PANEL2"), ("LINE", "BORDER"), ("CODE", "DARK"), ("ACCENT", "PRI")):
            setattr(P, k, own[name])
    _scale[0] = max(0.8, min(1.5, percent / 100))


SANS = ["Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Noto Sans", "DejaVu Sans"]
MONO = ["Cascadia Code", "Cascadia Mono", "Consolas", "SF Mono", "Menlo", "JetBrains Mono", "DejaVu Sans Mono"]
MONO_CSS = ", ".join(f"'{f}'" for f in MONO) + ", monospace"


def font(px: float = 15, weight: int = 400, mono: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(MONO if mono else SANS)
    f.setPixelSize(round(px * _scale[0]))
    f.setWeight(QFont.Weight(weight))
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def label(text="", px=14, colour=None, weight=400, mono=False, wrap=False) -> QLabel:
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setFont(font(px, weight, mono))
    w.setStyleSheet(f"color: {colour or P.TEXT}; background: transparent; border: none;")
    w.setWordWrap(wrap)
    return w


def shorten(text: str, f: QFont, width: int, where=Qt.TextElideMode.ElideRight) -> str:
    return QFontMetrics(f).elidedText(text, where, width)


# ── line icons ───────────────────────────────────────────────────────────────
_LINES = {                        # on a 24 × 24 sheet; each list is one stroke
    "plus": [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
    "up": [[(12, 19), (12, 5)], [(6, 11), (12, 5), (18, 11)]],
    "down": [[(6, 9), (12, 15), (18, 9)]],
    "right": [[(9, 6), (15, 12), (9, 18)]],
    "check": [[(5, 12.5), (10, 17.5), (19, 7)]],
    "close": [[(6, 6), (18, 18)], [(18, 6), (6, 18)]],
    "folder": [[(3, 18.5), (3, 5.5), (9, 5.5), (11.5, 8), (21, 8), (21, 18.5), (3, 18.5)]],
    "file": [[(6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3)], [(14, 3), (14, 8), (19, 8)]],
    "write": [[(4, 20), (5, 15.5), (16, 4.5), (19.5, 8), (8.5, 19), (4, 20)]],
    "undo": [[(8, 5), (4, 9), (8, 13)], [(4, 9), (15, 9), (19, 12), (19, 16), (15, 19), (10, 19)]],
    "terminal": [[(5, 7), (10, 12), (5, 17)], [(12.5, 17), (19, 17)]],
    "back": [[(19, 12), (5, 12)], [(11, 6), (5, 12), (11, 18)]],
    "gear": [[(12, 2.8), (13.4, 5.6), (16.4, 4.8), (17.2, 7.8), (20.2, 9), (18.9, 12), (20.2, 15), (17.2, 16.2), (16.4, 19.2), (13.4, 18.4), (12, 21.2), (10.6, 18.4), (7.6, 19.2),
              (6.8, 16.2), (3.8, 15), (5.1, 12), (3.8, 9), (6.8, 7.8), (7.6, 4.8), (10.6, 5.6), (12, 2.8)]],
    "download": [[(12, 4), (12, 15)], [(7, 10.5), (12, 15.5), (17, 10.5)], [(5, 20), (19, 20)]],
    "eye": [[(2.5, 12), (6, 7.8), (12, 5.8), (18, 7.8), (21.5, 12), (18, 16.2), (12, 18.2), (6, 16.2), (2.5, 12)], [(12, 9.2), (14.8, 12), (12, 14.8), (9.2, 12), (12, 9.2)]],
    "again": [[(19, 12), (17.2, 16.8), (12, 19), (6.8, 16.8), (5, 12), (6.8, 7.2), (12, 5), (16.5, 6.8), (19, 9.5)], [(19, 4.5), (19, 9.5), (14, 9.5)]],
    "mic": [[(12, 3.5), (9.2, 5.5), (9.2, 11.5), (12, 13.8), (14.8, 11.5), (14.8, 5.5), (12, 3.5)], [(5.8, 11), (7.6, 15.6), (12, 17.4), (16.4, 15.6), (18.2, 11)], [(12, 17.4), (12, 21)]],
    "spark": [[(11, 3.5), (13, 9), (18.5, 11), (13, 13), (11, 18.5), (9, 13), (3.5, 11), (9, 9), (11, 3.5)], [(18.5, 16), (18.5, 21)], [(16, 18.5), (21, 18.5)]],
    "sliders": [[(4, 8), (20, 8)], [(4, 16), (20, 16)], [(9, 5.5), (9, 10.5)], [(15, 13.5), (15, 18.5)]],
}


def icon(name: str, colour: str = "", px: int = 18) -> QIcon:
    scale = 3
    pic = QPixmap(px * scale, px * scale)
    pic.fill(Qt.GlobalColor.transparent)
    p = QPainter(pic)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(px * scale / 24, px * scale / 24)
    colour = colour or P.SOFT
    p.setPen(QPen(QColor(colour), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if name == "stop":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(7, 7, 10, 10), 2, 2)
    elif name == "copy":
        p.drawRoundedRect(QRectF(9, 9, 11, 11), 2.4, 2.4)
        path = QPainterPath(QPointF(15, 6.5))
        for x, y in ((15, 4), (4, 4), (4, 15), (6.5, 15)):
            path.lineTo(x, y)
        p.drawPath(path)
    elif name == "gear":
        p.drawPolyline([QPointF(x, y) for x, y in _LINES["gear"][0]])
        p.drawEllipse(QPointF(12, 12), 3, 3)
    elif name == "search":
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
    elif name == "link":
        p.drawEllipse(QRectF(3, 8, 8, 8))
        p.drawEllipse(QRectF(13, 8, 8, 8))
        p.drawLine(QPointF(9, 12), QPointF(15, 12))
    else:
        for stroke in _LINES[name]:
            p.drawPolyline([QPointF(x, y) for x, y in stroke])
    p.end()
    pic.setDevicePixelRatio(scale)
    return QIcon(pic)


# ── buttons ──────────────────────────────────────────────────────────────────
def button(text="", kind="quiet", px=14, height=34, glyph="") -> QPushButton:
    """kind: "main" (the one thing to press), "plain" (a grey button), "quiet" (only words until the pointer is on it)."""
    b = QPushButton(text)
    b.setFont(font(px, 500 if kind == "main" else 400))
    b.setFixedHeight(height)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    back, fore, over = {"main": (P.TEXT, P.SIDE, P.STRONG), "plain": (P.HOVER, P.TEXT, P.LINE)}.get(kind, ("transparent", P.SOFT, P.HOVER))
    if glyph:
        b.setIcon(icon(glyph, fore))
        b.setIconSize(QSize(18, 18))
    b.setStyleSheet(f"QPushButton {{ background: {back}; color: {fore}; border: none; border-radius: 8px; padding: 0 {12 if text else 0}px; text-align: center; }}"
                    f"QPushButton:hover {{ background: {over}; {'' if kind == 'main' else f'color: {P.TEXT};'} }}"
                    f"QPushButton:disabled {{ color: {P.DIM}; background: {'transparent' if kind == 'quiet' else P.HOVER}; }}")
    return b


def glyph_button(name: str, tip: str, size: int = 32, colour: str = "") -> QPushButton:
    b = button("", "quiet", height=size, glyph=name)
    b.setIcon(icon(name, colour))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    return b


def round_css(on: bool = True) -> str:
    return (f"QPushButton {{ background: {P.TEXT if on else P.HOVER}; border: none; border-radius: 17px; }}"
            f"QPushButton:hover {{ background: {P.STRONG if on else P.LINE}; }}")


def menu(parent) -> QMenu:
    m = QMenu(parent)
    m.setFont(font(14))
    m.setToolTipsVisible(True)
    m.setStyleSheet(f"QMenu {{ background: {P.RAISED}; color: {P.TEXT}; border: 1px solid {P.LINE}; border-radius: 10px; padding: 5px; }}"
                    f"QMenu::item {{ padding: 7px 26px 7px 12px; border-radius: 6px; }} QMenu::item:selected {{ background: {P.HOVER}; }}"
                    f"QMenu::item:disabled {{ color: {P.DIM}; }} QMenu::separator {{ height: 1px; background: {P.LINE}; margin: 5px 8px; }}"
                    f"QMenu::indicator {{ width: 0; }}")
    return m


def scroll_css() -> str:
    return (f"QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }} QScrollBar::handle:vertical {{ background: {P.LINE}; min-height: 30px; border-radius: 3px; }}"
            f"QScrollBar::handle:vertical:hover {{ background: {P.DIM}; }} QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 1px 8px; }}"
            f"QScrollBar::handle:horizontal {{ background: {P.LINE}; min-width: 30px; border-radius: 3px; }}"
            "QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }")


def field_css(kind: str = "QLineEdit") -> str:
    return (f"{kind} {{ background: {P.RAISED}; color: {P.TEXT}; border: 1px solid {P.LINE}; border-radius: 9px; padding: {'0 11px' if kind == 'QLineEdit' else '7px 9px'}; }}"
            f"{kind}:focus {{ border-color: {P.ACCENT}; }}")


class Switch(QPushButton):
    """On or off."""

    def __init__(self, on: bool, tip: str = ""):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(40, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(tip)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(P.ACCENT), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ACCENT if self.isChecked() else P.LINE))
        p.drawRoundedRect(QRectF(2, 2, 36, 20), 10, 10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(28 if self.isChecked() else 12, 12), 7, 7)


def clear(layout) -> None:
    while layout.count():
        w = layout.takeAt(0).widget()
        if w is not None:
            w.hide()
            w.deleteLater()


# ── code ─────────────────────────────────────────────────────────────────────
_KEYWORDS = frozenset((
    "import from export default function const let var return if else elif for while in of class def async await try except catch finally raise throw "
    "new with as type interface pass break continue yield lambda None True False null true false self this public private static void int str bool float "
    "string number enum struct fn pub use mod impl match").split())
_TOKEN = re.compile(r"(#.*$|//.*$|/\*.*?\*/|\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*'|`[^`]*`|\b\d+(?:\.\d+)?\b|\b\w+\b|\s+|.)")


def _colour(token: str) -> str:
    if token.startswith(("#", "//", "/*")):
        return P.DIM
    if token[:1] in "\"'`":
        return P.GREEN
    if token[:1].isdigit():
        return P.NUMBER
    if token in _KEYWORDS:
        return P.WORD
    return P.ACCENT if token[:1].isupper() and token.isidentifier() else P.TEXT


def _keep(text: str) -> str:
    return html.escape(text).replace(" ", "&nbsp;")


def code_html(text: str) -> str:
    return "<br>".join("".join(f'<span style="color:{_colour(m.group(0))}">{_keep(m.group(0))}</span>' for m in _TOKEN.finditer(line))
                       for line in text.expandtabs(4).splitlines())


def plain_html(text: str) -> str:
    return "<br>".join(_keep(x.expandtabs(4)) for x in text.splitlines())


def diff_html(diff: str, limit: int = 400) -> str:
    out, lines, at = [], diff.splitlines(), 0
    for line in lines[:limit]:
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
        if m:
            at = int(m.group(1))
            if out:
                out.append(f'<div style="color:{P.DIM}">⋯</div>')
            continue
        kind = line[:1]
        back, fore = {"+": (P.ADD, P.TEXT), "-": (P.CUT, P.SOFT)}.get(kind, ("transparent", P.SOFT))
        number = "" if kind == "-" else str(at)
        at += kind != "-"
        out.append(f'<div style="background-color:{back};color:{fore}"><span style="color:{P.DIM}">{_keep(number.rjust(4))}&nbsp;&nbsp;</span>'
                   f'{_keep((kind if kind in "+-" and kind else " ") + " " + line[1:].expandtabs(4))}</div>')
    if len(lines) > limit:
        out.append(f'<div style="color:{P.DIM}">… {len(lines) - limit} satır daha</div>')
    return "".join(out)


def copier(plain: str, tip="Kopyala") -> QPushButton:
    b = glyph_button("copy", tip, 28, P.DIM)

    def done():
        QApplication.clipboard().setText(plain)
        b.setIcon(icon("check", P.GREEN))
        back = QTimer(b)                                    # goes with the button, should the message be drawn anew
        back.setSingleShot(True)
        back.timeout.connect(lambda: b.setIcon(icon("copy", P.DIM)))
        back.start(1300)
    b.clicked.connect(done)
    return b


class CodeBox(QFrame):
    """Monospace text that keeps its lines: it scrolls sideways instead of wrapping."""

    def __init__(self, title: str | None, body_html: str, plain: str, tall: int = 420):
        super().__init__()
        self.setObjectName("box")
        self.setStyleSheet(f"#box {{ background: {P.CODE}; border: none; border-radius: 10px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 6)
        lay.setSpacing(0)
        if title is not None:
            top = QHBoxLayout()
            top.setContentsMargins(16, 2, 6, 0)
            top.addWidget(label(title, 12, P.DIM), 1)
            top.addWidget(copier(plain))
            lay.addLayout(top)
        text = QLabel()
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setFont(font(13, mono=True))
        text.setText(f"<div style=\"font-family:{MONO_CSS}\">{body_html}</div>")
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.setStyleSheet(f"color: {P.TEXT}; background: transparent; padding: 5px 16px;")
        text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        area = plain_scroll(text)
        high = min(tall, text.sizeHint().height() + 2)
        area.setFixedHeight(high)
        area.horizontalScrollBar().rangeChanged.connect(lambda _a, more: area.setFixedHeight(high + (10 if more else 0)))
        lay.addWidget(area)


def plain_scroll(inside: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }" + scroll_css())
    area.setWidget(inside)
    return area


class Waiting(QWidget):
    """What is going on now: three soft dots and a few words, at the end of the conversation."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(30)
        self.text, self._at = "", 0
        self._clock = QTimer(self)
        self._clock.setInterval(110)
        self._clock.timeout.connect(self._step)
        self.hide()

    def say(self, text: str) -> None:
        self.text = text
        self.setVisible(bool(text))
        self._clock.start() if text else self._clock.stop()
        self.update()

    def _step(self):
        self._at = (self._at + 1) % 12
        self.update(0, 0, 40, self.height())

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        y = self.height() / 2
        for i in range(3):
            near = abs((self._at - i * 2) % 12 - 3)
            c = QColor(P.ACCENT)
            c.setAlphaF(max(0.25, 1 - near * 0.25))
            p.setBrush(c)
            p.drawEllipse(QPointF(5 + i * 10, y), 3, 3)
        p.setPen(QColor(P.DIM))
        p.setFont(font(14))
        p.drawText(self.rect().adjusted(40, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text)


