"""The window's small line drawings. Drawn by the program and not taken from the system's emoji, so they are the same on every computer and none is ever an empty box.

Each is a line of text in a square from -1 to 1 with its middle at 0 0; its strokes are parted by |:

    M x y L x y … Z    a line, closed with Z            C x y x y x y    a curve onwards
    E x y a b          an ellipse, its middle and radii  R x y w h r     a rectangle with corners of radius r
    A x y w h a b      a piece of the ellipse in that box, b degrees from a
    * in front of it   filled
"""
from __future__ import annotations

from functools import lru_cache

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen

ICONS = {
    "attach": "M .5 -.05 L .01 .58 C -.12 .73 -.34 .76 -.5 .64 C -.66 .52 -.68 .29 -.56 .13 L .02 -.62 C .11 -.72 .26 -.74 .36 -.66 C .47 -.58 .48 -.42 .4 -.32 L -.15 .39",
    "brain": "M 0 -.78 C -.65 -1.1 -.98 -.35 -.67 -.12 C -1.1 .38 -.55 .95 0 .68 C .55 .95 1.1 .38 .67 -.12 C .98 -.35 .65 -1.1 0 -.78 | M 0 -.64 L 0 .58 | M -.2 -.25 L -.52 -.38 | M -.18 .35 L -.55 .16 | M .2 -.25 L .52 -.38 | M .18 .35 L .55 .16",
    "calendar": "R -.8 -.65 1.6 1.45 .15 | M -.8 -.25 L .8 -.25 | M -.4 -.85 L -.4 -.5 | M .4 -.85 L .4 -.5",
    "camera": "M -.8 -.35 C -.8 -.6 -.6 -.8 -.35 -.8 L .35 -.8 C .6 -.8 .8 -.6 .8 -.35 L .8 .35 C .8 .6 .6 .8 .35 .8 L -.35 .8 C -.6 .8 -.8 .6 -.8 .35 L -.8 -.35 | E 0 0 .38 .38 | M .45 -.45 L .46 -.45",
    "chat": "M -.85 -.4 C -.85 -.57 -.72 -.7 -.55 -.7 L .55 -.7 C .72 -.7 .85 -.57 .85 -.4 L .85 .15 C .85 .32 .72 .45 .55 .45 L -.55 .45 C -.72 .45 -.85 .32 -.85 .15 L -.85 -.4 | M -.35 .45 L -.55 .85 L .05 .45",
    "close": "M -.5 -.5 L .5 .5 | M .5 -.5 L -.5 .5",
    "cloud": "M -.55 .45 C -.77 .45 -.95 .32 -.95 .15 C -.95 -.02 -.77 -.15 -.55 -.15 L -.47 -.3 C -.41 -.48 -.24 -.6 -.05 -.6 C .17 -.6 .36 -.44 .39 -.23 L .5 -.15 C .72 -.15 .9 -.02 .9 .15 C .9 .32 .72 .45 .5 .45 L -.55 .45",
    "code": "M -.35 -.55 L -.85 0 L -.35 .55 | M .35 -.55 L .85 0 L .35 .55 | M .15 -.7 L -.15 .7",
    "cube": "M 0 -.9 L .8 -.4 L .8 .5 L 0 .95 L -.8 .5 L -.8 -.4 Z | M -.8 -.4 L 0 .05 | M .8 -.4 L 0 .05 | M 0 .05 L 0 .95",
    "doc": "M -.6 -.85 L .25 -.85 L .6 -.5 L .6 .85 L -.6 .85 Z | M -.35 -.2 L .35 -.2 | M -.35 .15 L .35 .15 | M -.35 .5 L .35 .5",
    "expand": "M -.75 -.75 L -.43 -.75 | M -.75 -.75 L -.75 -.43 | M .75 -.75 L .43 -.75 | M .75 -.75 L .75 -.43 | M .75 .75 L .43 .75 | M .75 .75 L .75 .43 | M -.75 .75 L -.43 .75 | M -.75 .75 L -.75 .43",
    "eye": "M -.9 0 C -.3 -.57 .3 -.57 .9 0 C .3 .57 -.3 .57 -.9 0 | E 0 0 .25 .25",
    "film": "R -.9 -.65 1.8 1.3 .3 | M -.22 -.32 L .36 0 L -.22 .32 Z",
    "folder": "M -.85 -.55 L -.3 -.55 L -.15 -.35 L .85 -.35 L .85 .65 L -.85 .65 Z",
    "gear": "M .61 -.12 L .88 0 L .86 .17 L .57 .24 L .52 .34 L .62 .62 L .49 .73 L .24 .57 L .12 .61 L 0 .88 L -.17 .86 L -.24 .57 L -.34 .52 L -.62 .62 L -.73 .49 L -.57 .24 L -.61 .12 L -.88 0 L -.86 -.17 L -.57 -.24 L -.52 -.34 L -.62 -.62 L -.49 -.73 L -.24 -.57 L -.12 -.61 L 0 -.88 L .17 -.86 L .24 -.57 L .34 -.52 L .62 -.62 L .73 -.49 L .57 -.24 Z | E 0 0 .26 .26",
    "globe": "E 0 0 .85 .85 | E 0 0 .38 .85 | M -.85 0 L .85 0",
    "grid": "R -.8 -.8 .7 .7 .12 | R -.8 .1 .7 .7 .12 | R .1 -.8 .7 .7 .12 | R .1 .1 .7 .7 .12",
    "home": "M -.8 -.05 L 0 -.8 L .8 -.05 | R -.55 -.2 1.1 .95 0",
    "knight": "M -.55 .85 L .6 .85 L .45 .1 C .55 -.45 .15 -.85 -.2 -.85 L -.3 -.6 L -.75 -.15 L -.6 .1 L -.1 -.05 L -.55 .55 L -.55 .85",
    "mail": "R -.85 -.6 1.7 1.2 .12 | M -.8 -.5 L 0 .1 L .8 -.5",
    "map": "M -.85 -.55 L -.3 -.8 L .3 -.55 L .85 -.8 L .85 .55 L .3 .8 L -.3 .55 L -.85 .8 Z | M -.3 -.8 L -.3 .55 | M .3 -.55 L .3 .8",
    "mic": "M -.28 -.57 C -.28 -.72 -.15 -.85 0 -.85 C .15 -.85 .28 -.72 .28 -.57 L .28 -.08 C .28 .07 .15 .2 0 .2 C -.15 .2 -.28 .07 -.28 -.08 L -.28 -.57 | A -.55 -.55 1.1 1 200 140 | M 0 .45 L 0 .85",
    "mic_off": "M -.28 -.57 C -.28 -.72 -.15 -.85 0 -.85 C .15 -.85 .28 -.72 .28 -.57 L .28 -.08 C .28 .07 .15 .2 0 .2 C -.15 .2 -.28 .07 -.28 -.08 L -.28 -.57 | A -.55 -.55 1.1 1 200 140 | M 0 .45 L 0 .85 | M -.8 -.8 L .8 .8",
    "monitor": "R -.85 -.65 1.7 1.1 .1 | M 0 .45 L 0 .75 | M -.4 .75 L .4 .75",
    "plan": "M .12 .82 L -.82 .82 L -.82 -.82 L .82 -.82 L .82 .82 L .61 .82 | M -.82 .04 L .08 .04 L .08 -.29 | M .61 .82 L .61 .33 | A .12 .33 .98 .98 90 90",
    "play": "M -.85 -.3 C -.85 -.47 -.72 -.6 -.55 -.6 L .55 -.6 C .72 -.6 .85 -.47 .85 -.3 L .85 .3 C .85 .47 .72 .6 .55 .6 L -.55 .6 C -.72 .6 -.85 .47 -.85 .3 L -.85 -.3 | M -.22 -.3 L .35 0 L -.22 .3 Z",
    "plus": "M -.6 0 L .6 0 | M 0 -.6 L 0 .6",
    "pointer": "M -.35 -.85 L .7 .15 L .18 .2 L .42 .78 L .12 .88 L -.1 .32 L -.35 .6 Z | M -.65 -.35 L -.95 -.35 | M -.65 .1 L -.95 .1",
    "pulse": "M -.9 0 L -.45 0 L -.2 -.65 L .15 .65 L .4 0 L .9 0",
    "send": "M -.6 -.7 L .75 0 L -.6 .7 L -.3 0 Z",
    "sheet": "R -.75 -.8 1.5 1.6 .1 | M -.75 -.25 L .75 -.25 | M -.75 .25 L .75 .25 | M -.15 -.8 L -.15 .8",
    "shield": "M 0 -.85 L .72 -.55 L .62 .25 C .44 .55 .23 .76 0 .88 C -.23 .76 -.44 .55 -.62 .25 L -.72 -.55 L 0 -.85 | M -.32 0 L -.06 .28 L .36 -.24",
    "sliders": "M -.8 -.55 L .8 -.55 | *E -.32 -.55 .17 .17 | M -.8 0 L .8 0 | *E .32 0 .17 .17 | M -.8 .55 L .8 .55 | *E -.08 .55 .17 .17",
    "sound": "M -.8 -.3 L -.4 -.3 L 0 -.7 L 0 .7 L -.4 .3 L -.8 .3 Z | A -.3 -.5 .8 1 -60 120",
    "stop": "R -.45 -.45 .9 .9 0",
    "swap": "A -.95 -.95 1.9 1.9 25 130 | A -.95 -.95 1.9 1.9 205 130 | E 0 -.08 .34 .42 | A -.62 .4 1.24 .9 25 130",
}


def _stroke(words: list[str]) -> QPainterPath:
    path, at, kind = QPainterPath(), 0, ""
    if words[0] in "ERA":
        n = [float(word) for word in words[1:]]
        if words[0] == "E":
            path.addEllipse(QRectF(n[0] - n[2], n[1] - n[3], 2 * n[2], 2 * n[3]))
        elif words[0] == "R":
            path.addRoundedRect(QRectF(*n[:4]), n[4], n[4])
        else:
            path.arcMoveTo(QRectF(*n[:4]), n[4])
            path.arcTo(QRectF(*n[:4]), n[4], n[5])
        return path
    while at < len(words):
        if words[at].isalpha():
            kind, at = words[at], at + 1
            if kind == "Z":
                path.closeSubpath()
            continue
        many = 6 if kind == "C" else 2
        {"M": path.moveTo, "L": path.lineTo, "C": path.cubicTo}[kind](*map(float, words[at:at + many]))
        at += many
    return path


@lru_cache(maxsize=None)
def _strokes(kind: str) -> tuple:
    return tuple((_stroke(line.strip().lstrip("*").split()), line.strip().startswith("*")) for line in ICONS.get(kind, "").split("|") if line.strip())


def paint_icon(p: QPainter, kind: str, r: QRectF, col: QColor) -> None:
    """Draw it in this box and colour. The line keeps its width, however large the box is."""
    size = min(r.width(), r.height()) / 2
    p.save()
    p.translate(r.center())
    p.scale(size, size)
    pen = QPen(col, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    pen.setCosmetic(True)
    if p.device() is not None:                   # a pen of that kind does not grow with a sharper screen either
        pen.setWidthF(1.6 * p.device().devicePixelRatioF())
    p.setPen(pen)
    for path, filled in _strokes(kind):
        p.setBrush(QBrush(col) if filled else QBrush())
        p.drawPath(path)
    p.restore()
