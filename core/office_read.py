"""Everything written in an Office file, in the order it stands there. The file is told by what is in it, not by its name: a ".xls" from a
bank is often a web page, a ".doc" an RTF.

    parts(path)   -> [(place, text), …]                a heading's section, a sheet, a slide: what the user would look for
    sheets(path)  -> [(name, hidden, rows), …]         the tables of a spreadsheet, values as they are

Word: automatic numbers ("Madde 4", "2.1"), content controls, text boxes, footnotes, margin notes and headers, all of which the library's
own paragraph list leaves out; deleted text of tracked changes stays out. PowerPoint: tables, charts, SmartArt, notes. The formats of
97-2003 are read in core/ole_read.py, OpenDocument and RTF here. Nothing is opened in Office and nothing is written.
"""
from __future__ import annotations

import functools
import re
import zipfile
from pathlib import Path

from core.ole_read import MAGIC, Locked, Old
from core.swallowed import note as _swallowed

MOST_UNPACKED, MOST_IN_CELL, MOST_LETTERS = 400_000_000, 32_767, 20_000_000        # Excel itself holds 32 767 letters in a cell
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"


def _plainly(work):
    """Whatever a library says about a broken file, the user hears one sentence."""
    @functools.wraps(work)
    def told(*args, **kwargs):
        try:
            return work(*args, **kwargs)
        except (Old, FileNotFoundError, PermissionError, IsADirectoryError, ImportError):
            raise
        except (Exception, RecursionError) as exc:
            _swallowed(exc)
            raise Old("dosya bozuk ya da yarım inmiş") from None
    return told


@_plainly
def kind(path) -> str:
    """docx, pptx, xlsx, xlsb, odt, ods, odp, doc, xls, ppt, rtf, html, xml (a spreadsheet of 2003), text — or "" for something else."""
    path = Path(path)
    with open(path, "rb") as f:
        head = f.read(4096)
    if head[:8] == MAGIC:
        from core.ole_read import streams
        names = streams(path.read_bytes())
        if "encryptedpackage" in names:
            raise Locked()
        return "doc" if "worddocument" in names else "xls" if "workbook" in names or "book" in names else "ppt" if "powerpoint document" in names else ""
    if head[:2] == b"PK":
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > MOST_UNPACKED:
                raise Old("açılınca çok büyüyen dosya")
            names = set(z.namelist())
            if "mimetype" in names:
                said = z.read("mimetype")[:80]
                for word, short in ((b"text", "odt"), (b"spreadsheet", "ods"), (b"presentation", "odp")):
                    if b"opendocument." + word in said:
                        return short
        low = {n.lower().replace("\\", "/") for n in names}
        return ("docx" if any(n.startswith("word/") for n in low) else "xlsb" if "xl/workbook.bin" in low else "xlsx" if any(n.startswith("xl/") for n in low)
                else "pptx" if any(n.startswith("ppt/") for n in low) else "")
    bare = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    low = bare[:2048].lower()
    if bare[:5] == b"{\\rtf":
        return "rtf"
    if b"urn:schemas-microsoft-com:office:spreadsheet" in low and b"<workbook" in low:
        return "xml"
    if low[:1] == b"<" and re.search(rb"<(!doctype html|html|table|head|body|meta)\b", low):
        return "html"
    return "" if b"\0" in head and head[:2] not in (b"\xff\xfe", b"\xfe\xff") else "text"


# ── Word ─────────────────────────────────────────────────────────────────────
def _roman(n: int) -> str:
    out = ""
    for value, sign in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + sign, n - value
    return out


def _counted(n: int, how: str) -> str:
    if how == "decimalZero":
        return f"{n:02d}"
    if how in ("lowerLetter", "upperLetter") and n > 0:
        s = chr(97 + (n - 1) % 26) * ((n - 1) // 26 + 1)
        return s if how == "lowerLetter" else s.upper()
    if how in ("lowerRoman", "upperRoman") and 0 < n < 4000:
        return _roman(n) if how == "lowerRoman" else _roman(n).upper()
    return str(n)


class _Numbers:
    """The numbers Word draws before paragraphs; the file keeps only which list a paragraph belongs to."""

    def __init__(self, numbering, styles):
        self.levels: dict[str, dict[int, tuple]] = {}                   # abstract list: level → (start, how, text)
        self.lists: dict[str, tuple[str, dict]] = {}                    # list: (abstract list, levels of its own)
        self.of_style: dict[str, tuple] = {}
        self.at: dict[str, dict[int, int]] = {}
        self.begun: set = set()

        def level(el):
            get = lambda tag, other: next((x.get(W + "val") for x in el.findall(W + tag)), other)            # noqa: E731
            start = get("start", "1")
            return int(start) if re.fullmatch(r"-?\d+", start or "") else 1, get("numFmt", "decimal"), get("lvlText", "") or ""
        if numbering is not None:
            for a in numbering.iter(W + "abstractNum"):
                self.levels[a.get(W + "abstractNumId")] = {int(x.get(W + "ilvl")): level(x) for x in a.findall(W + "lvl")}
            for n in numbering.iter(W + "num"):
                ref = n.find(W + "abstractNumId")
                own = {}
                for o in n.findall(W + "lvlOverride"):
                    start, lvl = o.find(W + "startOverride"), o.find(W + "lvl")
                    own[int(o.get(W + "ilvl"))] = (int(start.get(W + "val")) if start is not None else None, level(lvl) if lvl is not None else None)
                if ref is not None:
                    self.lists[n.get(W + "numId")] = (ref.get(W + "val"), own)
        if styles is not None:
            based, own_num = {}, {}
            for s in styles.iter(W + "style"):
                key = s.get(W + "styleId")
                parent, num = s.find(W + "basedOn"), s.find(f"{W}pPr/{W}numPr")
                based[key] = parent.get(W + "val") if parent is not None else None
                if num is not None:
                    own_num[key] = self._ref(num)
            for key in based:
                k, been = key, set()
                got = [None, None]
                while k and k not in been:
                    been.add(k)
                    if k in own_num:
                        got = [g if g is not None else o for g, o in zip(got, own_num[k])]
                    k = based.get(k)
                self.of_style[key] = tuple(got)

    @staticmethod
    def _ref(num) -> tuple:
        n, lvl = num.find(W + "numId"), num.find(W + "ilvl")
        return n.get(W + "val") if n is not None else None, int(lvl.get(W + "val")) if lvl is not None else None

    def before(self, p) -> str:
        """What stands before this paragraph: "2.1", "a)", "•", or ""."""
        props = p.find(W + "pPr")
        if props is None:
            return ""
        num, style = props.find(W + "numPr"), props.find(W + "pStyle")
        lst, lvl = self._ref(num) if num is not None else (None, None)
        by_style = self.of_style.get(style.get(W + "val")) if style is not None else None
        lst = lst if lst is not None else (by_style or (None, None))[0]
        lvl = lvl if lvl is not None else ((by_style or (None, None))[1] or 0)
        if lst in (None, "0") or lst not in self.lists:
            return ""
        abstract, own = self.lists[lst]
        levels = {**self.levels.get(abstract, {}), **{k: v[1] for k, v in own.items() if v[1]}}
        if lvl not in levels:
            return ""
        counts = self.at.setdefault(abstract, {})
        if lst not in self.begun:                                      # a list that begins anew at a number of its own
            self.begun.add(lst)
            for k, (start, _l) in own.items():
                if start is not None:
                    counts[k] = start - 1
        counts[lvl] = counts.get(lvl, levels[lvl][0] - 1) + 1
        for k in [k for k in counts if k > lvl]:
            del counts[k]
        _start, how, shape = levels[lvl]
        if how == "bullet":
            return "•"
        if how == "none":
            return ""
        return re.sub(r"%(\d)", lambda m: _counted(counts.get(int(m[1]) - 1, levels.get(int(m[1]) - 1, (1,))[0]), levels.get(int(m[1]) - 1, (1, "decimal"))[1]), shape).strip()


_SKIP = {W + t for t in ("del", "moveFrom", "instrText", "delText", "pPr", "rPr", "sectPr", "fldData", "tblPr", "tblGrid", "trPr", "tcPr", "proofErr", "sdtPr")}


class _Word:
    def __init__(self, numbers: _Numbers | None = None):
        self.numbers, self.on, self.said = numbers, set(), {}          # margin notes that are open now; {note: the words it lies on}

    def _runs(self, el, boxes: list, out: list) -> None:
        for x in el:
            tag = x.tag
            if tag in _SKIP or not isinstance(tag, str):
                continue
            if tag in (W + "t", M + "t"):
                out.append(x.text or "")
                for n in self.on:
                    self.said[n] = self.said.get(n, "") + (x.text or "")
            elif tag == W + "tab":
                out.append("\t")
            elif tag in (W + "br", W + "cr"):
                out.append("\n")
            elif tag == W + "noBreakHyphen":
                out.append("-")
            elif tag == W + "commentRangeStart":
                self.on.add(x.get(W + "id"))
            elif tag == W + "commentRangeEnd":
                self.on.discard(x.get(W + "id"))
            elif tag == W + "txbxContent":
                boxes += [t for _s, t in self.blocks(x)]
            elif tag == MC + "AlternateContent":                       # the same thing twice, for new and for old programs
                first = x.find(MC + "Choice")
                self._runs(first if first is not None else x, boxes, out)
            elif tag == W + "p" or tag == W + "tbl":
                out.append(" ".join(t for _s, t in self.blocks([x])))
            else:
                self._runs(x, boxes, out)

    def blocks(self, body) -> list[tuple[str, str]]:
        """[(style, text)]: a paragraph, or a whole table as lines "a | b" with style "table"."""
        out: list[tuple[str, str]] = []
        for x in body:
            if x.tag == W + "p":
                boxes: list[str] = []
                bits: list[str] = []
                self._runs(x, boxes, bits)
                text = "".join(bits)
                style = x.find(f"{W}pPr/{W}pStyle")
                if text.strip() and self.numbers:
                    sign = self.numbers.before(x)
                    text = f"{sign} {text}" if sign else text
                out.append((style.get(W + "val") if style is not None else "", text))
                out += [("", t) for t in boxes if t.strip()]
            elif x.tag == W + "tbl":
                lines = []
                for row in self._inside(x, W + "tr"):
                    cells = []
                    for cell in self._inside(row, W + "tc"):
                        goes_on = cell.find(f"{W}tcPr/{W}vMerge")
                        text = " ".join(" ".join(t.replace("\n", " ") for _s, t in self.blocks(cell)).split())
                        cells.append("" if goes_on is not None and goes_on.get(W + "val") != "restart" and not text else text)
                    if any(cells):
                        lines.append(" | ".join(cells))
                out.append(("table", "\n".join(lines)))
            elif x.tag not in _SKIP and isinstance(x.tag, str):         # a content control, a tracked insertion, a custom frame
                out += self.blocks(x)
        return out

    def _inside(self, el, tag: str):
        """Rows of a table, cells of a row: also those in a content control, not those of a table in the table."""
        for x in el:
            if x.tag == tag:
                yield x
            elif x.tag in (W + "sdt", W + "sdtContent", W + "ins", W + "customXml", W + "smartTag"):
                yield from self._inside(x, tag)


def _word(path) -> list[tuple[str, str]]:
    from lxml import etree
    out: list[tuple[str, str]] = []
    safe = etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=True)
    with zipfile.ZipFile(path) as z:
        names = {n.lower().replace("\\", "/").lstrip("/"): n for n in z.namelist()}

        def xml(name: str):
            """A part of the file; a "strict" one calls the same things by other addresses."""
            if name not in names:
                return None
            data = z.read(names[name])
            for strict, usual in ((b"http://purl.oclc.org/ooxml/wordprocessingml/main", W), (b"http://purl.oclc.org/ooxml/drawingml/main", A), (b"http://purl.oclc.org/ooxml/officeDocument/math", M)):
                data = data.replace(strict, usual.strip("{}").encode())
            return etree.fromstring(data, safe)
        main = next((n for n in ("word/document.xml", "word/document2.xml", "word/document1.xml") if n in names), None) or next((n for n in names if n.startswith("word/document") and n.endswith(".xml")), "")
        doc = xml(main)
        body = [x for b in doc.findall(W + "body") for x in b] if doc is not None else None
        if body is None:
            raise Old("içinde Word belgesi yok")
        styles = xml("word/styles.xml")
        titles = {}
        for s in styles.iter(W + "style") if styles is not None else ():
            name = s.find(W + "name")
            titles[s.get(W + "styleId")] = str(name.get(W + "val") if name is not None else "").lower()
        reader = _Word(_Numbers(xml("word/numbering.xml"), styles))
        edges = []
        for n in sorted(names):
            if re.fullmatch(r"word/(header|footer)\d*\.xml", n):
                root = xml(n)
                text = " ".join(" ".join(t for _s, t in _Word().blocks(root)).split()) if root is not None else ""
                if len(re.sub(r"[\W\d_]+", "", text)) > 2 and text not in edges:        # a page number is no news
                    edges.append(text)
        head, part = "başlangıç", []
        for style, text in reader.blocks(body):
            name = titles.get(style, style.lower())
            if text.strip() and name.startswith(("heading", "başlık", "title", "konu başlığı")):
                out.append((f"bölüm: {head}", "\n".join(part)))
                head, part = " ".join(text.split())[:80], []
            part.append(text)
        out.append((f"bölüm: {head}", "\n".join(part)))
        for file, item, title in (("word/footnotes.xml", "footnote", "dipnotlar"), ("word/endnotes.xml", "endnote", "son notlar")):
            root = xml(file)
            notes = [" ".join(" ".join(t for _s, t in _Word().blocks(n)).split()) for n in root.findall(W + item) if n.get(W + "type") in (None, "normal")] if root is not None else []
            if any(notes):
                out.append((title, "\n".join(f"{i}. {t}" for i, t in enumerate(notes, 1) if t)))
        root = xml("word/comments.xml")
        notes = []
        for n in root.findall(W + "comment") if root is not None else ():
            text, on = " ".join(" ".join(t for _s, t in _Word().blocks(n)).split()), " ".join(reader.said.get(n.get(W + "id"), "").split())[:120]
            if text:
                notes.append((f"{n.get(W + 'author') or '?'}" + (f", “{on}” için" if on else "")) + f": {text}")
        if notes:
            out.append(("yorumlar", "\n".join(notes)))
        if edges:
            out.append(("üst ve alt bilgi", "\n".join(edges)))
    return out


# ── PowerPoint ───────────────────────────────────────────────────────────────
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
D = "{http://schemas.openxmlformats.org/drawingml/2006/diagram}"


def _drawn_text(body) -> str:
    """The paragraphs of a box on a slide, with the numbers PowerPoint draws before them."""
    lines, counts = [], {}
    for p in body.iter(A + "p"):
        text = "".join("\n" if x.tag == A + "br" else x.text or "" for x in p.iter(A + "t", A + "br"))
        props = p.find(A + "pPr")
        level = int(props.get("lvl") or 0) if props is not None else 0
        auto = props.find(A + "buAutoNum") if props is not None else None
        if not text.strip():
            continue
        counts = {k: v for k, v in counts.items() if k < level or k == level and auto is not None}
        if auto is not None:
            counts[level] = counts.get(level, int(auto.get("startAt") or 1) - 1) + 1
            shape = auto.get("type") or ""
            how = next((h for key, h in (("alphaLc", "lowerLetter"), ("alphaUc", "upperLetter"), ("romanLc", "lowerRoman"), ("romanUc", "upperRoman")) if shape.startswith(key)), "decimal")
            text = _counted(counts[level], how) + (")" if "Paren" in shape else ".") + " " + text
        lines.append(text)
    return "\n".join(lines)


def _chart(root) -> str:
    """A chart as its figures: what the picture was drawn from."""
    first = lambda el, path: " ".join(t.text or "" for x in el.findall(path) for t in x.iter(C + "v", A + "t")).strip()            # noqa: E731
    lines = [f"Grafik: {first(root, f'{C}chart/{C}title')}".rstrip(": ")]
    for n, s in enumerate(root.iter(C + "ser"), 1):
        names, values = ({int(p.get("idx") or 0): first(p, ".") for tag in tags for x in s.findall(C + tag) for p in x.iter(C + "pt")} for tags in (("cat", "xVal"), ("val", "yVal")))
        said = []
        for i, v in sorted(values.items()):
            try:
                v = f"{float(v):.6g}"
            except ValueError:
                pass                                                   # "#N/A" stays as it is
            said.append(f"{names.get(i, i + 1)} {v}")
        lines.append(f"{first(s, C + 'tx') or f'Seri {n}'}: " + ", ".join(said[:200]))
    return "\n".join(lines)


def _slides(path) -> list[tuple[str, str]]:
    from lxml import etree
    from pptx import Presentation

    def xml(blob):
        return etree.fromstring(blob, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))

    def frame(x, part):
        table, chart, diagram = next(x.iter(A + "tbl"), None), next(x.iter(C + "chart"), None), next(x.iter(D + "relIds"), None)
        if table is not None:
            lines = []
            for row in table.findall(A + "tr"):
                cells = [" ".join(_drawn_text(c).split()) for c in row.findall(A + "tc") if c.get("hMerge") not in ("1", "true")]
                if any(cells):
                    lines.append(" | ".join(cells))
            yield "\n".join(lines)
        elif chart is not None:
            yield _chart(xml(part.related_part(chart.get(R + "id")).blob))
        elif diagram is not None:                                      # SmartArt keeps its words in a file of their own
            yield "\n".join(s for s in ("".join(t.text or "" for t in p.iter(A + "t")).strip() for p in xml(part.related_part(diagram.get(R + "dm")).blob).iter(A + "p")) if s)

    def of(tree, part):
        for x in tree:
            try:
                if x.tag == P + "sp":
                    body = x.find(P + "txBody")
                    if body is not None:
                        yield _drawn_text(body)
                elif x.tag == P + "grpSp":
                    yield from of(x, part)
                elif x.tag == P + "graphicFrame":
                    yield from frame(x, part)
                elif x.tag == MC + "AlternateContent":                 # the same thing twice, for new and for old programs
                    said = [t for way in x for t in of(way, part) if t.strip()] if len(x) < 2 else []
                    for way in x if len(x) > 1 else ():
                        said = [t for t in of(way, part) if t.strip()]
                        if said:
                            break
                    yield from said
            except Exception as exc:                                   # one odd shape does not take the slide with it
                _swallowed(exc)
    out = []
    for i, slide in enumerate(Presentation(str(path)).slides, 1):
        lines = list(of(slide.shapes._spTree, slide.part))
        if slide.has_notes_slide:
            note = []
            for x in slide.notes_slide.shapes._spTree.iter(P + "sp"):
                ph = x.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
                if x.find(P + "txBody") is not None and (ph is None or ph.get("type") not in ("sldNum", "dt", "ftr", "hdr", "sldImg")):
                    note.append(_drawn_text(x.find(P + "txBody")))
            if any(n.strip() for n in note):
                lines.append(f"(Konuşmacı notu: {chr(10).join(n for n in note if n.strip())})")
        out.append((f"slayt {i}" + (" (gizli)" if slide._element.get("show") == "0" else ""), "\n".join(s for s in lines if s.strip())))
    return out


# ── OpenDocument, RTF, web pages ─────────────────────────────────────────────
_ODF = {"o": "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}", "t": "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}",
        "b": "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}", "d": "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}",
        "p": "{urn:oasis:names:tc:opendocument:xmlns:presentation:1.0}"}

_STYLE = "{urn:oasis:names:tc:opendocument:xmlns:style:1.0}"


def _odf(path):
    from lxml import etree
    with zipfile.ZipFile(path) as z:
        if b"encryption-data" in (z.read("META-INF/manifest.xml") if "META-INF/manifest.xml" in z.namelist() else b""):
            raise Locked()
        root = etree.fromstring(z.read("content.xml"), etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))
    return root.find(f"{_ODF['o']}body")[0]


def _odf_text(el, notes: list | None = None) -> str:
    """The words of a paragraph; what is noted at the foot or in the margin goes to `notes`."""
    t, out = _ODF["t"], [el.text or ""]
    for x in el:
        if x.tag in (t + "note", _ODF["o"] + "annotation"):
            if notes is not None:
                said = " ".join(" ".join(_odf_text(p) for p in x.iter(t + "p")).split())
                if said:
                    notes.append(("yorum" if x.tag != t + "note" else "dipnot", said))
        elif x.tag == t + "tracked-changes":
            pass
        elif x.tag == t + "s":
            out.append(" " * min(200, int(x.get(t + "c") or 1)))
        elif x.tag == t + "tab":
            out.append("\t")
        elif x.tag == t + "line-break":
            out.append("\n")
        elif isinstance(x.tag, str):
            out.append(_odf_text(x, notes))
        out.append(x.tail or "")
    return "".join(out)


def _odf_rows(table) -> list[list]:
    from datetime import date, datetime
    b, o, rows = _ODF["b"], _ODF["o"], []
    for row in table.iter(b + "table-row"):
        cells: list = []
        for c in row:
            if c.tag not in (b + "table-cell", b + "covered-table-cell"):
                continue
            sort, value = c.get(o + "value-type"), None
            text = "\n".join(_odf_text(p) for p in c.findall(_ODF["t"] + "p"))
            try:
                if sort in ("float", "currency", "percentage"):
                    value = float(c.get(o + "value"))
                    value = int(value) if value.is_integer() and abs(value) < 1e15 else value
                elif sort == "date":
                    said = c.get(o + "date-value")
                    value = date.fromisoformat(said) if len(said) == 10 else datetime.fromisoformat(said[:19])
                elif sort == "boolean":
                    value = c.get(o + "boolean-value") == "true"
                else:
                    value = text or None
            except (TypeError, ValueError):
                value = text or None
            n = int(c.get(b + "number-columns-repeated") or 1)
            cells += [value] * (n if value is not None else min(n, 1024))
            if len(cells) > 16384:
                break
        while cells and cells[-1] is None:
            cells.pop()
        n = int(row.get(b + "number-rows-repeated") or 1)
        rows += [list(cells) for _ in range(min(n, 200_000 - len(rows)) if cells else min(n, 1000))]
        if len(rows) >= 200_000:
            break
    while rows and not rows[-1]:
        rows.pop()
    return rows


def _odf_parts(path, sort: str) -> list[tuple[str, str]]:
    t, b = _ODF["t"], _ODF["b"]
    body, notes = _odf(path), []

    def lines(el) -> list[tuple[bool, str]]:
        out = []
        for x in el:
            if x.tag in (t + "h", t + "p"):
                out.append((x.tag == t + "h", _odf_text(x, notes)))
            elif x.tag == b + "table":
                out.append((False, "\n".join(_line(r) for r in _odf_rows(x))))
            elif x.tag != t + "tracked-changes" and isinstance(x.tag, str):
                out += lines(x)
        return out
    if sort == "odp":
        out = []
        for i, page in enumerate(body.iter(_ODF["d"] + "page"), 1):
            notes = page.find(_ODF["p"] + "notes")
            said = "\n".join(s for _h, s in lines([x for x in page if x is not notes]) if s.strip())
            note = " ".join(s for _h, s in lines(notes) if s.strip()) if notes is not None else ""
            out.append((f"slayt {i}", said + (f"\n(Konuşmacı notu: {note})" if note else "")))
        return out
    out, head, part = [], "başlangıç", []
    for is_head, text in lines(body):
        if is_head and text.strip():
            out.append((f"bölüm: {head}", "\n".join(part)))
            head, part = " ".join(text.split())[:80], []
        part.append(text)
    out.append((f"bölüm: {head}", "\n".join(part)))
    return out + [(name, "\n".join(s for k, s in notes if k == sort)) for sort, name in (("dipnot", "dipnotlar"), ("yorum", "yorumlar")) if any(k == sort for k, _s in notes)]


_RTF = re.compile(rb"\\'([0-9a-fA-F]{2})|\\([a-zA-Z]+)(-?\d+)? ?|\\([^a-zA-Z])|([{}])|[\r\n]+|([^\\{}\r\n]+)")
_RTF_AWAY = {b"fonttbl", b"colortbl", b"stylesheet", b"info", b"pict", b"object", b"themedata", b"colorschememapping", b"listtable", b"listoverridetable", b"rsidtbl", b"generator",
             b"latentstyles", b"datastore", b"xmlnstbl", b"filetbl", b"revtbl", b"fldinst", b"header", b"footer", b"headerl", b"headerr", b"headerf", b"footerl", b"footerr", b"footerf",
             b"bkmkstart", b"bkmkend", b"mmathPr", b"wgrffmtfilter", b"nonshppict"}


def rtf(data: bytes) -> str:
    """The text of an RTF, tables as "a | b"."""
    pages = {0: "", 162: "cp1254", 161: "cp1253", 204: "cp1251", 238: "cp1250", 178: "cp1256", 177: "cp1255", 128: "cp932", 134: "cp936", 129: "cp949", 136: "cp950"}
    m = re.search(rb"\\ansicpg(\d+)", data[:4000])
    main = f"cp{int(m[1])}" if m and int(m[1]) else "cp1254"
    fonts = {int(f): pages.get(int(c), "") for f, c in re.findall(rb"\\f(\d+)[^{};]{0,60}?\\fcharset(\d+)", data[:400_000])}
    try:
        b"".decode(main)
    except LookupError:
        main = "cp1254"
    out: list[str] = []
    stack: list[tuple] = []
    away, skip, code, fresh, held = False, 1, main, False, b""
    left = 0                                                           # letters after \u that only an old reader wants

    def say():
        nonlocal held
        if held:
            out.append(held.decode(code, "replace"))
            held = b""
    for hexed, word, number, sign, brace, plain in _RTF.findall(data):
        if hexed:
            if left:
                left -= 1
            elif not away:
                held += bytes([int(hexed, 16)])
            continue
        if plain:
            if left:
                plain, left = plain[left:], max(0, left - len(plain))
            if not away:
                held += plain
            continue
        if not (word or sign or brace):
            continue
        say()
        if brace == b"{":
            stack.append((away, skip, code, ""))
            fresh = True
            continue
        if brace == b"}":
            if stack:
                away, skip, code, end = stack.pop()
                out.append(end)
            left = 0
            continue
        if sign:
            if sign == b"*" and fresh:
                away = True
            elif not away:
                out.append({b"~": " ", b"_": "-", b"-": "", b"\n": "\n", b"\r": "\n"}.get(sign, sign.decode("latin-1") if sign in b"\\{}" else ""))
            continue
        fresh = False
        if word in _RTF_AWAY:
            away = True
        elif word == b"uc":
            skip = int(number or 1)
        elif word == b"f":
            code = fonts.get(int(number or 0)) or main
        elif word in (b"footnote", b"annotation") and stack:          # said where it is hung, in brackets
            away = False
            out.append(" (dipnot: " if word == b"footnote" else " (yorum: ")
            stack[-1] = (*stack[-1][:3], ")")
        elif word == b"shptxt":                                        # a text box lies in a part an old reader skips
            away = False
            out.append("\n")
        elif away:
            continue
        elif word == b"u" and number:
            out.append(chr(int(number) & 0xFFFF))
            left = skip
        elif word in (b"par", b"line", b"sect", b"page"):
            out.append("\n")
        elif word == b"tab":
            out.append("\t")
        elif word in (b"cell", b"nestcell"):
            out.append(" | ")
        elif word in (b"row", b"nestrow"):
            out.append("\n")
        else:
            out.append({b"emdash": "—", b"endash": "–", b"bullet": "•", b"lquote": "‘", b"rquote": "’", b"ldblquote": "“", b"rdblquote": "”"}.get(word, ""))
    say()
    text = "".join(out).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore").replace("\x00", "")
    text = re.sub(r"\((dipnot|yorum): \s*(.*?)\s*\)", lambda m: f"({m[1]}: {' '.join(m[2].split())})", text, flags=re.S)
    return "\n".join(line.lstrip(" ").rstrip(" |") for line in text.split("\n")).strip()


def _page(data: bytes):
    from bs4 import BeautifulSoup

    from core.page_text import letters
    soup = BeautifulSoup(letters(data), "lxml")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return soup


def _page_rows(soup) -> list[list[list]]:
    from core.table import _value
    out = []
    for table in soup.find_all("table"):
        if table.find("table"):                                        # a page laid out with tables: the inner ones are the real ones
            continue
        rows, held = [], {}
        for r, tr in enumerate(table.find_all("tr")):
            row: list = []
            for cell in tr.find_all(["td", "th"]):
                while (r, len(row)) in held:
                    row.append(None)
                text = " ".join(cell.get_text(" ").split())
                wide, high = (min(200, max(1, int(cell.get(k)))) if str(cell.get(k) or "").isdigit() else 1 for k in ("colspan", "rowspan"))
                for dr in range(1, high):
                    for dc in range(wide):
                        held[(r + dr, len(row) + dc)] = True
                row += [_value(text) if text else None] + [None] * (wide - 1)
            if any(v is not None for v in row):
                rows.append(row)
        if rows:
            out.append(rows)
    return out


def _xml_sheets(path) -> list[tuple[str, bool, list[list]]]:
    """A workbook saved as "XML Spreadsheet 2003"."""
    from lxml import etree
    s, out = "{urn:schemas-microsoft-com:office:spreadsheet}", []
    root = etree.fromstring(Path(path).read_bytes().lstrip(), etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=True))
    for ws in root.iter(s + "Worksheet"):
        rows: list[list] = []
        for row in ws.iter(s + "Row"):
            at = int(row.get(s + "Index") or len(rows) + 1)
            rows += [[] for _ in range(min(200_000, at - 1) - len(rows))]
            cells: list = []
            for c in row.findall(s + "Cell"):
                k = int(c.get(s + "Index") or len(cells) + 1)
                cells += [None] * (min(16384, k - 1) - len(cells))
                data = c.find(s + "Data")
                text = "".join(data.itertext()) if data is not None else ""
                if data is not None and data.get(s + "Type") == "Number":
                    n = float(text)
                    cells.append(int(n) if n.is_integer() else n)
                elif data is not None and data.get(s + "Type") == "DateTime":
                    from datetime import datetime
                    when = datetime.fromisoformat(text[:19])
                    cells.append(when if when.time() != datetime.min.time() else when.date())
                else:
                    cells.append(text or None)
                cells += [None] * min(16384, int(c.get(s + "MergeAcross") or 0))
            rows.append(cells)
        out.append((ws.get(s + "Name") or f"Sayfa{len(out) + 1}", False, rows))
    return out


# ── spreadsheets ─────────────────────────────────────────────────────────────
def _line(row) -> str:
    from datetime import datetime

    def said(v) -> str:
        if v is None:
            return ""
        if isinstance(v, float):
            return f"{v:.10g}"
        if isinstance(v, datetime) and not (v.hour or v.minute or v.second):
            return str(v.date())
        return " ".join(str(v).split())
    cells = [said(v) for v in row]
    while cells and not cells[-1]:
        cells.pop()
    return " | ".join(cells)


S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _column(ref: str) -> int:
    n = 0
    for c in ref:
        if not c.isalpha():
            break
        n = 26 * n + ord(c.upper()) - 64
    return n


def _xlsx(path, most: int) -> list[tuple[str, bool, list[list], dict]]:
    """[(sheet, hidden, rows, {(row, column) from 0: (formula, is it a date?)} of cells whose result is not in the file)]. Read straight from the file: a workbook
    openpyxl refuses for a colour or a style it does not know is still a table of values."""
    from lxml import etree

    from core.ole_read import _DATES, _ERRORS, _is_date, _moment

    def bare(tag) -> str:                                              # "strict" files use other names for the same words
        return tag.rpartition("}")[2] if isinstance(tag, str) else ""

    def said(el) -> str:
        """The text of a string: of a rich one every piece, without the reading aid of Japanese."""
        text = "".join(t.text or "" for t in el.iter() if bare(t.tag) == "t" and bare(t.getparent().tag) != "rPh")
        return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m[1], 16)), text[:MOST_IN_CELL])
    with zipfile.ZipFile(path) as z:
        names = {n.replace("\\", "/").lstrip("/").lower(): n for n in z.namelist()}

        def xml(name: str):
            name = name.lower()
            return etree.fromstring(z.read(names[name]), etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=True)) if name in names else None

        def walk(name: str, tag: str):
            with z.open(names[name.lower()]) as f:
                for _event, el in etree.iterparse(f, tag=("{*}" + tag, tag), resolve_entities=False, no_network=True, huge_tree=True, recover=True):
                    yield el
                    el.clear()
                    while el.getprevious() is not None:
                        del el.getparent()[0]
        book = xml("xl/workbook.xml")
        if book is None:
            raise Old("içinde Excel tablosu yok")
        links = {r.get("Id"): r.get("Target") or "" for r in (xml("xl/_rels/workbook.xml.rels") if "xl/_rels/workbook.xml.rels" in names else ())}
        from_1904 = any(x.get("date1904") in ("1", "true") for x in book.iter() if bare(x.tag) == "workbookPr")
        words = [said(el) for el in walk("xl/sharedStrings.xml", "si")] if "xl/sharedstrings.xml" in names else []
        dates, styles = set(), xml("xl/styles.xml")
        if styles is not None:
            made = {x.get("numFmtId"): x.get("formatCode") or "" for x in styles.iter() if bare(x.tag) == "numFmt"}
            cells = next((x for x in styles if bare(x.tag) == "cellXfs"), ())
            for i, x in enumerate(cells):
                how = x.get("numFmtId") or "0"
                if how in made and _is_date(made[how]) or how not in made and how.isdigit() and int(how) in _DATES:
                    dates.add(str(i))
        out = []
        for ws in (x for x in book.iter() if bare(x.tag) == "sheet"):
            target = links.get(next((v for k, v in ws.items() if bare(k) == "id"), None), "")
            where = target.lstrip("/") if target.startswith(("/", "xl/")) else "xl/" + target
            if where.lower() not in names or "worksheet" not in where.lower() and "sheet" not in where.lower() or "chartsheet" in where.lower():
                continue
            rows: list[list] = []
            waits: dict[tuple[int, int], object] = {}
            shared: dict[str, tuple[str, str]] = {}
            for el in walk(where, "row"):
                r = max(1, int(el.get("r") or len(rows) + 1)) if (el.get("r") or "1").isdigit() else len(rows) + 1
                if r > most:
                    break
                rows += [[] for _ in range(r - 1 - len(rows))]
                line: list = []
                for c in el:
                    if bare(c.tag) != "c":
                        continue
                    k = _column(c.get("r") or "") or len(line) + 1
                    if k > 16384:
                        continue
                    line += [None] * (k - 1 - len(line))
                    sort, value, formula = c.get("t") or "n", None, None
                    for x in c:
                        if bare(x.tag) == "v":
                            value = x.text
                        elif bare(x.tag) == "f":
                            formula, one = x.text or "", x.get("si") if x.get("t") == "shared" else None
                            if one is not None and formula:
                                shared[one] = (formula, c.get("r") or "A1")
                            elif one in shared:                        # "as in that cell, moved here"
                                formula = shared[one]
                        elif bare(x.tag) == "is":
                            value = said(x)
                    if value is None or value == "" and sort not in ("str", "inlineStr"):
                        got = None
                        if formula:
                            waits[(r - 1, k - 1)] = (formula, c.get("s") in dates)
                    elif sort == "s":
                        got = words[int(value)] if value.strip().isdigit() and int(value) < len(words) else None
                    elif sort == "b":
                        got = value.strip() in ("1", "true")
                    elif sort in ("str", "inlineStr"):
                        got = re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m[1], 16)), value) or (None if formula is None else "")
                    elif sort == "e":
                        got = value if value.startswith("#") else _ERRORS.get(value, "#?")
                    elif sort == "d":
                        from datetime import datetime
                        got = datetime.fromisoformat(value.strip().rstrip("Z"))
                        got = got if got.time() != datetime.min.time() else got.date()
                    else:
                        try:
                            n = float(value)
                            got = None if n != n else _moment(n, from_1904) if c.get("s") in dates else int(n) if n.is_integer() and abs(n) < 1e15 else n
                        except ValueError:
                            got = value
                    if k <= len(line):                                 # the same cell written twice: the later one counts
                        line[k - 1] = got
                    else:
                        line.append(got)
                if len(rows) >= r:
                    rows[r - 1] = line
                else:
                    rows.append(line)
            while rows and not any(v not in (None, "") for v in rows[-1]) and not any(at[0] == len(rows) - 1 for at in waits):
                rows.pop()
            out.append((ws.get("name") or f"Sayfa{len(out) + 1}", ws.get("state") in ("hidden", "veryHidden"), rows, waits))
    return out


@_plainly
def sheets(path, most: int = 200_000) -> list[tuple[str, bool, list[list]]]:
    sort = kind(path)
    if sort == "xls":
        from core.ole_read import excel
        return excel(path, most)
    if sort == "ods":
        body = _odf(path)
        unseen = {s.get(_STYLE + "name") for s in body.getroottree().iter(_STYLE + "style") if any(p.get(_ODF["b"] + "display") == "false" for p in s.iter(_STYLE + "table-properties"))}
        return [(t.get(_ODF["b"] + "name") or f"Sayfa{i}", t.get(_ODF["b"] + "style-name") in unseen, _odf_rows(t)) for i, t in enumerate(body.findall(_ODF["b"] + "table"), 1)]
    if sort == "xml":
        return _xml_sheets(path)
    if sort == "html":
        return [(f"Tablo {i}", False, rows) for i, rows in enumerate(_page_rows(_page(Path(path).read_bytes())), 1)]
    if sort == "xlsb":
        raise Old("ikili Excel biçiminde (.xlsb); Excel'de .xlsx olarak kaydedersen okurum")
    if sort != "xlsx":
        raise Old("içinde Excel tablosu yok")
    book = _xlsx(path, most)
    waits = {(name, *at): f for name, _hidden, _rows, waiting in book for at, f in waiting.items()}
    if waits:                                                          # written by a program, never opened in Excel: the results are worked out here
        from openpyxl.formula.translate import Translator
        from openpyxl.utils import get_column_letter

        from core.formula import work
        from core.ole_read import _moment
        texts = {}
        for (name, r, c), (said, _is_day) in waits.items():
            try:
                texts[(name, r, c)] = said if isinstance(said, str) else Translator("=" + said[0], origin=said[1]).translate_formula(f"{get_column_letter(c + 1)}{r + 1}")
            except Exception as exc:
                _swallowed(exc)
        tables = {name: rows for name, _hidden, rows, _waiting in book}
        results = work(tables, texts)
        for (name, r, c), (_said, is_day) in waits.items():
            rows, value = tables[name], results.get((name, r, c), "=" + texts.get((name, r, c), "?").removeprefix("="))
            rows += [[] for _ in range(r + 1 - len(rows))]
            rows[r] += [None] * (c + 1 - len(rows[r]))
            rows[r][c] = _moment(value, False) if is_day and isinstance(value, (int, float)) and not isinstance(value, bool) else value
    return [(name, hidden, rows) for name, hidden, rows, _waiting in book]


def text(path) -> str:
    """Everything as one text, each sheet, slide and set of notes under its name."""
    return "\n".join(t if place == "metin" or place.startswith("bölüm: ") else f"\n[{place}]\n{t}" for place, t in parts(path) if t.strip())


@_plainly
def parts(path) -> list[tuple[str, str]]:
    """The file as [(place, text)]; raises Old with a sentence for the user when it cannot be read."""
    sort = kind(path)
    if sort == "docx":
        return _word(path)
    if sort == "pptx":
        return _slides(path)
    if sort == "doc":
        from core.ole_read import word
        return [("metin", "\n".join(word(path)))]
    if sort == "ppt":
        from core.ole_read import slides
        return [(f"slayt {i}", "\n".join([*said, *([f"(Konuşmacı notu: {' '.join(notes)})"] if notes else [])])) for i, (said, notes) in enumerate(slides(path), 1)]
    if sort in ("odt", "odp"):
        return _odf_parts(path, sort)
    if sort == "rtf":
        return [("metin", rtf(Path(path).read_bytes()))]
    if sort in ("xlsx", "xls", "ods", "xml", "xlsb") or sort == "html" and Path(path).suffix.lower() in (".xls", ".xlsx"):
        out, room = [], MOST_LETTERS
        for name, hidden, rows in sheets(path):
            lines = []
            for row in rows:
                line = _line(row)
                room -= len(line)
                if room < 0:
                    lines.append("(devamı okunmadı: dosya çok büyük)")
                    break
                if line:
                    lines.append(line)
            out.append((f"sayfa: {name}" + (" (gizli)" if hidden else ""), "\n".join(lines)))
            if room < 0:
                break
        return out
    if sort == "html":
        from core import page_text
        return [("metin", page_text.whole(Path(path).read_bytes()))]
    if sort == "text":
        from core.table import decode
        return [("metin", decode(Path(path).read_bytes()))]
    raise Old("okuyabildiğim bir biçimde değil")
