"""Why a file cannot be read, before a tool stumbles over it.

A download that stopped half-way, a picture renamed to .pdf, a Word file with a password: the library that opens it says
"File is not a zip file" or "cannot identify image file", and the user is told that. Here the file is looked at first and
the reason is said in his words.

    problem(path) -> ''  or  "‹plan.pdf› açılamıyor: boş (0 bayt); inmesi yarım kalmış olabilir."

Only certain things are said: what is not recognised here goes to its own reader as before.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_KINDS = ((b"%PDF", "PDF"), (b"\x89PNG", "PNG resmi"), (b"\xff\xd8\xff", "JPEG resmi"), (b"GIF8", "GIF resmi"), (b"BM", "BMP resmi"), (b"PK\x03\x04", "Office ya da zip"),
          (b"Rar!", "RAR arşivi"), (b"7z\xbc\xaf", "7z arşivi"), (_OLE, "eski Office ya da parolalı"), (b"MZ", "Windows programı"), (b"ID3", "MP3"), (b"RIFF", "WAV/AVI/WebP"), (b"OggS", "OGG"))
_WORD, _EXCEL, _SHOW = ("Word", {"docx", "doc", "odt", "rtf", "html"}), ("Excel", {"xlsx", "xls", "xlsb", "ods", "xml", "html"}), ("PowerPoint", {"pptx", "ppt", "odp"})
_INSIDE = {**dict.fromkeys((".docx", ".docm", ".doc"), _WORD), **dict.fromkeys((".xlsx", ".xlsm"), _EXCEL), **dict.fromkeys((".pptx", ".pptm", ".ppsx", ".ppt", ".pps"), _SHOW)}
_PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
_MEDIA = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".mp4", ".mov", ".avi", ".mkv", ".webm"}
_AGAIN = "Yeniden indirip ya da gönderenden yeniden isteyip dene."


def _kind(head: bytes) -> str:
    return next((name for mark, name in _KINDS if head.startswith(mark)), "")


def _is_text(head: bytes) -> bool:
    try:
        return bool(head) and head.decode("utf-8").isprintable() or all(c.isprintable() or c in "\r\n\t" for c in head.decode("utf-8"))
    except UnicodeDecodeError:
        return False


def _pages(path: Path) -> int:
    """What a reader that repairs can still get out of it."""
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages)
    except ImportError:
        return 1                                              # nobody to ask: not said
    except Exception:                                         # noqa: BLE001
        return 0


def problem(path) -> str:
    path = Path(path)
    try:
        if not path.is_file():
            return ""
        size = path.stat().st_size
        with path.open("rb") as f:
            head = f.read(1024)
            f.seek(max(0, size - 2048))
            tail = f.read()
    except PermissionError:
        return f"‹{path.name}› açılamıyor: başka bir program kullanıyor ya da izin yok. O programda kapatıp yeniden dene."
    except OSError:
        return ""
    why, ext = "", path.suffix.lower()
    is_ = f"adı {ext} ama içi {_kind(head)}" if _kind(head) else f"adı {ext} ama içi düz yazı" if _is_text(head[:512]) else ""
    if size == 0:
        return "" if ext in (".txt", ".md", ".log", ".csv", ".py", "") else f"‹{path.name}› açılamıyor: boş (0 bayt); inmesi yarım kalmış olabilir. {_AGAIN}"
    if ext == ".pdf":
        if b"%PDF" not in head:
            why = is_ or "içinde PDF yok"
        elif b"startxref" not in tail and b"%%EOF" not in tail and not _pages(path):
            why = "sonu yok; inmesi yarım kalmış"
    elif ext in _INSIDE:
        from core import office_read
        name, readable = _INSIDE[ext]
        try:
            found = office_read.kind(path)
            if found not in readable:
                why = f"zip olarak açılıyor ama içinde {name} belgesi yok" if head.startswith(b"PK") and not found else is_ or f"içinde {name} belgesi yok"
        except office_read.Locked:
            why = f"parolalı. {name} ile açıp parolasız kaydedersen okurum"
        except office_read.Old:
            why = ("parolalı ya da bozuk. " f"{name} açabiliyorsa parolasız, yeni biçimde kaydedersen okurum" if head.startswith(_OLE)
                   else "içi bozuk" if zipfile.is_zipfile(path) else "sonu yok; inmesi yarım kalmış" if head.startswith(b"PK") else is_ or f"içinde {name} belgesi yok")
        except OSError:
            return ""
    elif ext == ".zip" and not zipfile.is_zipfile(path):
        why = "sonu yok; inmesi yarım kalmış" if head.startswith(b"PK") else is_ or "zip değil"
    elif ext in _PICTURES:
        try:
            from PIL import Image
            with Image.open(path) as picture:
                picture.verify()
        except ImportError:
            return ""
        except Exception as exc:                              # noqa: BLE001 — every reader has its own way of refusing
            if type(exc).__name__.startswith("DecompressionBomb"):
                return ""                                     # very large, not spoilt: its own reader says so
            known = _kind(head)
            why = is_ if "resmi" not in known and is_ else "resim yarım ya da bozuk" if known or "truncated" in str(exc) else "içinde tanıdığım bir resim yok"
    elif ext in _MEDIA and _is_text(head[:512]):
        why = is_
    elif ext == ".glb" and (not head.startswith(b"glTF") or size < 20):
        why = is_ or "içinde 3B model yok"
    if not why:
        return ""
    then = "" if "kaydedersen" in why else "Adındaki uzantıyı düzeltip yeniden ver." if why == is_ and _kind(head) else _AGAIN
    return f"‹{path.name}› açılamıyor: {why}. {then}".strip()
