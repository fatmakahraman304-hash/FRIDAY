"""
The user's own documents, searchable by what is written in them ("yönetmelikte çekme mesafesi kaç?").

Everything stays on this computer: an SQLite full-text index beside FRIDAY's other data. A question returns the passages
themselves with the file and the page, so an answer can be checked; nothing is summarised here. Files are read, never
changed. Only the folders the user has (Belgeler and Masaüstü, or the ones they named) are looked at.
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
import unicodedata
import zipfile
from contextlib import closing
from pathlib import Path

from core.identity import data_home
from core.swallowed import note as _swallowed

KINDS = {".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".md", ".csv", ".html", ".htm", ".rtf"}
MAX_FILE = 80 * 1024 * 1024
MAX_UNPACKED = 300 * 1024 * 1024       # an Office file is a zip: what it would unpack to
MAX_CHARS = 3_000_000                  # of one file
MAX_FILES = 20_000
PIECE = 900
MAX_SCANS = 60                         # pages of one file read with the machine's eye
UNREAD = "yazı yok (taranmış resim olabilir)"
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "site-packages", "appdata", "$recycle.bin", "windows"}
SECRET = re.compile(r"(?i)parola|sifre|şifre|password|passwd|secret|credential|kurtarma.?kod|recovery|\.env|private.?key|cuzdan|cüzdan|seed.?phrase")
STALE = 15 * 60                        # look for changed files again after this long
_lock = threading.Lock()
_state = {"running": False, "at": 0.0, "note": ""}


def path() -> Path:
    return data_home() / "library.sqlite3"


def fold(text: str) -> str:
    """Lower case without marks, so 'ÇEKME', 'çekme' and 'cekme' are one word."""
    t = str(text or "").replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def _open() -> sqlite3.Connection:
    path().parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path(), timeout=20)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, path TEXT UNIQUE, stamp TEXT, note TEXT, pieces INTEGER);
        CREATE TABLE IF NOT EXISTS pieces(id INTEGER PRIMARY KEY, file INTEGER, place TEXT, text TEXT);
        CREATE INDEX IF NOT EXISTS pieces_file ON pieces(file);
        CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(folded, content='', contentless_delete=1);
    """)
    return db


# ── which folders ─────────────────────────────────────────────────────────────
def folders() -> list[Path]:
    from memory.config_manager import get_plugin_config
    named = get_plugin_config("library").get("folders")
    if isinstance(named, list) and named:
        return [Path(p) for p in named]
    from actions.file_controller import _get_desktop, _get_documents
    return [_get_documents(), _get_desktop()]


def set_folders(paths: list[Path]) -> None:
    from memory.config_manager import save_plugin_config
    save_plugin_config("library", {"folders": [str(p) for p in dict.fromkeys(paths)]})


def _files(roots: list[Path]):
    seen = set()
    for root in roots:
        for here, dirs, names in os.walk(root, onerror=_swallowed):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS and not (Path(here) / d).is_symlink())
            for name in sorted(names):
                p = Path(here) / name
                if p.suffix.lower() in KINDS and not name.startswith(("~$", ".")) and not SECRET.search(name) and not p.is_symlink() and str(p) not in seen:
                    seen.add(str(p))
                    yield p
                    if len(seen) >= MAX_FILES:
                        return


# ── reading ───────────────────────────────────────────────────────────────────
def _plain(p: Path) -> str:
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "cp1254"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _check_zip(p: Path) -> None:
    with zipfile.ZipFile(p) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
            raise ValueError("açılınca çok büyüyen dosya")


def _has_picture(page) -> bool:
    """An empty page is empty; one with a picture on it may be a scan."""
    try:
        things = page["/Resources"].get_object().get("/XObject")
        return any(x.get_object().get("/Subtype") in ("/Image", "/Form") for x in (things.get_object() if things else {}).values())
    except Exception as exc:
        _swallowed(exc)
        return False


def read(p: Path):
    """[(place, text)] of one file: the place is what the user would look for — a page, a sheet, a slide, a heading."""
    kind = p.suffix.lower()
    if kind == ".pdf":
        from core import pdf_ocr, pdf_text
        texts = pdf_text.pages(p)
        scans = [i for i, t in enumerate(texts, 1) if len(t.strip()) < 5]
        if scans:
            from pypdf import PdfReader
            doc = PdfReader(str(p))
            if doc.is_encrypted:
                doc.decrypt("")
            scans = [i for i in scans[:4 * MAX_SCANS] if _has_picture(doc.pages[i - 1])]
        seen = pdf_ocr.read(p, scans[:MAX_SCANS])
        for i, t in enumerate(texts, 1):
            yield (f"sayfa {i} ({pdf_ocr.MARK})", seen[i]) if seen.get(i, "").strip() else (f"sayfa {i}", t)
    elif kind == ".docx":
        _check_zip(p)
        from docx import Document
        doc, head, part = Document(str(p)), "başlangıç", []
        for par in doc.paragraphs:
            if par.style is not None and str(par.style.name).lower().startswith(("heading", "başlık", "title")) and par.text.strip():
                yield f"bölüm: {head}", "\n".join(part)
                head, part = par.text.strip()[:80], []
            part.append(par.text)
        yield f"bölüm: {head}", "\n".join(part)
        for i, table in enumerate(doc.tables, 1):
            yield f"tablo {i}", "\n".join(" | ".join(c.text for c in row.cells) for row in table.rows)
    elif kind == ".xlsx":
        _check_zip(p)
        from openpyxl import load_workbook
        book = load_workbook(p, read_only=True, data_only=True)
        try:
            for sheet in book.worksheets:
                rows = (" | ".join(str(v) for v in row if v is not None) for row in sheet.iter_rows(values_only=True))
                yield f"sayfa: {sheet.title}", "\n".join(r for r in rows if r)
        finally:
            book.close()
    elif kind == ".pptx":
        _check_zip(p)
        from pptx import Presentation
        for i, slide in enumerate(Presentation(str(p)).slides, 1):
            yield f"slayt {i}", "\n".join(s.text_frame.text for s in slide.shapes if s.has_text_frame)
    elif kind in (".html", ".htm"):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(_plain(p), "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        yield "metin", soup.get_text("\n")
    elif kind == ".rtf":
        yield "metin", re.sub(r"\\'[0-9a-f]{2}|\\[a-z]+-?\d* ?|[{}]", " ", _plain(p))
    else:
        yield "metin", _plain(p)


def _pieces(text: str):
    """Cut at line or sentence ends, about PIECE characters each."""
    text = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", text)).strip()
    while text:
        if len(text) <= PIECE:
            yield text
            return
        cut = max(text.rfind("\n", PIECE // 2, PIECE), text.rfind(". ", PIECE // 2, PIECE) + 1)
        cut = cut if cut > 0 else PIECE
        yield text[:cut].strip()
        text = text[cut:].strip()


# ── the index ─────────────────────────────────────────────────────────────────
def _forget(db, file_id: int) -> None:
    db.execute("DELETE FROM words WHERE rowid IN (SELECT id FROM pieces WHERE file=?)", (file_id,))
    db.execute("DELETE FROM pieces WHERE file=?", (file_id,))
    db.execute("DELETE FROM files WHERE id=?", (file_id,))


def refresh(roots: list[Path] | None = None, stop=None) -> dict:
    """Read what is new or changed, drop what is gone. One bad file never stops the rest."""
    roots = folders() if roots is None else roots
    out = {"read": 0, "kept": 0, "gone": 0, "bad": 0}
    with closing(_open()) as db:
        known = {p: (i, s, n) for i, p, s, n in db.execute("SELECT id,path,stamp,note FROM files")}
        from core import pdf_ocr
        eyes = pdf_ocr.available()
        for p in _files(roots):
            if stop is not None and stop.is_set():
                return out                                         # stopped half way: nothing not yet seen counts as gone
            try:
                st = p.stat()
            except OSError as exc:
                _swallowed(exc)
                continue
            old, stamp = known.pop(str(p), None), f"{st.st_mtime_ns}:{st.st_size}"
            if old and old[1] == stamp and not (eyes and old[2] == UNREAD):      # a scan passed over before this computer could read one
                out["kept"] += 1
                continue
            note, rows, size = "", [], 0
            try:
                if st.st_size > MAX_FILE:
                    raise ValueError("çok büyük")
                for place, text in read(p):
                    size += len(text)
                    rows += [(place, t) for t in _pieces(text.replace("\x00", ""))]
                    if size > MAX_CHARS:
                        note = "yalnız baş tarafı okundu"
                        break
                if not rows:
                    note = UNREAD if not eyes else "yazı yok; taranmış sayfa da okunamadı"
            except Exception as exc:
                note, rows = f"okunamadı: {str(exc)[:80] or type(exc).__name__}", []
                out["bad"] += 1
            with db:
                if old:
                    _forget(db, old[0])
                fid = db.execute("INSERT INTO files(path,stamp,note,pieces) VALUES(?,?,?,?)", (str(p), stamp, note, len(rows))).lastrowid
                name = fold(p.stem.replace("_", " ").replace("-", " "))
                for place, text in rows:
                    rid = db.execute("INSERT INTO pieces(file,place,text) VALUES(?,?,?)", (fid, place, text)).lastrowid
                    db.execute("INSERT INTO words(rowid,folded) VALUES(?,?)", (rid, f"{name} {fold(text)}"))
            out["read"] += 1
        # A drive that is not plugged in is not a deleted folder: its files stay in the index.
        away = [r for r in roots if not r.is_dir()]
        for p, (i, _s, _n) in known.items():
            if any(Path(p).is_relative_to(r) for r in away):
                continue
            with db:
                _forget(db, i)
            out["gone"] += 1
    return out


def start_refresh(force: bool = False, done=None) -> bool:
    """In the background, one at a time. False when it runs already or was done a moment ago."""
    with _lock:
        if _state["running"] or (not force and time.monotonic() - _state["at"] < STALE and _state["at"]):
            return False
        _state["running"] = True

    def work():
        from core import jobs
        stop = threading.Event()
        res = None
        try:
            with jobs.running("Belgeler okunuyor", cancel=stop.set):
                res = refresh(stop=stop)
            _state["note"] = ""
        except Exception as exc:
            _state["note"] = f"dizin yenilenemedi: {str(exc)[:120]}"
            _swallowed(exc)
        finally:
            _state.update(running=False, at=time.monotonic())
        if done is not None:
            done(res)
    threading.Thread(target=work, daemon=True, name="friday-library").start()
    return True


def status() -> dict:
    with closing(_open()) as db:
        files, pieces = db.execute("SELECT COUNT(*),COALESCE(SUM(pieces),0) FROM files").fetchone()
        silent = db.execute("SELECT path,note FROM files WHERE note<>'' ORDER BY path").fetchall()
    return {"files": files, "pieces": pieces, "silent": silent, "running": _state["running"], "note": _state["note"], "folders": folders()}


_COMMON = {"ne", "nedir", "kac", "nasil", "nerede", "hangi", "icin", "ile", "ve", "veya", "bir", "bu", "su", "o", "mi", "mu", "var", "yok", "gore",
           "olan", "olarak", "da", "de", "ki", "bana", "benim", "belge", "belgede", "belgelerimde", "dosya", "dosyada", "yaziyor", "bul", "soyle", "en", "the", "what"}


def _query(question: str, joiner: str) -> str:
    """Turkish piles endings on: 'mesafesinin' also has to find 'mesafesi', so long words match by their beginning."""
    out = []
    for w in re.findall(r"[^\W_]+", fold(question)):
        if w in _COMMON or (len(w) < 2 and not w.isdigit()):
            continue
        stem = w if w.isdigit() or len(w) < 5 else w[:max(4, len(w) - 3)]
        out.append(f'"{stem}"' + ("" if w.isdigit() else "*"))
    return joiner.join(dict.fromkeys(out))


def search(question: str, limit: int = 6, name: str = "") -> list[dict]:
    """[{file, place, text}] best first, at most three passages of one file. All the words when possible, else most of them."""
    if not _query(question, " "):
        return []
    out, per = [], {}
    with closing(_open()) as db:
        for joiner in (" ", " OR "):
            for fpath, place, text in db.execute(
                    "SELECT f.path,p.place,p.text FROM words JOIN pieces p ON p.id=words.rowid JOIN files f ON f.id=p.file "
                    "WHERE words MATCH ? ORDER BY bm25(words) LIMIT 80", (_query(question, joiner),)):
                hit = {"file": fpath, "place": place, "text": text}
                if hit in out or per.get(fpath, 0) >= 3 or (name and fold(name) not in fold(Path(fpath).name)):
                    continue
                per[fpath] = per.get(fpath, 0) + 1
                out.append(hit)
                if len(out) >= limit:
                    return out
            if out:
                break
    return out
