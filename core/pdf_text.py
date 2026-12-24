"""The words of a PDF in the order a person reads them, and its tables as tables.

    pages(path)   -> [text of page 1, …]        one column after the other, words whole, a word cut at a line's end made whole;
                                                what somebody filled in on a form and wrote beside the page stands under it
    tables(path)  -> [Table(page, box, rows)]   ruled ones by their lines, others by their columns of words

The reader is PDFium, the one in Chrome; it comes with pdfplumber. The one used before put the words of a scientific paper together without
spaces and read its two columns as one, line by line. Measured on 92 odd files of the pdf.js project: 88 of 100 words in place
of 71, 77 of 100 in their right order in place of 62, in a twelfth of the time. PDFium answers one caller at a time, hence the lock.
"""
from __future__ import annotations

import io
import logging
import re
import threading
import time
from typing import NamedTuple

from core.swallowed import note as _swallowed

_LOCK = threading.Lock()
MOST_TABLE_PAGES, MOST_SECONDS = 80, 60


class Locked(ValueError):
    """The file asks for a password."""


class Table(NamedTuple):
    page: int                          # from 1
    box: tuple                         # left, top, right, bottom in points from the page's top left corner
    rows: list                         # [[text, …], …], every row as long as the longest


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?:\ufffe|\u00ad|\x02)\n?", "", text)              # a word cut at the end of a line
    text = re.sub(r"\n(?=[,;:)\]](?:\s|$))", "", text)                 # a comma after a raised sign is not a line of its own
    return "\n".join(line.rstrip(" \t") for line in text.replace("\x00", "").split("\n"))


def _open(path):
    import pypdfium2
    logging.getLogger("pypdfium2").setLevel(logging.ERROR)             # "built without XFA" at every tax form
    try:
        return pypdfium2.PdfDocument(str(path))
    except pypdfium2.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise Locked("parolalı PDF") from None
        raise


def anew(path) -> io.BytesIO:
    """The file written again from the start, for a reader that stumbles over a broken corner of it."""
    out = io.BytesIO()
    with _LOCK:
        book = _open(path)
        try:
            book.save(out)
        finally:
            book.close()
    out.seek(0)
    return out


def _plumbed(path):
    """pdfplumber's book; from a fresh copy where the file as it is does not open."""
    import pdfplumber
    try:
        book = pdfplumber.open(str(path))
        if len(book.pages):
            return book
        book.close()
    except Exception as exc:
        _swallowed(exc)
    return pdfplumber.open(anew(path))


def _said(call, *args) -> str:
    """A string out of PDFium's plain interface, which wants to be asked for the length first."""
    import ctypes
    size = call(*args, None, 0)
    if size <= 2:
        return ""
    room = ctypes.create_string_buffer(size)
    call(*args, ctypes.cast(room, ctypes.POINTER(ctypes.c_ushort)), size)
    return room.raw[:size - 2].decode("utf-16-le", "replace").strip()


def _marks(book, page, words) -> str:
    """What was put on the page afterwards and is not part of its text: the filled places of a form, with the words they stand beside, and notes."""
    import pypdfium2.raw as c
    form, notes, high = [], [], page.get_size()[1]
    env = getattr(book, "formenv", None)

    def beside(box, right: bool) -> str:
        left_x, low, right_x, top = box.left, box.bottom, box.right, box.top
        middle = (low + top) / 2
        low, top = max(low, middle - 9) - 1, min(top, middle + 9) + 1
        after = words.get_text_bounded(left=right_x, right=right_x + 260, bottom=low, top=top) if right else ""
        before = "" if after.strip() else words.get_text_bounded(left=max(0, left_x - 320), right=left_x + 2, bottom=low, top=top)
        over = "" if (after + before).strip() else words.get_text_bounded(left=left_x - 2, right=max(right_x, left_x + 120), bottom=box.top - 1, top=min(high, box.top + 16))
        lines = [s for s in _clean(after or before or over).splitlines() if s.strip(" .:_")]
        return re.sub(r"[ ._:…]+$", "", " ".join(lines[-1].split()))[-90:] if lines else ""

    def called(a) -> str:
        return _said(c.FPDFAnnot_GetFormFieldAlternateName, env, a) or re.sub(r"\[\d+\]", "", _said(c.FPDFAnnot_GetFormFieldName, env, a)).split(".")[-1]
    for i in range(min(c.FPDFPage_GetAnnotCount(page), 2000)):
        a = c.FPDFPage_GetAnnot(page, i)
        if not a:
            continue
        try:
            kind, box = c.FPDFAnnot_GetSubtype(a), c.FS_RECTF()
            c.FPDFAnnot_GetRect(a, box)
            if kind == c.FPDF_ANNOT_WIDGET and env:
                sort = c.FPDFAnnot_GetFormFieldType(env, a)
                if sort in (c.FPDF_FORMFIELD_CHECKBOX, c.FPDF_FORMFIELD_RADIOBUTTON):
                    if c.FPDFAnnot_IsChecked(env, a):
                        form.append(f"[x] {beside(box, True) or called(a)}".strip())
                elif sort in (c.FPDF_FORMFIELD_TEXTFIELD, c.FPDF_FORMFIELD_COMBOBOX, c.FPDF_FORMFIELD_LISTBOX) and not c.FPDFAnnot_GetFormFieldFlags(env, a) & 1 << 13:       # 1<<13: a password
                    value = " ".join(_said(c.FPDFAnnot_GetFormFieldValue, env, a).split())
                    if value:
                        name = beside(box, False) or called(a)
                        form.append(f"{name}: {value}" if name else value)
            elif kind in (c.FPDF_ANNOT_TEXT, c.FPDF_ANNOT_FREETEXT, c.FPDF_ANNOT_HIGHLIGHT, c.FPDF_ANNOT_UNDERLINE, c.FPDF_ANNOT_STRIKEOUT, c.FPDF_ANNOT_SQUIGGLY,
                          c.FPDF_ANNOT_SQUARE, c.FPDF_ANNOT_CIRCLE, c.FPDF_ANNOT_LINE, c.FPDF_ANNOT_POLYGON, c.FPDF_ANNOT_INK, c.FPDF_ANNOT_CARET, c.FPDF_ANNOT_STAMP):
                note = " ".join(_said(c.FPDFAnnot_GetStringValue, a, b"Contents").split())
                if note:
                    on = ""
                    if kind in (c.FPDF_ANNOT_HIGHLIGHT, c.FPDF_ANNOT_UNDERLINE, c.FPDF_ANNOT_STRIKEOUT, c.FPDF_ANNOT_SQUIGGLY):
                        on = " ".join(_clean(words.get_text_bounded(left=box.left, right=box.right, bottom=box.bottom, top=box.top)).split())[:120]
                    notes.append(f"“{on}” → {note}" if on and on != note else note)
        finally:
            c.FPDFPage_CloseAnnot(a)
    out = ""
    if form:
        out += "\n[Formda doldurulanlar]\n" + "\n".join(dict.fromkeys(form))
    if notes:
        out += "\n[Sayfaya eklenen notlar]\n" + "\n".join(dict.fromkeys(notes))
    return out


def _by_pypdf(path) -> list[str]:
    from pypdf import PdfReader
    book = PdfReader(str(path))
    if book.is_encrypted and not book.decrypt(""):
        raise Locked("parolalı PDF")
    return [_clean(page.extract_text() or "") for page in book.pages]


def pages(path, most: int | None = None) -> list[str]:
    """The text of every page (of the first `most`); "" for a page without words. Raises Locked, or the reader's error for a broken file."""
    return [f"{text}{marks}".strip("\n") if marks else text for text, marks in _read(path, most)]


def _read(path, most: int | None = None) -> list[tuple[str, str]]:
    """[(the page's own text, what was filled in and noted on it), …]"""
    try:
        with _LOCK:
            book = _open(path)
            try:
                try:
                    book.init_forms()                                  # before the first page, or its fields stay unread
                except Exception as exc:
                    _swallowed(exc)
                out = []
                for i in range(len(book) if most is None else min(len(book), most)):
                    try:
                        page = book[i]
                        words = page.get_textpage()
                        text, marks = _clean(words.get_text_range()), ""
                        try:
                            marks = _marks(book, page, words)
                        except Exception as exc:
                            _swallowed(exc)
                        out.append((text, marks))
                        words.close()
                        page.close()
                    except Exception as exc:                           # one broken page does not take the others with it
                        _swallowed(exc)
                        out.append(("", ""))
                return out
            finally:
                book.close()
    except Exception as exc:
        try:                                                           # the second reader opens some that the first does not
            got = _by_pypdf(path)
        except Locked:
            raise
        except Exception:
            raise exc from None
        return [(text, "") for text in (got if most is None else got[:most])]


def count(path) -> int:
    try:
        with _LOCK:
            book = _open(path)
            try:
                return len(book)
            finally:
                book.close()
    except Exception as exc:
        _swallowed(exc)
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages)


# ── tables ───────────────────────────────────────────────────────────────────
def _cell(value) -> str:
    return " ".join(_clean(str(value or "")).split())


def _even(rows: list) -> list:
    """Rows of one length, without empty rows and columns."""
    rows = [[_cell(c) for c in row] for row in rows]
    rows = [row for row in rows if any(row)]
    wide = max((len(r) for r in rows), default=0)
    rows = [row + [""] * (wide - len(row)) for row in rows]
    full = [k for k in range(wide) if any(row[k] for row in rows)]
    return [[row[k] for k in full] for row in rows]


def _drawing(rows: list) -> bool:
    """Boxes of a figure or of a title block, not of a table: hardly anything in them, or nearly all the words in one."""
    sizes = [len(c) for row in rows for c in row]
    long = [c[-80:] for row in rows for c in row if len(c) > 300]
    if len(long) > len(set(long)):                                     # boxes in boxes: the same words read twice
        return True
    named = all(sum(bool(c) for c in line) >= 0.7 * len(line) for line in ([row[0] for row in rows], rows[0][1:]))         # a timetable is mostly empty
    return (sum(bool(n) for n in sizes) < 0.4 * len(sizes) and not named) or (max(sizes) > 150 and max(sizes) > 0.4 * sum(sizes)) or (len(rows) < 5 and len(rows[0]) > 11)


def _talk(rows: list) -> bool:
    """Lines of prose that happen to stand in columns (code beside a paragraph, letters drawn apart), not a table without lines."""
    columns = [[c for c in col if c] for col in zip(*rows)]
    cells = [c for col in columns for c in col]
    return (len(columns) > 16 or any(col and sum(map(len, col)) / len(col) > 45 for col in columns)
            or sum(c.isalpha() and len(c) <= 2 for c in cells) > 0.35 * len(cells)
            or not any(sum(bool(re.fullmatch(r"[^\W\d_]{0,4}\.?\s*[-+(%$€₺£¥]*\d[\d.,:/ %)-]*\s*[^\W\d_]{0,4}[²³]?\.?", c)) for c in col) >= 0.5 * len(col) for col in columns if len(col) > 1))


def _ruled(page) -> list[tuple]:
    out = []
    for found in page.find_tables({"text_x_tolerance_ratio": 0.15}):
        rows = _even(found.extract(x_tolerance_ratio=0.15))
        if len(rows) >= 2 and len(rows[0]) >= 2 and not _drawing(rows):
            out.append((tuple(found.bbox), rows))
    return out


def _aligned(page, taken: list) -> list[tuple]:
    """Tables drawn without lines: three or more lines under each other whose words stand in three or more columns."""
    lines: list[list] = []
    for w in sorted(page.extract_words(x_tolerance_ratio=0.15, extra_attrs=["size"]), key=lambda w: (round(w["top"]), w["x0"])):
        if any(b[0] - 1 <= w["x0"] <= b[2] + 1 and b[1] - 1 <= w["top"] <= b[3] + 1 for b in taken):
            continue
        if lines and abs(lines[-1][0]["top"] - w["top"]) < max(2.5, 0.35 * w["size"]):
            lines[-1].append(w)
        else:
            lines.append([w])
    cut = []
    for line in lines:
        cells = []
        for w in sorted(line, key=lambda w: w["x0"]):
            if cells and w["x0"] - cells[-1][1] < max(7.0, 0.9 * w["size"]):
                cells[-1][1], cells[-1][2] = w["x1"], f"{cells[-1][2]} {w['text']}"
            else:
                cells.append([w["x0"], w["x1"], w["text"]])
        cut.append((min(w["top"] for w in line), max(w["bottom"] for w in line), cells))
    out, block = [], []

    def close():
        rows = [c for c in block]
        block.clear()
        if len(rows) < 3:
            return
        spans: list[list] = []
        for x0, x1, _t in sorted(c for _a, _b, cells in rows for c in cells):
            if spans and x0 < spans[-1][1] - 1:
                spans[-1][1] = max(spans[-1][1], x1)
            else:
                spans.append([x0, x1])
        if len(spans) < 3:
            return
        table = []
        for _a, _b, cells in rows:
            row = [""] * len(spans)
            for x0, x1, t in cells:
                k = next(i for i, s in enumerate(spans) if s[0] - 1 <= x0 <= s[1] + 1)
                row[k] = f"{row[k]} {t}".strip()
            table.append(row)
        if sum(bool(c) for row in table for c in row) >= 0.6 * len(table) * len(spans) and not _talk(table):
            out.append(((spans[0][0], rows[0][0], spans[-1][1], rows[-1][1]), _even(table)))
    for line in cut:
        if len(line[2]) >= 3 and (not block or line[0] - block[-1][1] < 2.2 * (line[1] - line[0])):
            block.append(line)
        else:
            close()
            if len(line[2]) >= 3:
                block.append(line)
    close()
    return out


def tables(path, joined: bool = True) -> tuple[list[Table], int]:
    """(every table, how many pages were looked at). A table that goes on over the page is one table unless joined is False."""
    out: list[Table] = []
    begun, looked = time.monotonic(), 0
    ends = False                                                       # whether the last table was the last thing on its page
    with _plumbed(path) as book:
        for page in book.pages[:MOST_TABLE_PAGES]:
            if time.monotonic() - begun > MOST_SECONDS:
                break
            looked += 1
            try:
                found = _ruled(page)
                found = sorted(found + _aligned(page, [b for b, _r in found]), key=lambda t: t[0][1])
                foot = max((w["bottom"] for w in page.extract_words()), default=0) if found else 0
            except Exception as exc:
                _swallowed(exc)
                found, foot = [], 0
            page.close()                                               # pdfplumber keeps every page's letters otherwise
            for n, (box, rows) in enumerate(found):
                last = out[-1] if out else None
                if joined and n == 0 and ends and last and last.page + len(last.box[4:]) == looked - 1 and len(last.rows[0]) == len(rows[0]):
                    out[-1] = Table(last.page, (*last.box, looked), last.rows + (rows[1:] if rows[0] == last.rows[0] else rows))
                else:
                    out.append(Table(looked, box, rows))
            ends = bool(found) and found[-1][0][3] > foot - 60         # a page number may stand below it
    return [Table(t.page, t.box[:4], t.rows) for t in out], looked


def _bands(path, number: int, mine: list) -> list:
    out, at = [], 0.0
    with _plumbed(path) as book:
        page = book.pages[number - 1]
        left, top, right, foot = page.bbox
        at = top
        for t in [*mine, None]:
            to = foot if t is None else max(top, min(foot, t.box[1]))
            if to - at > 2:
                out.append(_clean(page.within_bbox((left, at, right, to)).extract_text(x_tolerance_ratio=0.15) or ""))
            if t is not None:
                out.append(t)
                at = max(top, min(foot, t.box[3]))
    return out


_TR = re.compile(r"\d\.\d{3},\d|\d,\d{1,2}(?!\d)|\d\s*(?:TL|₺)|(?:₺)\s*\d")
_EN = re.compile(r"\d,\d{3}(?:\.\d|,|(?!\d))")
_MONEY = {"TL": '#,##0.00" TL"', "₺": '#,##0.00" ₺"', "€": '#,##0.00" €"', "$": '"$"#,##0.00', "£": '"£"#,##0.00', "%": '0.##"%"'}


def numbers(rows: list) -> list:
    """The rows with their numbers as numbers: [(value, Excel's number format or None), …]. Whether 1.250 is a thousand or one and a quarter
    is read from the other cells of the table; where they do not tell, the cell stays as it is written."""
    said = [c for row in rows for c in row if c]
    turkish, english = any(_TR.search(c) for c in said), any(_EN.search(c) for c in said)
    style = "tr" if turkish and not english else "en" if english and not turkish else ""

    def one(cell: str):
        m = re.fullmatch(r"([₺€$£%]?)\s*(\(?-?\d[\d.,]*\)?)\s*(TL|₺|€|\$|£|%)?", cell)
        if not m or (m[2].startswith("0") and re.fullmatch(r"0\d+", m[2])):
            return cell, None                                          # 0532…, 007: a number one does not count with
        t, sign = m[2].strip("()"), m[3] or m[1]
        if style == "tr" or (not style and sign in ("TL", "₺")):
            ok, t = re.fullmatch(r"-?(\d+|\d{1,3}(\.\d{3})+)(,\d+)?", t), t.replace(".", "").replace(",", ".")
        elif style == "en":
            ok, t = re.fullmatch(r"-?(\d+|\d{1,3}(,\d{3})+)(\.\d+)?", t), t.replace(",", "")
        else:
            ok = re.fullmatch(r"-?\d+(\.\d{1,2}|\.\d{4,})?", t)
        if not ok or len(t.lstrip("-")) > 15:
            return cell, None
        n = float(t) if "." in t else int(t)
        return (-n if m[2].startswith("(") else n), _MONEY.get(sign)
    return [[one(c) for c in row] for row in rows]


def with_tables(path) -> list:
    """The whole file in order: a string for the text between tables, a Table for each table. For a page without a table, its text."""
    found, _looked = tables(path, joined=False)
    out: list = []
    for n, (text, marks) in enumerate(_read(path), 1):
        mine = [t for t in found if t.page == n]
        if not mine:
            out.append(text + marks)
            continue
        with _LOCK:
            book = _open(path)
            try:
                page = book[n - 1]
                if page.get_rotation() or tuple(page.get_mediabox()[:2]) != (0, 0) or tuple(page.get_cropbox()) != tuple(page.get_mediabox()):
                    page.close()                                       # turned or cut pages measure from another corner in the two readers
                    out += [*_bands(path, n, mine), marks]
                    continue
                words, (wide, high) = page.get_textpage(), page.get_size()
                at = 0.0
                for t in mine:
                    out.append(_clean(words.get_text_bounded(left=0, right=wide, top=high - at, bottom=high - t.box[1] + 1)))
                    out.append(t)
                    at = t.box[3]
                out.append(_clean(words.get_text_bounded(left=0, right=wide, top=high - at - 1, bottom=0)) + marks)
                words.close()
                page.close()
            finally:
                book.close()
    return [x for x in out if not isinstance(x, str) or x.strip()]
