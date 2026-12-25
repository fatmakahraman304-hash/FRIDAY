"""Word, Excel and PowerPoint files of 97–2003 (.doc, .xls, .ppt), read without Office: town halls and schools still hand them out.

    word(path)    -> [paragraph or table row, …]       the text; text of footnotes, notes in the margin and text boxes after it
    excel(path)   -> [(sheet, hidden, rows)]           values as Excel last worked them out, dates as dates
    slides(path)  -> [(words of the slide, words of its notes), …]

After Microsoft's published descriptions MS-CFB, MS-DOC, MS-XLS and MS-PPT. Only reads; what it cannot read it says (Old, Locked).
"""
from __future__ import annotations

import re
import struct
from datetime import datetime, timedelta

from core.swallowed import note as _swallowed

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MOST_BYTES = 200_000_000


class Old(ValueError):
    """A sentence for the user: why this file is not read."""


class Locked(Old):
    def __init__(self):
        super().__init__("parolalı; parolasız bir kopyasını ver")


# ── the container: a small file system inside the file ───────────────────────
def streams(data: bytes, whole: bool = False) -> dict[str, bytes]:
    """{name in small letters: content}; the outermost one wins where a name comes twice (an embedded document has the same names).
    whole=True: every one of them under its full way, "folder/name"."""
    if data[:8] != MAGIC:
        raise Old("Office 97-2003 dosyası değil")
    if len(data) < 512 or data[30] not in (9, 12) or data[32] != 6:
        raise Old("dosya bozuk ya da yarım inmiş")
    big, small = 1 << data[30], 64
    first_dir, _sign, cutoff, first_mini, _n_mini, first_more, n_more = struct.unpack_from("<IIIIIII", data, 48)

    def sector(n: int) -> bytes:
        return data[(n + 1) * big:(n + 2) * big]
    tables = list(struct.unpack_from("<109I", data, 76))
    seen = 0
    while first_more < 0xFFFFFFFA and seen <= min(n_more, len(data) // big):
        more = sector(first_more)
        if len(more) < big:
            break
        numbers = struct.unpack(f"<{big // 4}I", more)
        tables += numbers[:-1]
        first_more, seen = numbers[-1], seen + 1
    fat: list[int] = []
    for n in tables:
        if n < 0xFFFFFFFA:
            part = sector(n)
            fat += struct.unpack(f"<{len(part) // 4}I", part[:len(part) // 4 * 4])

    def chain(n: int, links: list[int], take) -> bytes:
        out, been = [], set()
        while n < len(links) and n not in been:
            been.add(n)
            out.append(take(n))
            n = links[n]
        return b"".join(out)
    folder = chain(first_dir, fat, sector)
    mini = chain(first_mini, fat, sector) if first_mini < 0xFFFFFFFA else b""
    mini_links = list(struct.unpack(f"<{len(mini) // 4}I", mini[:len(mini) // 4 * 4]))
    entries = []
    for at in range(0, len(folder) - 127, 128):
        size = struct.unpack_from("<H", folder, at + 64)[0]
        left, right, child = struct.unpack_from("<III", folder, at + 68)
        start, length = struct.unpack_from("<II", folder, at + 116)
        entries.append((folder[at:at + max(0, min(64, size) - 2)].decode("utf-16-le", "replace"), folder[at + 66], left, right, child, start, length))
    if not entries:
        raise Old("dosya bozuk ya da yarım inmiş")
    pool = chain(entries[0][5], fat, sector)
    out: dict[str, bytes] = {}
    todo, been = [(entries[0][4], 0, "")], set()
    found = []
    while todo:
        n, deep, way = todo.pop()
        if n >= len(entries) or n in been:
            continue
        been.add(n)
        name, kind, left, right, child, start, length = entries[n]
        todo += [(left, deep, way), (right, deep, way)]
        if kind == 1:
            todo.append((child, deep + 1, f"{way}{name}/"))
        elif kind == 2:
            found.append((deep, way + name if whole else name, start, length))
    for _deep, name, start, length in sorted(found, key=lambda f: f[0]):
        name = name.lower()                                            # some writers put "BOOK" or "worddocument"
        if name not in out:
            whole = chain(start, mini_links, lambda k: pool[k * small:(k + 1) * small]) if length < cutoff else chain(start, fat, sector)
            out[name] = whole[:length]
    return out


def _open(path) -> dict[str, bytes]:
    with open(path, "rb") as f:
        data = f.read(MOST_BYTES + 1)
    if len(data) > MOST_BYTES:
        raise Old("okunamayacak kadar büyük")
    try:
        got = streams(data)
    except struct.error:
        raise Old("dosya bozuk ya da yarım inmiş") from None
    if "encryptedpackage" in got:
        raise Locked()
    return got


# ── Word ─────────────────────────────────────────────────────────────────────
def _pieces(doc: bytes, table: bytes) -> list[tuple[int, int, int, bool]]:
    """[(first character, last + 1, where in the stream, one byte a letter?)]"""
    at, size = struct.unpack_from("<II", doc, 0x1A2)
    clx, i = table[at:at + size], 0
    while i < len(clx) and clx[i] == 1:
        i += 3 + struct.unpack_from("<H", clx, i + 1)[0]
    if i >= len(clx) or clx[i] != 2:
        raise Old("dosya bozuk ya da yarım inmiş")
    size = struct.unpack_from("<I", clx, i + 1)[0]
    plc = clx[i + 5:i + 5 + size]
    n = (len(plc) - 4) // 12
    cps = struct.unpack_from(f"<{n + 1}I", plc, 0)
    out = []
    for k in range(n):
        fc = struct.unpack_from("<I", plc, 4 * (n + 1) + 8 * k + 2)[0]
        narrow = bool(fc & 0x40000000)
        out.append((cps[k], cps[k + 1], (fc & 0x3FFFFFFF) // 2 if narrow else fc & 0x3FFFFFFF, narrow))
    return out


def _row_ends(doc: bytes, table: bytes) -> set[int]:
    """Where in the stream the paragraphs begin that only close a table's row."""
    at, size = struct.unpack_from("<II", doc, 0x102)
    plc = table[at:at + size]
    n = (len(plc) - 4) // 8
    out = set()
    for k in range(max(0, n)):
        page = (struct.unpack_from("<I", plc, 4 * (n + 1) + 4 * k)[0] & 0x3FFFFF) * 512
        fkp = doc[page:page + 512]
        if len(fkp) < 512:
            continue
        runs = fkp[511]
        if 4 * (runs + 1) + 13 * runs > 511:
            continue
        starts = struct.unpack_from(f"<{runs + 1}I", fkp, 0)
        for r in range(runs):
            where = fkp[4 * (runs + 1) + 13 * r] * 2
            if not where:
                continue
            cb = fkp[where]
            papx = fkp[where + 1:where + 2 * cb] if cb else fkp[where + 2:where + 2 + 2 * fkp[where + 1]]
            i = 2
            while i + 2 < len(papx):
                code = papx[i] | papx[i + 1] << 8
                if code == 0x2417 and papx[i + 2]:
                    out.add(starts[r])
                    break
                spra = code >> 13
                i += 2 + ({0: 1, 1: 1, 2: 2, 3: 4, 4: 2, 5: 2, 7: 3}.get(spra) or (3 + papx[i + 2] if code != 0xD608 else 1 + (papx[i + 2] | papx[i + 3] << 8 if i + 3 < len(papx) else 0)) - (2 if spra == 6 and code != 0xD608 else 0))
    return out


def _letters_of(language: int, doc: bytes) -> str:
    """The code page of Windows a Word 6/95 file was written in: what its fonts say, else its language."""
    at, size = struct.unpack_from("<II", doc, 0xD0)
    fonts, i = doc[at + 2:at + size], 0
    while i + 5 < len(fonts):
        if fonts[i + 4] in (162, 204, 238, 161):
            return {162: "cp1254", 204: "cp1251", 238: "cp1250", 161: "cp1253"}[fonts[i + 4]]
        i += fonts[i] + 1
    pages = {0x1F: "cp1254", 0x2C: "cp1254", 0x19: "cp1251", 0x22: "cp1251", 0x23: "cp1251", 0x02: "cp1251", 0x2F: "cp1251", 0x08: "cp1253", 0x0D: "cp1255", 0x01: "cp1256",
             0x29: "cp1256", **dict.fromkeys((0x05, 0x0E, 0x15, 0x18, 0x1A, 0x1B, 0x1C, 0x24), "cp1250"), 0x11: "cp932", 0x12: "cp949", 0x04: "cp936"}
    return pages.get(language & 0x3FF, "cp1252")


_FIELD = re.compile("\x13[^\x13\x14\x15]*(?:\x14([^\x13\x15]*))?\x15")


def _plain(text: str) -> str:
    """Without the marks Word keeps between the letters: of a field only what it shows."""
    for _ in range(8):
        new = _FIELD.sub(lambda m: m[1] or "", text)
        if new == text:
            break
        text = new
    text = text.replace("\x1e", "-").replace("\x1f", "").replace("\x0b", "\n").replace("\x0c", "\n").replace("\x0e", "\n").replace("\xa0", " ")
    return re.sub("[\x00-\x08\x0f-\x1d]", "", text)


def _lines(text: str, starts: list[int] | None, ends: set[int]) -> list[str]:
    """Paragraphs, and the rows of tables as "a | b | c"."""
    out, row, cell = [], [], ""
    for m in re.finditer("[^\r\x07]*[\r\x07]?", text):
        part = m[0]
        if not part:
            continue
        if part[-1] == "\x07":
            if part == "\x07" and (starts[m.start()] in ends if starts else False):
                if row:
                    out.append(" | ".join(row))
                row, cell = [], ""
            else:
                row.append(" ".join(f"{cell} {_plain(part[:-1])}".split()))
                cell = ""
        elif row or cell:                                              # a paragraph inside a cell; or the table ended without its mark
            if row and "\x07" not in text[m.end():m.end() + 4000]:
                out.append(" | ".join(row))
                row = []
                out.append(_plain(part.rstrip("\r")))
            else:
                cell += " " + part.rstrip("\r")
        else:
            out.append(_plain(part.rstrip("\r")))
    if row or cell:
        out.append(" | ".join([*row, *([_plain(cell)] if cell.strip() else [])]))
    return out


def word(path) -> list[str]:
    got = _open(path)
    doc = got.get("worddocument", b"")
    if len(doc) < 0x200 or doc[:2] not in (b"\xec\xa5", b"\xdc\xa5", b"\x99\xa6"):
        raise Old("içinde Word belgesi yok")
    fib, flags = struct.unpack_from("<H", doc, 2)[0], struct.unpack_from("<H", doc, 0x0A)[0]
    if flags & 0x0100:
        raise Locked()
    try:
        if fib < 0x69:                                                 # Word 6 and 95: one run of single bytes
            begin, length = struct.unpack_from("<I", doc, 0x18)[0], struct.unpack_from("<I", doc, 0x34)[0]
            return _lines(doc[begin:begin + length].decode(_letters_of(struct.unpack_from("<H", doc, 6)[0], doc), "replace"), None, set())
        table = got.get("1table" if flags & 0x0200 else "0table") or got.get("0table") or got.get("1table") or b""
        letters, where = [], []
        for first, last, at, narrow in _pieces(doc, table):
            n = max(0, min(last - first, len(doc)))
            raw = doc[at:at + (n if narrow else 2 * n)]
            text = raw.decode("cp1252", "replace") if narrow else raw.decode("utf-16-le", "surrogatepass")
            if not narrow and len(text) != n:                          # a letter of two halves (an emoji) counts twice for Word
                text = "".join(chr(c) for c in struct.unpack(f"<{len(raw) // 2}H", raw[:len(raw) // 2 * 2]))
            letters.append(text)
            where += range(at, at + len(text) * (1 if narrow else 2), 1 if narrow else 2)
        whole = "".join(letters)
        ends = _row_ends(doc, table)
        counts = struct.unpack_from("<8i", doc, 0x4C)                  # text, footnotes, headers, macros, margin notes, end notes, text boxes, boxes in headers
    except struct.error:
        raise Old("dosya bozuk ya da yarım inmiş") from None
    out: list[str] = []
    at = 0
    for name, size in zip(("", "Dipnotlar", None, None, "Yorumlar", "Son notlar", "Metin kutuları", None), counts):
        size = max(0, size)
        part = whole[at:at + size]
        lines = _lines(part, where[at:at + size], ends) if name is not None else []
        if name and any(s.strip() for s in lines):
            out += ["", f"[{name}]", *(s for s in lines if s.strip())]
        elif name == "":
            out += lines
        at += size
    return [s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore") for s in out]


# ── Excel ────────────────────────────────────────────────────────────────────
_DATES = {14, 15, 16, 17, 18, 19, 20, 21, 22, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 45, 46, 47, 50, 51, 52, 53, 54, 55, 56, 57, 58}
_ERRORS = {0: "#NULL!", 7: "#DIV/0!", 15: "#VALUE!", 23: "#REF!", 29: "#NAME?", 36: "#NUM!", 42: "#N/A"}


def _is_date(pattern: str) -> bool:
    bare = re.sub(r'"[^"]*"|\\.|\[(?!h+\]|m+\]|s+\])[^\]]*\]|_.', "", pattern.split(";")[0]).lower()
    return bool(re.search(r"[ydhs]|(?<![#0])m", bare)) and not re.search(r"[#0?]", re.sub(r"\.0+", "", bare)) and "general" not in bare


def _moment(value: float, from_1904: bool):
    if not 0 <= value < 2958466:
        return value
    whole = datetime(1904, 1, 1) if from_1904 else datetime(1899, 12, 30) if value >= 60 else datetime(1899, 12, 31)
    when = whole + timedelta(days=value)
    when = (when + timedelta(microseconds=500)).replace(microsecond=0) if when.microsecond else when
    if value < 1:
        return when.time()
    return when if value % 1 else when.date()


def _rk(raw: int) -> float:
    n = (raw >> 2) - (1 << 30 if raw & 0x80000000 else 0) if raw & 2 else struct.unpack("<d", struct.pack("<Q", (raw & 0xFFFFFFFC) << 32))[0]
    n = n / 100 if raw & 1 else n
    return n


class _Letters:
    """The shared strings: one long run cut into records, and a string may be cut anywhere."""

    def __init__(self, parts: list[bytes]):
        self.parts, self.k, self.i = parts, 0, 0

    def _turn(self) -> bool:
        while self.k < len(self.parts) and self.i >= len(self.parts[self.k]):
            self.k, self.i = self.k + 1, 0
        return self.k < len(self.parts)

    def raw(self, n: int) -> bytes:
        out = b""
        while n > 0 and self._turn():
            got = self.parts[self.k][self.i:self.i + n]
            out, self.i, n = out + got, self.i + len(got), n - len(got)
        return out

    def text(self) -> str:
        head = self.raw(3)
        if len(head) < 3:
            raise EOFError
        n, flags = struct.unpack("<HB", head)
        runs = struct.unpack("<H", self.raw(2))[0] if flags & 8 else 0
        extra = struct.unpack("<I", self.raw(4))[0] if flags & 4 else 0
        out, wide = "", flags & 1
        while n > 0 and self.k < len(self.parts):
            if self.i >= len(self.parts[self.k]):
                self.k, self.i = self.k + 1, 0
                if self.k >= len(self.parts) or not self.parts[self.k]:
                    break
                wide, self.i = self.parts[self.k][0] & 1, 1             # every new record says again how wide its letters are
            size = 2 if wide else 1
            take = min(n * size, len(self.parts[self.k]) - self.i)
            if take < size:
                break
            got = self.parts[self.k][self.i:self.i + take // size * size]
            out += got.decode("utf-16-le" if wide else "latin-1", "replace")
            self.i, n = self.i + len(got), n - len(got) // size
        self.raw(4 * runs + extra)
        return out


def _short(data: bytes, at: int, new: bool, code: str, size: str = "<H") -> str:
    n = struct.unpack_from(size, data, at)[0]
    at += struct.calcsize(size)
    if not new:
        return data[at:at + n].decode(code, "replace")
    flags = data[at] if at < len(data) else 0
    at += 1 + (2 if flags & 8 else 0) + (4 if flags & 4 else 0)
    return data[at:at + 2 * n].decode("utf-16-le", "replace") if flags & 1 else data[at:at + n].decode("latin-1")


def _records(book: bytes, at: int = 0):
    while at + 4 <= len(book):
        kind, size = struct.unpack_from("<HH", book, at)
        yield at, kind, book[at + 4:at + 4 + size]
        at += 4 + size


def excel(path, most: int = 200_000) -> list[tuple[str, bool, list[list]]]:
    got = _open(path)
    book = got.get("workbook") or got.get("book") or b""
    if len(book) < 8:
        raise Old("içinde Excel tablosu yok")
    version = struct.unpack_from("<H", book, 4)[0]
    new, code = version >= 0x600, "cp1254"
    names, words, formats, styles, from_1904 = [], [], {}, [], False
    parts: list[bytes] | None = None
    try:
        for _at, kind, body in _records(book):
            if kind == 0x3C and parts is not None:
                parts.append(body)
                continue
            if parts is not None:
                reader = _Letters(parts)
                reader.raw(8)
                try:
                    while len(words) < 5_000_000:
                        words.append(reader.text())
                except (EOFError, struct.error):
                    pass  # the end of the strings
                parts = None
            if kind == 0x2F:
                raise Locked()
            if kind == 0x42 and len(body) >= 2:
                page = struct.unpack_from("<H", body)[0]
                code = {1200: "cp1254", 0x8001: "cp1252", 0x8000: "mac_roman", 10000: "mac_roman", 10006: "mac_greek", 10007: "mac_cyrillic",
                        10029: "mac_latin2", 10081: "mac_turkish"}.get(page, f"cp{page}")
                try:
                    b"".decode(code)
                except LookupError:
                    code = "cp1254"
            elif kind == 0x22:
                from_1904 = body[:1] == b"\1"
            elif kind == 0x85 and len(body) > 7:
                where, state, sort = struct.unpack_from("<IBB", body)
                names.append((where, bool(state & 3), sort, _short(body, 6, new, code, "<B")))
            elif kind == 0xFC:
                parts = [body]
            elif kind == 0x41E:
                formats[struct.unpack_from("<H", body)[0]] = _short(body, 2, new, code, "<H" if new else "<B")
            elif kind == 0xE0:
                styles.append(struct.unpack_from("<H", body, 2)[0])
            elif kind == 0x0A:
                break
    except struct.error:
        raise Old("dosya bozuk ya da yarım inmiş") from None
    dates = {i for i, f in enumerate(styles) if f in _DATES or f in formats and _is_date(formats[f])}

    def number(value: float, style: int):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        if style in dates:
            return _moment(value, from_1904)
        return int(value) if value == int(value) and abs(value) < 1e15 else round(value, 12) if abs(value) < 1e6 else value
    out = []
    for where, hidden, sort, name in names or [(0, False, 0, "Sayfa1")]:
        if sort:                                                       # a chart or macros on a sheet of their own
            continue
        rows: dict[int, dict[int, object]] = {}
        waits, deep = None, 0
        for at, kind, b in _records(book, where):
            try:
                if kind == 0x809:
                    deep += 1
                elif kind == 0x0A:
                    deep -= 1
                    if deep <= 0:
                        break
                elif deep > 1:                                         # a chart lying on the sheet
                    continue
                elif kind == 0xFD:
                    r, c, _x, n = struct.unpack_from("<HHHI", b)
                    rows.setdefault(r, {})[c] = words[n] if n < len(words) else ""
                elif kind == 0x203:
                    r, c, x, v = struct.unpack_from("<HHHd", b)
                    rows.setdefault(r, {})[c] = number(v, x)
                elif kind == 0x27E:
                    r, c, x, raw = struct.unpack_from("<HHHI", b)
                    rows.setdefault(r, {})[c] = number(_rk(raw), x)
                elif kind == 0xBD:
                    r, c = struct.unpack_from("<HH", b)
                    for k in range((len(b) - 6) // 6):
                        x, raw = struct.unpack_from("<HI", b, 4 + 6 * k)
                        rows.setdefault(r, {})[c + k] = number(_rk(raw), x)
                elif kind in (0x204, 0xD6):
                    r, c = struct.unpack_from("<HH", b)
                    rows.setdefault(r, {})[c] = _short(b, 6, new, code)
                elif kind == 0x205:
                    r, c, _x, v, wrong = struct.unpack_from("<HHHBB", b)
                    rows.setdefault(r, {})[c] = _ERRORS.get(v, "#?") if wrong else bool(v)
                elif kind in (0x06, 0x406, 0x206):
                    r, c, x = struct.unpack_from("<HHH", b)
                    if b[12:14] != b"\xff\xff":
                        rows.setdefault(r, {})[c] = number(struct.unpack_from("<d", b, 6)[0], x)
                    elif b[6] == 0:
                        waits = (r, c)
                    elif b[6] in (1, 2):
                        rows.setdefault(r, {})[c] = bool(b[8]) if b[6] == 1 else _ERRORS.get(b[8], "#?")
                elif kind == 0x207 and waits:
                    rows.setdefault(waits[0], {})[waits[1]] = _short(b, 0, new, code)
                    waits = None
            except (struct.error, IndexError, ValueError, OverflowError) as exc:
                _swallowed(exc)
        table, last = [], max(rows, default=-1)
        for r in range(min(last + 1, most)):
            line = rows.get(r, {})
            table.append([line.get(c) for c in range(min(255, max(line, default=-1)) + 1)])         # the format knows 256 columns
        out.append((name, hidden, table))
    return out


# ── PowerPoint ───────────────────────────────────────────────────────────────
def _atoms(data: bytes, at: int, end: int, deep: int = 0):
    while at + 8 <= end:
        ver, kind, size = struct.unpack_from("<HHI", data, at)
        stop = min(end, at + 8 + size)
        yield ver >> 4, kind, at + 8, stop, bool(ver & 0xF == 0xF), deep
        if ver & 0xF == 0xF and deep < 24:
            yield from _atoms(data, at + 8, stop, deep + 1)
        at = stop if stop > at else end


def _said(data: bytes, kind: int, a: int, b: int) -> str:
    text = data[a:b].decode("utf-16-le", "replace") if kind == 0x0FA0 else data[a:b].decode("latin-1")
    return re.sub("[\x00-\x08\x0e-\x1f]", "", text.replace("\x0b", "\n").replace("\r", "\n")).strip()


def slides(path) -> list[tuple[list[str], list[str]]]:
    got = _open(path)
    data, user = got.get("powerpoint document", b""), got.get("current user", b"")
    if len(data) < 8:
        raise Old("içinde PowerPoint sunusu yok")
    if user[12:16] == b"\xdf\xc4\xd1\xf3" or "encryptedsummary" in got:
        raise Locked()
    try:
        # where every part of the presentation lies now: the file keeps the old versions of a slide too
        offsets: dict[int, int] = {}
        edit = struct.unpack_from("<I", user, 16)[0] if len(user) >= 20 else 0
        doc_id, been = None, set()
        while edit and edit not in been and edit + 36 <= len(data):
            been.add(edit)
            _last, _ver, before, folder, doc = struct.unpack_from("<IIIII", data, edit + 8)
            doc_id = doc if doc_id is None else doc_id
            size = struct.unpack_from("<I", data, folder + 4)[0]
            at, end = folder + 8, min(len(data), folder + 8 + size)
            while at + 4 <= end:
                head = struct.unpack_from("<I", data, at)[0]
                for k in range(head >> 20):
                    if at + 8 + 4 * k <= end:
                        offsets.setdefault((head & 0xFFFFF) + k, struct.unpack_from("<I", data, at + 4 + 4 * k)[0])
                at += 4 + 4 * (head >> 20)
            edit = before
        start = offsets.get(doc_id)
        if start is None:                                              # no way to tell what is current: the first presentation in the stream
            start = next((a - 8 for _i, kind, a, _b, _c, deep in _atoms(data, 0, len(data)) if kind == 0x03E8 and not deep), None)
        if start is None:
            raise Old("dosya bozuk ya da yarım inmiş")
        order: dict[int, list] = {0: [], 2: []}
        end = min(len(data), start + 8 + struct.unpack_from("<I", data, start + 4)[0])
        for inst, kind, a, b, box, _deep in _atoms(data, start + 8, end):
            if kind == 0x0FF0 and box and inst in order:
                for _i, k, x, y, _box, _d in _atoms(data, a, b):
                    if k == 0x03F3:
                        ref, _f, _n, own = struct.unpack_from("<IIiI", data, x)
                        order[inst].append((ref, own, []))
                    elif k in (0x0FA0, 0x0FA8) and order[inst]:
                        order[inst][-1][2].append(_said(data, k, x, y))

        def words(ref: int, outline: list[str], top: int) -> tuple[list[str], int]:
            at, note_of = offsets.get(ref), 0
            texts: list[str] = []
            if at is None or at + 8 > len(data):
                return outline, 0
            stop = min(len(data), at + 8 + struct.unpack_from("<I", data, at + 4)[0])
            if struct.unpack_from("<H", data, at + 2)[0] != top:
                return outline, 0
            for _i, kind, a, b, _box, _d in _atoms(data, at + 8, stop):
                if kind == 0x03F1 and top == 0x03F0:
                    note_of = struct.unpack_from("<I", data, a)[0]
                elif kind == 0x0F9E:                                   # "the words of this box stand in the outline"
                    n = struct.unpack_from("<I", data, a)[0]
                    texts.append(outline[n] if n < len(outline) else "")
                elif kind in (0x0FA0, 0x0FA8):
                    texts.append(_said(data, kind, a, b))
            return texts + [t for t in outline if t and t not in texts], note_of
        notes: dict[int, list[str]] = {}
        for ref, _own, outline in order[2]:
            texts, of = words(ref, outline, 0x03F0)
            notes[of] = [t for t in texts if t.strip() and t.strip() != "*"]
        return [([t for t in words(ref, outline, 0x03EE)[0] if t.strip() and t.strip() != "*"], notes.get(own, [])) for ref, own, outline in order[0]]
    except struct.error:
        raise Old("dosya bozuk ya da yarım inmiş") from None
