"""What is put on the pages of a PDF: numbers, a word across them ("TASLAK"), a stamp or a signature from a picture; and its password,
its pages as pictures, one file a page. Like core/pdf_tools.py: the given file is never changed, the result is read back.

The words are written as text with the reader's own Helvetica, Turkish letters included, so nothing has to be embedded.
"""
from __future__ import annotations

import math
import re
import zlib
from pathlib import Path

from core.pdf_tools import PdfError, _mending, _open, _write, free, pages_of

_ODD = {"ğ": (128, "gbreve"), "Ğ": (129, "Gbreve"), "ş": (130, "scedilla"), "Ş": (131, "Scedilla"), "ı": (132, "dotlessi"), "İ": (133, "Idotaccent")}
PLACES = {"alt orta": (.5, 0), "alt sag": (1, 0), "alt sol": (0, 0), "ust orta": (.5, 1), "ust sag": (1, 1), "ust sol": (0, 1), "orta": (.5, .5)}
MOST_PICTURES = 200


def place_of(said: str, usual: str) -> tuple[float, float]:
    from core.turkish import fold
    t = fold(said)
    if not t:
        return PLACES[usual]
    y = 1 if "ust" in t else 0 if "alt" in t else .5
    x = 1 if "sag" in t else 0 if "sol" in t else .5
    return x, y


def _bytes(text: str) -> bytes:
    out = bytearray()
    for c in text:
        code = _ODD[c][0] if c in _ODD else c.encode("cp1252", "replace")[0]
        out += b"\\" + bytes([code]) if code in (40, 41, 92) else bytes([code])
    return bytes(out)


def _width(text: str, size: float) -> float:
    """Helvetica's own widths, near enough to centre a line."""
    thin, wide = set("iıjlİI.,:;'|!ft ()[]-/"), set("mwMW%@")
    return size * sum(.29 if c in thin else .86 if c in wide else .7 if c.isupper() else .556 for c in text)


def _font_of(writer):
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject
    odd = ArrayObject()
    for code, name in sorted(_ODD.values()):
        odd += [NumberObject(code), NameObject("/" + name)]
    enc = DictionaryObject({NameObject("/Type"): NameObject("/Encoding"), NameObject("/BaseEncoding"): NameObject("/WinAnsiEncoding"), NameObject("/Differences"): odd})
    return writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica"),
                                                NameObject("/Encoding"): enc}))


def _seen(writer, alpha: float):
    from pypdf.generic import DictionaryObject, FloatObject, NameObject
    return writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/ExtGState"), NameObject("/ca"): FloatObject(alpha), NameObject("/CA"): FloatObject(alpha)}))


def _put(writer, page, drawing: bytes, kind: str, ref: dict) -> None:
    """Draw over the page: what is there is closed in first, so its own scaling cannot move the mark."""
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, StreamObject
    res = page.get("/Resources")
    res = res.get_object() if res is not None else DictionaryObject()
    own = DictionaryObject(res)                                  # pages often share one: this page gets its own
    table = own.get(kind)
    own[NameObject(kind)] = DictionaryObject(table.get_object() if table is not None else {})
    for n, r in ref.items():
        own[NameObject(kind)][NameObject(n)] = r
    page[NameObject("/Resources")] = own
    old = page.get("/Contents")
    old = [] if old is None else list(old.get_object()) if isinstance(old.get_object(), ArrayObject) else [page.raw_get("/Contents")]
    begin, end = StreamObject(), StreamObject()
    begin.set_data(b"q\n")
    end.set_data(b"\nQ\nq\n" + drawing + b"\nQ\n")
    page[NameObject("/Contents")] = ArrayObject([writer._add_object(begin), *old, writer._add_object(end)])


def _upright(page):
    if page.rotation % 360:
        page.transfer_rotation_to_content()
    b = page.cropbox
    return float(b.left), float(b.bottom), float(b.width), float(b.height)


def _copy(path: Path):
    from pypdf import PdfWriter
    doc, writer = _open(path), PdfWriter()
    for p in doc.pages:
        writer.add_page(p)
    return writer


@_mending
def number(path: Path, place: str = "", first: int = 1, skip: int = 0, form: str = "") -> tuple[Path, int]:
    """"3 / 12" or "3" at the foot; `skip` pages at the front (a cover) go without and are not counted."""
    writer = _copy(path)
    font, n = _font_of(writer), len(writer.pages)
    if not 0 <= skip < n:
        raise PdfError(f"belge {n} sayfa; {skip} sayfa atlanamaz")
    x, y = place_of(place, "alt orta")
    last = first + n - skip - 1
    for i, page in enumerate(writer.pages[skip:]):
        left, low, w, h = _upright(page)
        text = f"{first + i} / {last}" if form != "plain" else str(first + i)
        size = max(8.0, min(w, h) / 60)
        tx = left + (w - _width(text, size)) * x if x == .5 else left + (size * 3 if x == 0 else w - size * 3 - _width(text, size))
        ty = low + (size * 2 if y == 0 else h - size * 2.6 if y == 1 else h / 2)
        _put(writer, page, b"BT /FRno %.2f Tf 0.2 g %.2f %.2f Td (%s) Tj ET" % (size, tx, ty, _bytes(text)), "/Font", {"/FRno": font})
    return _write(writer, path.with_name(f"{path.stem} numaralı.pdf"), n), n - skip


@_mending
def watermark(path: Path, text: str, pages: str = "") -> tuple[Path, int]:
    """One word or line across the page, light enough to read through."""
    text = " ".join(text.split())[:60]
    if not text:
        raise PdfError("hangi yazı? Örneğin TASLAK")
    writer = _copy(path)
    font, pale, n = _font_of(writer), _seen(writer, .18), len(writer.pages)
    want = set(pages_of(pages, n)) if pages else set(range(n))
    for i in want:
        page = writer.pages[i]
        left, low, w, h = _upright(page)
        angle = math.atan2(h, w)
        size = min(math.hypot(w, h) * .72 / _width(text, 1), min(w, h) * .3)
        c, s = math.cos(angle), math.sin(angle)
        half, up = _width(text, size) / 2, size * .35
        x, y = left + w / 2 - half * c + up * s, low + h / 2 - half * s - up * c
        _put(writer, page, b"", "/ExtGState", {"/FRpale": pale})
        _put(writer, page, b"/FRpale gs BT /FRwm %.2f Tf 0.75 0.1 0.1 rg %.5f %.5f %.5f %.5f %.2f %.2f Tm (%s) Tj ET" % (size, c, s, -s, c, x, y, _bytes(text)), "/Font", {"/FRwm": font})
    label = re.sub(r"[^\w -]+", "", text)[:24].strip() or "filigran"
    return _write(writer, path.with_name(f"{path.stem} {label}.pdf"), n), len(want)


def _clear_paper(im):
    """A stamp photographed or scanned on white paper: the paper goes, the ink stays."""
    import numpy as np
    from PIL import Image
    im = im.convert("RGBA")
    a = np.asarray(im).copy()
    if a[..., 3].min() >= 250:
        rgb = a[..., :3].astype(np.float32)
        paper = np.percentile(rgb.reshape(-1, 3), 90, axis=0)
        if paper.min() > 150:
            away = np.abs(rgb - paper).max(axis=2)
            a[..., 3] = np.clip((away - 18) * 5, 0, 255).astype(np.uint8)
    out = Image.fromarray(a, "RGBA")
    box = out.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    return out.crop(box) if box else out


@_mending
def stamp(path: Path, picture: Path, place: str = "", pages: str = "", width_cm: float = 4.0) -> tuple[Path, int]:
    """The user's own stamp or signature, from its picture, on the last page or the pages said."""
    from pypdf.generic import DecodedStreamObject, NameObject, NumberObject

    from core import pictures
    try:
        im = _clear_paper(pictures.load(picture))
    except pictures.Unseen as exc:
        raise PdfError(str(exc)) from None
    im.thumbnail((1400, 1400))
    writer = _copy(path)
    n = len(writer.pages)

    def image(data: bytes, space: str, mask=None):
        s = DecodedStreamObject()
        s.set_data(zlib.compress(data))
        s.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"), NameObject("/Width"): NumberObject(im.width), NameObject("/Height"): NumberObject(im.height),
                  NameObject("/ColorSpace"): NameObject(space), NameObject("/BitsPerComponent"): NumberObject(8), NameObject("/Filter"): NameObject("/FlateDecode")})
        if mask is not None:
            s[NameObject("/SMask")] = mask
        return writer._add_object(s)
    ink = image(im.convert("RGB").tobytes(), "/DeviceRGB", image(im.getchannel("A").tobytes(), "/DeviceGray"))
    want = set(pages_of(pages, n)) if pages else {n - 1}
    x, y = place_of(place, "alt sag")
    for i in want:
        page = writer.pages[i]
        left, low, w, h = _upright(page)
        iw = min(width_cm * 72 / 2.54, w * .9)
        ih = iw * im.height / im.width
        gap = 36.0
        tx = left + (gap if x == 0 else w - iw - gap if x == 1 else (w - iw) / 2)
        ty = low + (gap if y == 0 else h - ih - gap if y == 1 else (h - ih) / 2)
        _put(writer, page, b"%.2f 0 0 %.2f %.2f %.2f cm /FRst Do" % (iw, ih, tx, ty), "/XObject", {"/FRst": ink})
    return _write(writer, path.with_name(f"{path.stem} imzalı.pdf"), n), len(want)


@_mending
def lock(path: Path, password: str) -> Path:
    """AES-256: without the password the file does not open anywhere."""
    from pypdf import PdfReader
    if len(password) < 4:
        raise PdfError("parola en az dört harf ya da rakam olsun")
    writer = _copy(path)
    n = len(writer.pages)
    writer.encrypt(password, algorithm="AES-256")
    out = free(path.with_name(f"{path.stem} parolalı.pdf"))
    part = out.with_name(out.name + ".part")
    try:
        with open(part, "wb") as f:
            writer.write(f)
        back = PdfReader(str(part))
        if not back.is_encrypted or not back.decrypt(password) or len(back.pages) != n:
            raise PdfError("parola tutmadı; dosyayı bırakmadım")
        del back
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    return out


def unlock(path: Path, password: str) -> Path:
    from pypdf import PdfReader, PdfWriter
    try:
        doc = PdfReader(str(path))
    except Exception:
        raise PdfError(f"{path.name} açılamadı, bozuk olabilir") from None
    if not doc.is_encrypted:
        raise PdfError(f"{path.name} parolalı değil")
    if not doc.decrypt(password):
        raise PdfError("parola yanlış")
    writer = PdfWriter()
    for p in doc.pages:
        writer.add_page(p)
    return _write(writer, path.with_name(f"{path.stem} parolasız.pdf"), len(doc.pages))


def to_pictures(path: Path, pages: str = "", dpi: int = 200) -> tuple[Path, int]:
    """Each page as a PNG, in a folder of its own."""
    from core import pdf_text
    n = len(_open(path).pages)
    want = list(dict.fromkeys(pages_of(pages, n))) if pages else list(range(n))
    if len(want) > MOST_PICTURES:
        raise PdfError(f"en çok {MOST_PICTURES} sayfa resim yapabilirim; sayfaları söyle")
    folder = free(path.with_name(f"{path.stem} sayfalar"))
    folder.mkdir()
    with pdf_text._LOCK:
        book = pdf_text._open(path)
        try:
            for i in want:
                page = book[i]
                scale = dpi / 72
                w, h = page.get_size()
                scale = min(scale, 12000 / max(w, h))             # an A0 sheet at 200 dpi, not more than memory holds
                page.render(scale=scale).to_pil().save(folder / f"{path.stem} {i + 1:03d}.png")
        finally:
            book.close()
    return folder, len(want)


@_mending
def split(path: Path, each: int = 1) -> tuple[Path, int]:
    """Files of `each` pages, in a folder of their own."""
    from pypdf import PdfWriter
    doc = _open(path)
    n = len(doc.pages)
    if not 1 <= each < n:
        raise PdfError(f"belge {n} sayfa; {each} sayfalık parçalara bölünmez")
    folder = free(path.with_name(f"{path.stem} parçalar"))
    folder.mkdir()
    count = 0
    for a in range(0, n, each):
        writer = PdfWriter()
        for i in range(a, min(n, a + each)):
            writer.add_page(doc.pages[i])
        b = min(n, a + each)
        _write(writer, folder / (f"{path.stem} {a + 1:03d}.pdf" if each == 1 else f"{path.stem} {a + 1:03d}-{b:03d}.pdf"), b - a)
        count += 1
    return folder, count
