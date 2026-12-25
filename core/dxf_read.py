"""Somebody else's drawing, read without AutoCAD: the surveyor's parcel, a plan that came by mail.

    load(path)      -> Drawing      everything in the model space, blocks opened, in metres where the file says its unit
    report(d)       -> words        size, layers, blocks, closed areas with the name written in them, dimensions, texts
    parcel(d)       -> [[x, y], …]  the parcel's corners when one closed line is certainly it, else []
    picture(d)      -> a PIL image of the lines

Text and binary DXF of every version since R12. A .dwg is AutoCAD's closed format and is told so. The file is only read.
"""
from __future__ import annotations

import math
import re
import struct
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from core.swallowed import note as _swallowed

MOST_BYTES, MOST_PARTS, MOST_DEEP = 400_000_000, 1_500_000, 12
_UNITS = {1: (0.0254, "inç"), 2: (0.3048, "fit"), 4: (0.001, "mm"), 5: (0.01, "cm"), 6: (1.0, "m"), 7: (1000.0, "km"), 10: (0.9144, "yarda"), 14: (0.1, "dm"), 21: (0.3048006096, "fit")}


class DxfError(ValueError):
    """The sentence is for the user."""


class Shape(NamedTuple):
    kind: str                          # line | poly | circle | arc | text | dim | mark (the lines of a dimension) | marktext | other
    layer: str
    points: tuple                      # [(x, y), …]; of a circle or an arc its line cut into short pieces
    closed: bool
    text: str
    size: float                        # height of a text, radius of a circle, the value of a dimension
    turn: float
    hold: str = "ls"                   # where the point stands in a text: l, m, r and a, m, s, d as Pillow names them


class Drawing(NamedTuple):
    name: str
    version: str
    unit: str                          # "m", "mm", … or "" when the file does not say
    scale: float                       # what one unit is in metres (1 when unknown)
    shapes: list
    blocks: Counter                    # how often each named block is placed
    layers: dict                       # name → True when it is on
    kinds: Counter                     # entity types of the model space as the file names them
    cut: bool                          # not everything was read: too much
    whole: bool = True                 # the file has its end; one that broke off on the way has none


# ── the pairs ────────────────────────────────────────────────────────────────
def _binary(data: bytes):
    i, wide = 22, True
    if len(data) > 24 and data[22] == 0 and data[23] != 0:             # before R13 a code is one byte
        wide = False
    size = len(data)
    while i < size:
        if wide:
            code, i = struct.unpack_from("<h", data, i)[0], i + 2
        else:
            code, i = data[i], i + 1
            if code == 255:
                code, i = struct.unpack_from("<h", data, i)[0], i + 2
        if 10 <= code <= 59 or 110 <= code <= 149 or 210 <= code <= 239 or 460 <= code <= 469 or 1010 <= code <= 1059:
            value, i = struct.unpack_from("<d", data, i)[0], i + 8
        elif 60 <= code <= 79 or 170 <= code <= 179 or 270 <= code <= 289 or 370 <= code <= 389 or 400 <= code <= 409 or 1060 <= code <= 1070:
            value, i = struct.unpack_from("<h", data, i)[0], i + 2
        elif 90 <= code <= 99 or 420 <= code <= 429 or 440 <= code <= 459 or code == 1071:
            value, i = struct.unpack_from("<i", data, i)[0], i + 4
        elif 160 <= code <= 169:
            value, i = struct.unpack_from("<q", data, i)[0], i + 8
        elif 290 <= code <= 299:
            value, i = data[i], i + 1
        elif 310 <= code <= 319 or code == 1004:
            i += 1 + data[i]
            continue
        else:
            end = data.index(b"\0", i)
            value, i = data[i:end], end + 1
        yield code, value


def _written(data: bytes):
    lines = data.split(b"\n")
    for k in range(0, len(lines) - 1, 2):
        try:
            code = int(lines[k])
        except ValueError:
            if not lines[k].strip():
                continue
            if k < 4:
                return                                                 # not a drawing at all; load() says so
            raise DxfError("dosyanın içi bozuk; satırları karışmış") from None
        yield code, lines[k + 1].rstrip(b"\r")


def _number(v) -> float:
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else 0.0
    try:
        n = float(v)
    except ValueError:
        return 0.0
    return n if math.isfinite(n) else 0.0


class _Tags(dict):
    """One entity: {code: its values in order}."""

    def n(self, code: int, other: float = 0.0) -> float:
        return _number(self[code][0]) if code in self else other

    def i(self, code: int, other: int = 0) -> int:
        return int(self.n(code, other))

    def all(self, code: int) -> list[float]:
        return [_number(v) for v in self.get(code, ())]


# ── words ────────────────────────────────────────────────────────────────────
def _plain(text: str) -> str:
    """Without AutoCAD's marks: %%c is ø, \\U+0131 is ı, {\\fArial|b0;Salon\\P24 m²} is "Salon 24 m²"."""
    text = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), text)
    text = re.sub(r"\\M\+\d([0-9A-Fa-f]{4})", "", text)
    for sign, letter in (("c", "ø"), ("d", "°"), ("p", "±")):
        text = re.sub(f"%%{sign}", letter, text, flags=re.I)
    text = re.sub(r"%%(\d{3})", lambda m: chr(int(m[1])), re.sub(r"%%[uoOUkK]", "", text))
    return " ".join(text.split())


def _many(text: str) -> str:
    text = text.replace("\\\\", "\x01").replace("\\{", "\x02").replace("\\}", "\x03")
    text = re.sub(r"\\S([^;]*?)[\^/#]([^;]*?);", lambda m: f"{m[1]}/{m[2]}" if m[1].strip() and m[2].strip() else m[1] + m[2], text)
    text = re.sub(r"\\[PXN]", "\n", re.sub(r"\\~", " ", text))
    text = re.sub(r"\\p[^;]*;|\\[ACcfFHQTW][^;\\]*;|\\[LlOoKk]", "", text)
    text = re.sub(r"[{}]", "", text).replace("\x01", "\\").replace("\x02", "{").replace("\x03", "}")
    return "\n".join(s for s in (_plain(line) for line in text.split("\n")) if s)


# ── lines ────────────────────────────────────────────────────────────────────
def _arc(cx, cy, r, begin, end) -> list[tuple]:
    """From begin to end counter-clockwise, in degrees."""
    sweep = (end - begin) % 360 or 360
    n = max(4, min(128, math.ceil(sweep / 7.5)))
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in (math.radians(begin + sweep * k / n) for k in range(n + 1))]


def _bulged(points: list, bulges: list, closed: bool) -> list[tuple]:
    out, n = [], len(points)
    for k in range(n if closed else n - 1):
        a, b, g = points[k], points[(k + 1) % n], bulges[k]
        out.append(a)
        gap = math.dist(a, b)
        if abs(g) > 1e-9 and gap > 1e-12:
            r = gap * (1 + g * g) / (4 * abs(g))
            h = (r - abs(g) * gap / 2) * (1 if g > 0 else -1)
            cx, cy = (a[0] + b[0]) / 2 - (b[1] - a[1]) / gap * h, (a[1] + b[1]) / 2 + (b[0] - a[0]) / gap * h
            p, q = math.degrees(math.atan2(a[1] - cy, a[0] - cx)), math.degrees(math.atan2(b[1] - cy, b[0] - cx))
            pieces = _arc(cx, cy, r, p, q) if g > 0 else _arc(cx, cy, r, q, p)[::-1]
            out += pieces[1:-1]
    if not closed and points:
        out.append(points[-1])
    return out


def _spline(e: _Tags) -> list[tuple]:
    control, fit = list(zip(e.all(10), e.all(20))), list(zip(e.all(11), e.all(21)))
    knots, degree = e.all(40), e.i(71, 3)
    if len(control) > degree >= 1 and len(knots) >= len(control) + degree + 1:
        weights = e.all(41) if len(e.get(41, ())) == len(control) else [1.0] * len(control)
        lo, hi = knots[degree], knots[len(control)]
        out, n = [], min(200, max(16, 6 * len(control)))
        for s in range(n + 1):                                         # de Boor
            t = lo + (hi - lo) * s / n
            k = next((i for i in range(len(control) - 1, degree - 1, -1) if knots[i] <= t), degree)
            d = [(control[j][0] * weights[j], control[j][1] * weights[j], weights[j]) for j in range(k - degree, k + 1)]
            for r in range(1, degree + 1):
                for j in range(degree, r - 1, -1):
                    a, b = knots[j + k - degree], knots[j + 1 + k - r]
                    f = (t - a) / (b - a) if b != a else 0.0
                    d[j] = tuple((1 - f) * u + f * v for u, v in zip(d[j - 1], d[j]))
            if d[degree][2]:
                out.append((d[degree][0] / d[degree][2], d[degree][1] / d[degree][2]))
        return out
    return fit or control


def _ellipse(e: _Tags) -> tuple[list, bool]:
    cx, cy, mx, my, ratio = e.n(10), e.n(20), e.n(11), e.n(21), e.n(40, 1)
    a, b = e.n(41), e.n(42, 2 * math.pi)
    sweep = (b - a) % (2 * math.pi) or 2 * math.pi
    turn = -1 if e.n(230, 1) < 0 else 1
    n = max(8, math.ceil(sweep / 0.13))
    out = [(cx + mx * math.cos(t) - turn * my * ratio * math.sin(t), cy + my * math.cos(t) + turn * mx * ratio * math.sin(t)) for t in (a + sweep * k / n for k in range(n + 1))]
    return out, abs(sweep - 2 * math.pi) < 1e-6


def _shapes(kind: str, e: _Tags, layer: str, vertices: list):
    """What an entity looks like in its own space."""
    flip = -1.0 if e.n(230, 1) < 0 and kind not in ("LINE", "SPLINE", "ELLIPSE", "MTEXT", "DIMENSION", "3DFACE", "POINT") else 1.0           # drawn seen from below
    f = lambda pts: tuple((flip * x, y) for x, y in pts)                                                                                      # noqa: E731
    if kind == "LINE":
        yield Shape("line", layer, ((e.n(10), e.n(20)), (e.n(11), e.n(21))), False, "", 0.0, 0.0)
    elif kind == "LWPOLYLINE":
        points, bulges = [], []
        for code, v in e.get(-1, ()):                                  # x, y and the bulge that belongs to it, in the order of the file
            if code == 10:
                points.append([v, 0.0])
                bulges.append(0.0)
            elif points and code == 20:
                points[-1][1] = v
            elif points and code == 42:
                bulges[-1] = v
        closed = bool(e.i(70) & 1)
        points = [tuple(p) for p in points]
        if points:
            yield Shape("poly", layer, f(_bulged(points, bulges, closed)), closed or len(points) > 3 and math.dist(points[0], points[-1]) < 1e-9, "", 0.0, 0.0)
    elif kind == "POLYLINE":
        flags = e.i(70)
        if flags & 80:                                                 # a mesh in space
            yield Shape("other", layer, (), False, "", 0.0, 0.0)
        elif rows := [v for v in vertices if not v.i(70) & 16]:         # without the frame a curve hangs on
            points = [(v.n(10), v.n(20)) for v in rows]
            closed = bool(flags & 1)
            yield Shape("poly", layer, f(_bulged(points, [v.n(42) for v in rows], closed)), closed or len(points) > 3 and math.dist(points[0], points[-1]) < 1e-9, "", 0.0, 0.0)
    elif kind == "CIRCLE":
        yield Shape("circle", layer, f(_arc(e.n(10), e.n(20), e.n(40), 0, 360)), True, "", e.n(40), 0.0)
    elif kind == "ARC":
        yield Shape("arc", layer, f(_arc(e.n(10), e.n(20), e.n(40), e.n(50), e.n(51, 360))), False, "", e.n(40), 0.0)
    elif kind == "ELLIPSE":
        points, whole = _ellipse(e)
        yield Shape("arc", layer, tuple(points), whole, "", 0.0, 0.0)
    elif kind == "SPLINE":
        yield Shape("arc", layer, tuple(_spline(e)), bool(e.i(70) & 1), "", 0.0, 0.0)
    elif kind in ("TEXT", "ATTRIB"):
        placed = 11 in e and (e.i(72) or e.i(73) or e.i(74))
        hold = {1: "m", 2: "r", 4: "m"}.get(e.i(72), "l") + ("m" if e.i(72) == 4 else {1: "d", 2: "m", 3: "a"}.get(e.i(73) or e.i(74), "s"))
        yield Shape("text", layer, f([(e.n(11), e.n(21)) if placed else (e.n(10), e.n(20))]), False, _plain(e["t"]), e.n(40, 1), e.n(50), hold if placed else "ls")
    elif kind == "MTEXT":
        turn = math.degrees(math.atan2(e.n(21), e.n(11))) if 11 in e else e.n(50)
        yield Shape("text", layer, ((e.n(10), e.n(20)),), False, _many(e["t"]), e.n(40, 1), turn, "lmr"[(max(1, e.i(71, 1)) - 1) % 3] + "amd"[min(2, (max(1, e.i(71, 1)) - 1) // 3)])
    elif kind in ("MULTILEADER", "MLEADER"):
        said = _many("".join(v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v) for v in e.get(304, ())[:1]))
        yield Shape("text" if said else "other", layer, ((e.n(12), e.n(22)),) if said else (), False, said, e.n(41, 1), 0.0)
    elif kind.endswith("DIMENSION"):
        said, sort, value = _many(e["t"]), e.i(70) & 7, e.n(42)
        if 42 not in e:                                                # files before 2000 do not write the value
            a, b, c = (e.n(13), e.n(23)), (e.n(14), e.n(24)), (e.n(15), e.n(25))
            way = math.radians(e.n(50))
            value = {0: abs((b[0] - a[0]) * math.cos(way) + (b[1] - a[1]) * math.sin(way)), 1: math.dist(a, b), 3: math.dist((e.n(10), e.n(20)), c), 4: math.dist((e.n(10), e.n(20)), c)}.get(sort, 0.0)
        yield Shape("dim", layer, ((e.n(11, e.n(10)), e.n(21, e.n(20))),), False, "" if said in ("<>", " ") else said.replace("<>", ""), value if sort not in (2, 5) else 0.0, float(sort))
    elif kind in ("SOLID", "TRACE", "3DFACE"):
        a, b, c, d = ((e.n(10 + k), e.n(20 + k)) for k in range(4))
        yield Shape("poly", layer, f([a, b, d, c] if kind != "3DFACE" else [a, b, c, d]), True, "", 0.0, 0.0)
    else:
        yield Shape("other", layer, (), False, "", 0.0, 0.0)


# ── the file ─────────────────────────────────────────────────────────────────
def load(path) -> Drawing:
    path = Path(path)
    if path.stat().st_size > MOST_BYTES:
        raise DxfError(f"{path.name} okunamayacak kadar büyük")
    data = path.read_bytes()
    head = data[:22]
    if re.match(rb"AC10\d\d", head):
        raise DxfError(f"{path.name} DWG biçiminde; AutoCAD'in kapalı biçimi, onu açamıyorum. AutoCAD'de ya da ücretsiz ODA File Converter'da DXF olarak kaydedersen okurum")
    try:
        got = _load(path, data, _binary(data) if head.startswith(b"AutoCAD Binary DXF") else _written(data))
    except DxfError:
        raise
    except (struct.error, IndexError, ValueError, OverflowError, RecursionError) as exc:
        _swallowed(exc)
        raise DxfError(f"{path.name} okunamadı; bozuk ya da yarım inmiş bir DXF olabilir") from None
    if got is None:
        raise DxfError(f"{path.name} bir DXF çizimi değil")
    return got


def _load(path: Path, data: bytes, pairs) -> Drawing | None:
    header: dict[str, dict] = {}
    section = var = ""
    named = False                                                      # after "SECTION" comes its name
    records: list[tuple[str, str, _Tags]] = []                          # (section, type, tags)
    now: _Tags | None = None
    order: list = []
    seen = whole = False

    def letters(v) -> str:
        if not isinstance(v, bytes):
            return str(v)
        try:
            return v.decode("utf-8")
        except UnicodeDecodeError:
            return v.decode(code_page, "replace")
    code_page = "cp1254"
    if m := re.search(rb"\$DWGCODEPAGE\s+3\s+ANSI_(\d+)", data[:200_000]):
        code_page = {b"932": "cp932", b"936": "gbk", b"949": "cp949", b"950": "cp950"}.get(m[1], f"cp{m[1].decode()}")
        try:
            b"".decode(code_page)
        except LookupError:
            code_page = "cp1254"
    for code, value in pairs:
        if code == 999:
            continue
        if code == 0:
            word = letters(value).strip().upper()
            now = None
            if word == "SECTION":
                section, named, seen = "", True, True
            elif word == "ENDSEC":
                section = ""
            elif word == "EOF":
                whole = True
                break
            elif section in ("TABLES", "BLOCKS", "ENTITIES"):
                now, order = _Tags(), []
                records.append((section, word, now))
                now["t"] = ""
                if word == "LWPOLYLINE":
                    now[-1] = order
                if len(records) > 4 * MOST_PARTS:
                    break
            continue
        if named and code == 2:
            section, named = letters(value).strip().upper(), False
            continue
        if section == "HEADER":
            if code == 9:
                var = letters(value).strip().upper()
                header[var] = {}
            elif var:
                header[var][code] = value
            continue
        if now is None:
            continue
        if code == 1 or code == 3 and records[-1][1] == "MTEXT":        # a long text comes in pieces; elsewhere 3 is the name of a style
            now["t"] = now["t"] + letters(value) if records[-1][1] == "MTEXT" else letters(value)
        if -1 in now and code in (10, 20, 42):
            order.append((code, _number(value)))
        elif code < 1000 and code != 3:
            now.setdefault(code, []).append(value)
    if not seen:
        return None
    say = lambda e, code, other="": letters(e[code][0]).strip() if code in e else other               # noqa: E731
    layers: dict[str, bool] = {}
    blocks: dict[str, list] = {}
    model: list = []
    block, base, poly = None, (0.0, 0.0), None
    for section, kind, e in records:
        if section == "TABLES":
            if kind == "LAYER" and 2 in e:
                layers[_plain(say(e, 2))] = e.i(62, 7) >= 0 and not e.i(70) & 1
            continue
        if kind == "BLOCK":
            block, base = say(e, 2).upper(), (e.n(10), e.n(20))
            blocks[block] = [base]
            poly = None
            continue
        if kind == "ENDBLK":
            block = None
            continue
        if kind == "VERTEX":
            if poly is not None:
                poly.append(e)
            continue
        if kind == "SEQEND":
            poly = None
            continue
        inside: list = []
        if kind == "POLYLINE":
            poly = inside
        place = blocks[block] if section == "BLOCKS" and block is not None else model if section == "ENTITIES" else None
        if place is not None:
            place.append((kind, e, _plain(say(e, 8, "0")) or "0", inside))
    # the paper lies in blocks of its own; what is on it in the entity section says so
    model = [x for x in model if x[1].i(67) != 1]
    if not model and "*MODEL_SPACE" in blocks:
        model = blocks["*MODEL_SPACE"][1:]
    placed: Counter = Counter()
    shapes: list[Shape] = []
    full = False

    holding: list = []                                                 # the blocks being drawn just now: one that holds itself is not drawn again

    def put(rows, matrix, layer_of: str, deep: int, marks: bool = False) -> None:
        nonlocal full
        a, b, c, d, tx, ty = matrix
        grow = math.sqrt(abs(a * d - b * c))
        turn = math.degrees(math.atan2(c, a))
        for kind, e, layer, inside in rows:
            if len(shapes) >= MOST_PARTS:
                full = True
                return
            layer = layer_of if layer == "0" and layer_of else layer
            if e.i(60) == 1 or kind in ("VIEWPORT", "ATTDEF"):
                continue
            if kind.endswith("DIMENSION") and 2 in e and say(e, 2).upper() in blocks and deep < MOST_DEEP:
                name = say(e, 2).upper()                               # how it is drawn lies in a block, already in its place
                bx, by = blocks[name][0]
                x, y = e.n(12) - bx, e.n(22) - by
                put(blocks[name][1:], (a, b, c, d, a * x + b * y + tx, c * x + d * y + ty), layer, deep + 1, True)
            if kind in ("INSERT", "ACAD_TABLE"):
                name = say(e, 2).upper()
                if not name.startswith("*") and not marks:
                    placed[_plain(say(e, 2))] += 1
                if name not in blocks or deep >= MOST_DEEP or name in holding:
                    continue
                sx, sy, w = (e.n(41, 1) or 1, e.n(42, 1) or 1, math.radians(e.n(50))) if kind == "INSERT" else (1.0, 1.0, math.atan2(e.n(21), e.n(11, 1)))
                flip = -1.0 if e.n(230, 1) < 0 else 1.0
                (bx, by), rows_in = blocks[name][0], blocks[name][1:]
                holding.append(name)
                for row in range(max(1, min(200, e.i(71, 1))) if kind == "INSERT" else 1):
                    for col in range(max(1, min(200, e.i(70, 1))) if kind == "INSERT" else 1):
                        ox, oy = col * e.n(44), row * e.n(45)
                        # base point off, sized, moved in the array, turned, put in its place, seen from below when it says so
                        m = (flip * sx * math.cos(w), -flip * sy * math.sin(w), sx * math.sin(w), sy * math.cos(w))
                        x = flip * (e.n(10) + ox * math.cos(w) - oy * math.sin(w)) - (m[0] * bx + m[1] * by)
                        y = e.n(20) + ox * math.sin(w) + oy * math.cos(w) - (m[2] * bx + m[3] * by)
                        put(rows_in, (a * m[0] + b * m[2], a * m[1] + b * m[3], c * m[0] + d * m[2], c * m[1] + d * m[3], a * x + b * y + tx, c * x + d * y + ty), layer, deep + 1, marks)
                        if full:
                            return
                holding.pop()
                continue
            for s in _shapes(kind, e, layer, inside):
                if deep or matrix != (1, 0, 0, 1, 0, 0):
                    s = s._replace(points=tuple((a * x + b * y + tx, c * x + d * y + ty) for x, y in s.points), size=s.size * grow if s.kind != "dim" else s.size,
                                   turn=s.turn + turn if s.kind == "text" else s.turn)
                if marks:
                    if s.kind in ("dim", "other"):
                        continue
                    s = s._replace(kind="marktext" if s.kind == "text" else "mark")
                shapes.append(s)
    put(model, (1, 0, 0, 1, 0, 0), "", 0)
    units = header.get("$INSUNITS", {}).get(70)
    scale, unit = _UNITS.get(int(_number(units)) if units is not None else 0, (1.0, ""))
    version = letters(header.get("$ACADVER", {}).get(1, b"")).strip()
    return Drawing(path.name, version, unit, scale, shapes, placed, layers, Counter(k for k, *_ in model if k != "ATTRIB"), full, whole or len(records) > 4 * MOST_PARTS)


# ── what is in it ────────────────────────────────────────────────────────────
def area(points) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]]))) / 2 if len(points) > 2 else 0.0


def _length(s: Shape) -> float:
    pts = [*s.points, s.points[0]] if s.closed and s.points else s.points
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _inside(points, p) -> bool:
    got, (x, y) = False, p
    for (x1, y1), (x2, y2) in zip(points, [*points[1:], points[0]]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            got = not got
    return got


def box(d: Drawing) -> tuple | None:
    """What the lines cover: (left, bottom, right, top) in units of the file."""
    pts = [p for s in d.shapes if s.kind in ("line", "poly", "circle", "arc") and d.layers.get(s.layer, True) for p in s.points]
    return (min(x for x, _y in pts), min(y for _x, y in pts), max(x for x, _y in pts), max(y for _x, y in pts)) if pts else None


def guess(d: Drawing) -> tuple[float, str, bool]:
    """(metres in one unit, its name, was it said?). A file that says nothing is taken for what a building fits in: over 1000 across is mm or cm."""
    if d.unit:
        return d.scale, d.unit, True
    b = box(d)
    wide = max(b[2] - b[0], b[3] - b[1]) if b else 0
    dims = sorted(s.size for s in d.shapes if s.kind == "dim" and s.size > 0)
    middle = dims[len(dims) // 2] if dims else 0
    if middle >= 700 or not dims and wide >= 5000:
        return 0.001, "mm", False
    if 40 <= middle < 700 or not dims and wide >= 1000:
        return 0.01, "cm", False
    return 1.0, "m", False


def _called(texts: list) -> str:
    """What the words standing in a closed line call it: the parcel's word, else the largest; an outline with many rooms has no name."""
    land = [t for t in texts if _LAND.search(t.text)]
    texts = [t for t in texts if not re.fullmatch(r"\W*\d[\d.,]*\s*m[²2]?\W*", t.text.strip())]           # the figure of its area is not its name
    if not texts or not land and len({t.text for t in texts}) > 3:
        return ""
    return " ".join(max(land or texts, key=lambda t: t.size).text.split())[:60]


def regions(d: Drawing) -> list[tuple[str, float, str, tuple]]:
    """Closed lines from the largest: (layer, area in m², the first text that stands in it and in none smaller, points)."""
    k = guess(d)[0]
    closed = sorted((s for s in d.shapes if s.kind == "poly" and s.closed and 2 < len(s.points) < 5000), key=lambda s: area(s.points))[-400:]
    texts = [s for s in d.shapes if s.kind == "text" and re.search(r"[^\W\d_]{2}", s.text)][:3000]
    taken: dict[int, list] = {}
    for t in texts:
        home = next((i for i, s in enumerate(closed) if _inside(s.points, t.points[0])), None)
        if home is not None:
            taken.setdefault(home, []).append(t)
    out = [(s.layer, area(s.points) * k * k, _called(taken.get(i, [])), s.points) for i, s in enumerate(closed)]
    return [r for r in reversed(out) if r[1] > 0.05]


_LAND = re.compile(r"(?i)parsel|parcel|arsa|m[üu]lkiyet|property|lot[ _-]?line|imar[ _-]?s[ıi]n[ıi]r")


def parcel(d: Drawing) -> list[list[float]]:
    """The corners in metres, the middle of the parcel at (0, 0), y to the north as it is drawn. [] when more than one line could be it."""
    k = guess(d)[0]
    rows = [r for r in regions(d) if 30 <= r[1] <= 500_000]
    by_layer = [r for r in rows if _LAND.search(r[0])]
    by_word = [r for r in rows if re.search(r"(?i)\bparsel|\barsa\b", r[2])]
    for found in (by_layer, by_word):
        if found and (len(found) == 1 or found[0][1] > 1.02 * found[1][1] and all(_inside(found[0][3], (sum(x for x, _ in r[3]) / len(r[3]), sum(y for _, y in r[3]) / len(r[3]))) for r in found[1:])):
            points = [p for i, p in enumerate(found[0][3]) if math.dist(p, found[0][3][i - 1]) * k > 0.005]
            if len(points) > 60:
                return []
            cx, cy = (min(x for x, _ in points) + max(x for x, _ in points)) / 2, (min(y for _, y in points) + max(y for _, y in points)) / 2
            out = [[round((x - cx) * k, 3), round((y - cy) * k, 3)] for x, y in points]
            turn = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, [*out[1:], out[0]]))
            return out if turn > 0 else out[::-1]
    return []


def _m(v: float) -> str:
    return f"{v:,.2f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def words(d: Drawing) -> str:
    """Every text of the drawing once, a line each, as they come in the file."""
    return "\n".join(dict.fromkeys(" ".join(s.text.split()) for s in d.shapes if s.kind == "text" and s.text.strip()))


def report(d: Drawing, long: bool = False) -> str:
    k, unit, said = guess(d)
    b, n = box(d), 400 if long else 12
    out = [f"{d.name}: {sum(d.kinds.values())} nesne, {len(d.layers)} katman."]
    if b:
        out.append(f"Çizimin kapladığı yer {_m((b[2] - b[0]) * k)} × {_m((b[3] - b[1]) * k)} m (birim {unit}" + ("" if said else "; dosyada yazmıyor, ölçülerden tahmin") + ").")
    use: dict[str, list] = {}
    for s in d.shapes:
        row = use.setdefault(s.layer, [0, 0.0])
        row[0] += 1
        row[1] += _length(s) * k if s.kind in ("line", "poly", "circle", "arc") else 0
    if use:
        rows = sorted(use.items(), key=lambda r: -r[1][0])
        out.append("Katmanlar: " + "; ".join(f"{name}{'' if d.layers.get(name, True) else ' (kapalı)'} {c} nesne" + (f", {_m(m)} m çizgi" if m > 0.005 else "") for name, (c, m) in rows[:n]) + (f" … {len(rows) - n} katman daha" if len(rows) > n else ""))
    if d.blocks:
        rows = d.blocks.most_common()
        out.append("Bloklar: " + ", ".join(f"{name} ×{c}" for name, c in rows[:n]) + (f" … {len(rows) - n} blok daha" if len(rows) > n else ""))
    same = Counter((r[2], _m(r[1]), r[0]) for r in regions(d))         # the same outline on ten sheets is said once
    rows = sorted(same.items(), key=lambda r: not r[0][0])
    if rows:
        out.append("Kapalı alanlar: " + "; ".join((f"{called} " if called else "") + f"{size} m² ({layer})" + (f" ×{c}" if c > 1 else "") for (called, size, layer), c in rows[:n]) + (f" … {len(rows) - n} alan daha" if len(rows) > n else ""))
    if land := parcel(d):
        out.append(f"Parsel: {_m(area(land))} m², {len(land)} köşe, kenarları " + ", ".join(_m(math.dist(p, land[(i + 1) % len(land)])) for i, p in enumerate(land)) + " m.")
    dims = [s for s in d.shapes if s.kind == "dim"]
    if dims:
        out.append("Ölçüler: " + ", ".join(s.text or f"{_m(s.size * k)} m" for s in dims[:n] if s.text or s.size) + (f" … {len(dims) - n} ölçü daha" if len(dims) > n else ""))
    said_in = words(d).split("\n") if d.shapes else []
    if any(said_in):
        out.append("Yazılar: " + " | ".join(w[:80] for w in said_in[:3 * n]) + (f" … {len(said_in) - 3 * n} yazı daha" if len(said_in) > 3 * n else ""))
    if other := {t: c for t, c in d.kinds.items() if t in ("3DSOLID", "BODY", "REGION", "MESH", "SURFACE", "ACAD_PROXY_ENTITY", "IMAGE", "OLE2FRAME")}:
        out.append("İçine bakmadıklarım: " + ", ".join(f"{c} {t}" for t, c in other.items()) + ".")
    if d.cut:
        out.append("Çizim çok büyük; bir bölümü okunmadı.")
    if not d.whole:
        out.append("Dosyanın sonu yok; inmesi yarım kalmış olabilir, çizimin bir bölümü eksik olabilir.")
    return "\n".join(out)


def _write(sheet, pen, at: tuple, s: Shape, font) -> None:
    from PIL import Image, ImageDraw
    ink, hold = (20, 60, 140) if s.kind == "text" else (170, 60, 40), s.hold if "\n" not in s.text else s.hold.replace("s", "d")
    try:
        if abs((s.turn + 180) % 360 - 180) < 3:
            pen.text(at, s.text, fill=ink, font=font, anchor=hold, spacing=2)
            return
        l, t, r, b = pen.textbbox((0, 0), s.text, font=font, anchor=hold, spacing=2)
        side = int(2 * max(abs(l), abs(t), abs(r), abs(b))) + 4         # a leaf turned about its middle, where the text hangs
        if side > 4000:
            return
        leaf = Image.new("L", (side, side), 0)
        ImageDraw.Draw(leaf).text((side / 2, side / 2), s.text, fill=255, font=font, anchor=hold, spacing=2)
        leaf = leaf.rotate(s.turn, resample=Image.Resampling.BICUBIC)
        sheet.paste(ink, (round(at[0] - side / 2), round(at[1] - side / 2)), leaf)
    except (ValueError, OSError) as exc:                               # a letter the font cannot draw
        _swallowed(exc)


def picture(d: Drawing, longest: int = 2400):
    """The drawing black on white, as large as its lines need."""
    from PIL import Image, ImageDraw

    from core.arch_drawings import _font
    b = box(d)
    if b is None:
        raise DxfError(f"{d.name} içinde çizilecek bir şey yok")
    # A lone point far away would make the rest a dot: the frame is where nearly all of it lies.
    xs, ys = (sorted(v[i] for s in d.shapes if s.points and s.kind != "dim" and d.layers.get(s.layer, True) for v in (s.points[0], s.points[-1])) for i in (0, 1))
    cut = len(xs) // 200
    frame = [xs[cut], ys[cut], xs[-1 - cut], ys[-1 - cut]]
    if (b[2] - b[0]) * (b[3] - b[1]) < 9 * (frame[2] - frame[0]) * (frame[3] - frame[1]):
        frame = list(b)
    wide, high = max(frame[2] - frame[0], 1e-9), max(frame[3] - frame[1], 1e-9)
    k = (longest - 80) / max(wide, high)
    sheet = Image.new("RGB", (max(200, round(wide * k) + 80), max(200, round(high * k) + 80)), "white")
    pen = ImageDraw.Draw(sheet)
    at = lambda p: (40 + (p[0] - frame[0]) * k, sheet.height - 40 - (p[1] - frame[1]) * k)            # noqa: E731
    far = 20 * longest
    for s in d.shapes:
        if not s.points or not d.layers.get(s.layer, True):
            continue
        pts = [at(p) for p in s.points]
        if any(abs(v) > far for p in pts for v in p):
            continue
        if s.kind in ("text", "marktext"):
            px = max(9, min(120, round(s.size * k * 1.35)))             # the height in the file is that of a capital letter
            _write(sheet, pen, pts[0], s, _font(px))
        elif len(pts) > 1:
            pen.line([*pts, pts[0]] if s.closed else pts, fill=(25, 25, 25) if s.kind != "mark" else (170, 60, 40), width=2 if s.kind != "mark" else 1)
    return sheet
