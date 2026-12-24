"""
Work on PDF files without a website: join, take pages out, turn, make one from pictures, bring one under an upload limit.

The files given are never changed; every result is a new file beside the first one. A result is opened again and its pages
counted before anyone is told it is ready.
"""
from __future__ import annotations

import functools
import io
import os
import re
import threading
from pathlib import Path

from core import pdf_text
from core.swallowed import note as _swallowed

PICTURES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
MOST_FILES, MOST_PAGES = 60, 3000
A4 = (595.28, 841.89)
STEPS = ((85, 2400), (75, 1900), (65, 1500), (55, 1200), (42, 950))      # JPEG quality, longest side in pixels


class PdfError(ValueError):
    """Said to the user as it is."""


def free(path: Path) -> Path:
    """This name, or the first one with a number that nobody has."""
    n, out = 2, path
    while out.exists():
        out, n = path.with_name(f"{path.stem} ({n}){path.suffix}"), n + 1
    return out


def size(n: int) -> str:
    return f"{n / 1048576:.1f} MB".replace(".", ",") if n >= 104858 else f"{max(1, round(n / 1024))} KB"


_mend = threading.local()


def _mending(work):
    """A file with a broken corner opens and then fails halfway. The work is done once more on copies PDFium has written anew; if that
    fails too, the user hears what to do instead of a line out of the library."""
    @functools.wraps(work)
    def twice(*args, **kwargs):
        try:
            return work(*args, **kwargs)
        except (PdfError, OSError):
            raise
        except Exception as exc:
            _swallowed(exc)
        _mend.on = True
        try:
            return work(*args, **kwargs)
        except (PdfError, OSError):
            raise
        except Exception as exc:
            _swallowed(exc)
            raise PdfError("dosyanın içinde bozuk bir yer var; tarayıcıda açıp 'Yazdır → PDF olarak kaydet' ile yeni bir kopyasını çıkar, onunla yapayım") from None
        finally:
            _mend.on = False
    return twice


def _open(path: Path):
    from pypdf import PdfReader
    try:
        doc = PdfReader(pdf_text.anew(path) if getattr(_mend, "on", False) else str(path))
        if doc.is_encrypted and not doc.decrypt(""):
            raise PdfError(f"{path.name} parolalı; önce parolasını kaldır")
        n = len(doc.pages)
    except PdfError:
        raise
    except Exception as exc:
        _swallowed(exc)
        raise PdfError(f"{path.name} açılamadı, bozuk olabilir") from None
    if not n:
        raise PdfError(f"{path.name} içinde sayfa yok")
    if n > MOST_PAGES:
        raise PdfError(f"{path.name} çok uzun ({n} sayfa)")
    return doc


def _write(writer, out: Path, pages: int) -> Path:
    """Complete before it gets its name, and read back."""
    out = free(out)
    part = out.with_name(out.name + ".part")
    try:
        with open(part, "wb") as f:
            writer.write(f)
        if pdf_text.count(part) != pages:
            raise PdfError("yazılan dosyanın sayfa sayısı tutmadı; bırakmadım")
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out


def pages_of(text: str, count: int) -> list[int]:
    """'1-3, 7, son' → [0, 1, 2, count-1]; the order said is the order kept."""
    out: list[int] = []
    for bit in re.split(r"[,;]|\sve\s", str(text or "").lower().replace("–", "-")):
        bit = bit.replace("sayfa", "").strip().strip(".")
        if not bit:
            continue
        bit = re.sub(r"\bson(uncu)?\b", str(count), bit)
        m = re.fullmatch(r"(\d{1,5})\s*(?:-\s*(\d{1,5}))?", bit)
        if not m:
            raise PdfError(f"'{bit[:20]}' sayfa olarak anlaşılmadı; 1-3, 7 gibi söyle")
        a, b = int(m[1]), int(m[2] or m[1])
        if not (1 <= a <= count and 1 <= b <= count):
            raise PdfError(f"belge {count} sayfa; {bit} yok")
        out += range(a - 1, b) if a <= b else range(a - 1, b - 2, -1)
    if not out:
        raise PdfError("hangi sayfalar?")
    return out


def _picture_page(path: Path) -> bytes:
    """One upright picture as an A4 page, its proportions kept."""
    from PIL import Image

    from core.gemini import to_rgb
    try:
        with Image.open(path) as im:
            im = to_rgb(im)
            im.thumbnail((3000, 3000))
            page = A4 if im.height >= im.width else A4[::-1]
            dpi = max(im.width / (page[0] - 40), im.height / (page[1] - 40)) * 72
            sheet = Image.new("RGB", (round(page[0] * dpi / 72), round(page[1] * dpi / 72)), "white")
            sheet.paste(im, ((sheet.width - im.width) // 2, (sheet.height - im.height) // 2))
            out = io.BytesIO()
            sheet.save(out, "PDF", resolution=dpi, quality=88)
            return out.getvalue()
    except Exception as exc:
        _swallowed(exc)
        raise PdfError(f"{path.name} resim olarak açılamadı") from None


@_mending
def merge(files: list[Path], name: str = "") -> tuple[Path, int]:
    """PDFs and pictures, in the order given, as one PDF."""
    from pypdf import PdfReader, PdfWriter
    if len(files) > MOST_FILES:
        raise PdfError(f"tek seferde en çok {MOST_FILES} dosya")
    writer = PdfWriter()
    for f in files:
        if f.suffix.lower() == ".pdf":
            writer.append(_open(f), import_outline=False)
        elif f.suffix.lower() in PICTURES:
            writer.append(PdfReader(io.BytesIO(_picture_page(f))))
        else:
            raise PdfError(f"{f.name} PDF ya da resim değil")
    if not writer.pages:
        raise PdfError("birleştirecek sayfa yok")
    clean = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name).strip(" .")[:80]
    clean = clean[:-4].rstrip(" .") if clean.lower().endswith(".pdf") else clean
    n = len(writer.pages)
    return _write(writer, files[0].with_name((clean or files[0].stem + " birleşik") + ".pdf"), n), n


@_mending
def extract(path: Path, pages: str) -> tuple[Path, int]:
    from pypdf import PdfWriter
    doc, writer = _open(path), PdfWriter()
    want = pages_of(pages, len(doc.pages))
    for i in want:
        writer.add_page(doc.pages[i])
    label = re.sub(r"[^\w,-]+", "", pages.replace("–", "-"))[:30]
    return _write(writer, path.with_name(f"{path.stem} s{label}.pdf"), len(want)), len(want)


@_mending
def drop(path: Path, pages: str) -> tuple[Path, int]:
    from pypdf import PdfWriter
    doc, writer = _open(path), PdfWriter()
    gone = set(pages_of(pages, len(doc.pages)))
    left = [i for i in range(len(doc.pages)) if i not in gone]
    if not left:
        raise PdfError("bütün sayfalar çıkarsa geriye bir şey kalmaz")
    for i in left:
        writer.add_page(doc.pages[i])
    return _write(writer, path.with_name(f"{path.stem} kısaltılmış.pdf"), len(left)), len(left)


@_mending
def rotate(path: Path, degrees: int, pages: str = "") -> tuple[Path, int]:
    from pypdf import PdfWriter
    if degrees % 90 or not degrees % 360:
        raise PdfError("90, 180 ya da 270 derece döndürebilirim")
    doc, writer = _open(path), PdfWriter()
    turn = set(pages_of(pages, len(doc.pages))) if pages else set(range(len(doc.pages)))
    for i, page in enumerate(doc.pages):
        writer.add_page(page)
        if i in turn:
            writer.pages[-1].rotate(degrees % 360)
    return _write(writer, path.with_name(f"{path.stem} döndürülmüş.pdf"), len(doc.pages)), len(turn)


def _smaller(path: Path, quality: int, side: int) -> bytes:
    from pypdf import PdfWriter
    writer = PdfWriter(clone_from=_open(path))
    done = set()
    for page in writer.pages:
        try:
            pictures = list(page.images)
        except Exception as exc:                              # one page whose pictures cannot be read keeps them as they are
            _swallowed(exc)
            continue
        for img in pictures:
            ref = getattr(img, "indirect_reference", None)
            key = getattr(ref, "idnum", None)
            if key is None or key in done:
                continue
            done.add(key)
            try:
                pic = img.image
                # A mask, a 1-bit scan or a see-through picture would come out larger, black or wrong: left as it is.
                if pic is None or pic.mode not in ("RGB", "L", "CMYK") or ref.get_object().get("/SMask") is not None or min(pic.size) < 64:
                    continue
                before = len(ref.get_object()._data)
                small = pic.copy()
                small.thumbnail((side, side))
                trial = io.BytesIO()
                small.save(trial, "JPEG", quality=quality)
                if trial.tell() < before * .95:
                    img.replace(small, quality=quality)
            except Exception as exc:                          # one odd picture does not stop the rest
                _swallowed(exc)
    for page in writer.pages:
        try:
            page.compress_content_streams()
        except Exception as exc:
            _swallowed(exc)
    writer.compress_identical_objects()
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@_mending
def compress(path: Path, target_mb: float | None = None) -> tuple[Path | None, int, int, bool]:
    """(new file or None, size before, size after, under the target?). Pictures are made only as small as the target needs."""
    from pypdf import PdfReader
    before, count = path.stat().st_size, len(_open(path).pages)
    goal = int(target_mb * 1_000_000) if target_mb else None              # sites count a megabyte either way: the smaller one is safe
    if goal and before <= goal:
        return None, before, before, True
    best = b""
    for quality, side in STEPS if goal else STEPS[1:2]:
        data = _smaller(path, quality, side)
        if not best or len(data) < len(best):
            best = data
        if goal and len(best) <= goal:
            break
    if len(best) >= before * .97:
        return None, before, before, False
    if len(PdfReader(io.BytesIO(best)).pages) != count:
        raise PdfError("küçültülen dosyanın sayfa sayısı tutmadı; bırakmadım")
    out = free(path.with_name(f"{path.stem} küçük.pdf"))
    out.write_bytes(best)
    return out, before, len(best), goal is None or len(best) <= goal
