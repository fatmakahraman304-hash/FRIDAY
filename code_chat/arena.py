"""Websites and games made by Arena, in the owner's own Chrome, brought into Kod Ajanı.

Arena's Code mode (core/arena_web.py) lets two strong models build the same request. This module sends the request from the conversation, brings each
result's files down when the page can stand on its own (`bring`), and puts both designs beside the talk, A and B. What cannot be brought down is
shown live from Arena's address, and said to be so. The project keeps `arena.json`: the Arena conversation, so a change goes to the same models, and
the mark of every file that came, so work done here by hand is never written over. No Qt.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

from code_chat import studio
from code_chat.studio import _tool

NAME = "arena_design"
STATE = "arena.json"
MOST_FILES, MOST_BYTES = 80, 25_000_000
TOOL = _tool(NAME, "Baştan istenen web sitesini ya da web oyununu Arena'ya yaptır: iki güçlü model kullanıcının Chrome'unda aynı isteği yapar, ikisi de kullanıcının önünde açılır. Dakikalar sürer. "
             "Yapılmış tasarımda değişiklik için change=true ver; aynı Arena sohbetinde değişir.", ["request"],
             request="Kullanıcının isteği, verdiği bütün ayrıntılarla; change=true ise yalnız değişiklik", kind={"type": "string", "enum": ["site", "game"]},
             who={"type": "string", "enum": ["arena", "gemini"], "description": "gemini yalnız kullanıcı 'Gemini ile yap' derse"}, change={"type": "boolean"})
RULE = ("- Kullanıcı bir web sitesini ya da web oyununu BAŞTAN isterse kendin yazma, arena_design çağır; onun yaptığı tasarımda görünüş değişikliği isterse arena_design change=true. "
        "'Gemini ile yap' derse who=gemini, 'kendin yap' derse kendin yaz. Var olan projeye özellik ekleme, hata düzeltme ve web dışı işler bunun dışındadır. "
        "Arena yapamazsa nedenini söyle ve 'tasarla' yönergesiyle kendin yap.")

_ATTR = re.compile(r"""(\b(?:src|href|poster)\s*=\s*)(["'])([^"']+)\2""", re.I)
_CSS = re.compile(r"""(url\(\s*)(["']?)([^"')]+)\2(\s*\))|(@import\s+)(["'])([^"']+)\6""", re.I)
_JS = re.compile(r"""(\bfrom\s*|\bimport\s*\(?\s*|\bnew\s+URL\(\s*)(["'])((?:\.{1,2}/|/)[^"']+)\2""")
_TEXT = {".html", ".htm", ".css", ".js", ".mjs", ".json", ".svg", ".txt", ".webmanifest", ".xml"}
_KINDS = {"text/html": ".html", "text/css": ".css", "text/javascript": ".js", "application/javascript": ".js", "image/svg+xml": ".svg", "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


class NotWhole(RuntimeError):
    """The page lives only where Arena runs it: why, in Turkish."""


def _get(url: str, host: str, seconds: float = 20) -> tuple[bytes, str]:
    from core.friday_agent import Workspace
    if urlsplit(url).scheme != "https" or urlsplit(url).netloc != host or not Workspace._public_url(url):
        raise NotWhole("adres dışarıya açık değil")

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if urlsplit(newurl).netloc != host or urlsplit(newurl).scheme != "https":
                raise NotWhole("sayfa başka bir adrese yönlendiriyor")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    ask = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 FRIDAY", "Accept": "*/*"})
    with urllib.request.build_opener(Stay).open(ask, timeout=seconds) as r:
        data = r.read(MOST_BYTES + 1)
        return data, (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()


def _place(url: str, first: bool, kind: str) -> str:
    """Where a file of that address stands in the folder."""
    path = unquote(urlsplit(url).path).lstrip("/")
    if first or not path:
        return "index.html"
    parts = [re.sub(r'[<>:"|?*\x00-\x1f\\]', "_", p) for p in PurePosixPath(path).parts if p not in ("..", ".", "/")]
    rel = "/".join(parts) or "dosya"
    return rel if PurePosixPath(rel).suffix else rel + _KINDS.get(kind, "")


def bring(url: str, get=_get) -> dict[str, bytes]:
    """{path: bytes} of a finished page and everything of its own it loads, its addresses made relative. Raises NotWhole."""
    host, first, files, places, todo, size = urlsplit(url).netloc, url, {}, {}, [url], 0
    texts: dict[str, tuple[str, str]] = {}
    while todo:
        at = todo.pop(0)
        if at in places:
            continue
        if len(places) >= MOST_FILES:
            raise NotWhole("çok fazla dosyası var")
        try:
            data, kind = get(at, host)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if at == first:
                raise NotWhole(f"sayfa alınamadı ({str(exc)[:80]})") from None
            places[at] = ""                                  # one that is missing is seen when the page is tried
            continue
        size += len(data)
        if size > MOST_BYTES:
            raise NotWhole("25 MB'tan büyük")
        if at == first and "html" not in kind and b"<html" not in data[:3000].lower():
            raise NotWhole("adres bir sayfa vermiyor")
        rel = _place(at, at == first, kind)
        places[at] = rel
        ext = PurePosixPath(rel).suffix.lower()
        if ext not in _TEXT:
            files[rel] = data
            continue
        text = data.decode("utf-8", "replace")
        if at == first and re.search(r"""["']/(?:@vite|@react-refresh|_next/|__)""", text):
            raise NotWhole("yalnız Arena'nın kendi sunucusunda çalışan bir uygulama")
        texts[rel] = (at, text)
        for use in _uses(text, ext):
            there = urljoin(at, use).split("#")[0]
            if urlsplit(there).netloc == host and urlsplit(there).scheme == "https" and there not in places:
                todo.append(there)
    for rel, (at, text) in texts.items():
        files[rel] = _near(text, PurePosixPath(rel), at, host, places).encode("utf-8")
    return files


def _uses(text: str, ext: str) -> list[str]:
    out = []
    if ext in (".html", ".htm", ".svg"):
        out += [m[3] for m in _ATTR.finditer(text) if not re.match(r"(?:#|data:|mailto:|tel:|javascript:|blob:)", m[3], re.I)]
        out = [u for u in out if PurePosixPath(urlsplit(u).path).suffix.lower() not in ("", ".html", ".htm")]           # other pages are not followed
    if ext in (".html", ".htm", ".css", ".svg"):
        out += [u for m in _CSS.finditer(text) if (u := (m[3] or m[7] or "").strip()) and not u.startswith(("data:", "#"))]
    if ext in (".js", ".mjs", ".html", ".htm"):
        out += [m[3] for m in _JS.finditer(text)]
    return out


def _near(text: str, rel: PurePosixPath, at: str, host: str, places: dict) -> str:
    def to(use: str, script: bool = False) -> str:
        there = urljoin(at, use).split("#")[0]
        if not places.get(there):
            return use
        up = "../" * (len(rel.parts) - 1)
        near = up + places[there]
        return "./" + near if script and not up else near
    ext = rel.suffix.lower()
    if ext in (".html", ".htm", ".svg"):
        text = _ATTR.sub(lambda m: f"{m[1]}{m[2]}{to(m[3])}{m[2]}", text)
    if ext in (".html", ".htm", ".css", ".svg"):
        text = _CSS.sub(lambda m: f"{m[1]}{m[2]}{to(m[3].strip())}{m[2]}{m[4]}" if m[1] else f"{m[5]}{m[6]}{to(m[7])}{m[6]}", text)
    if ext in (".js", ".mjs", ".html", ".htm"):
        text = _JS.sub(lambda m: f"{m[1]}{m[2]}{to(m[3], True)}{m[2]}", text)
    return text


# ── what a project remembers of its Arena designs ────────────────────────────
def read(folder: Path) -> dict:
    try:
        got = json.loads((Path(folder) / STATE).read_text("utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(folder: Path, state: dict) -> None:
    from core.statefile import put_text
    put_text(Path(folder) / STATE, json.dumps(state, ensure_ascii=False, indent=1))


def designs(folder: Path) -> list[dict]:
    """[{letter, url, path}] — path is '' when only Arena's live page is there. Sites from before this module are read too."""
    got, out = read(folder), []
    for letter, url in sorted((got.get("previews") or {}).items()):
        rel = f"tasarim-{letter.lower()}/index.html"
        if re.fullmatch(r"[A-D]", letter) and str(url).startswith("https://"):
            out.append({"letter": letter, "url": str(url), "path": rel if (Path(folder) / rel).is_file() else ""})
    return out


def home(folder: Path) -> Path:
    """The folder whose index.html is the site: the chosen Arena design, or the project itself."""
    folder, got = Path(folder), read(folder)
    for letter in (got.get("pick"), "A", "B"):
        if letter and (folder / f"tasarim-{letter.lower()}" / "index.html").is_file():
            return folder / f"tasarim-{letter.lower()}"
    return folder


def _mark(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def touched(folder: Path, letter: str) -> list[str]:
    """The files of a design that are not as Arena left them."""
    out = []
    for rel, mark in ((read(folder).get("marks") or {}).get(letter) or {}).items():
        p = Path(folder) / rel
        if p.is_file() and _mark(p.read_bytes()) != mark:
            out.append(rel)
    return out


class Arena:
    """The part of a conversation that has Arena, or Gemini in Chrome, make a page. Mixed into engine.Session, whose fields it uses."""

    def pick_design(self, letter: str) -> None:
        got = read(self.folder)
        if letter in (got.get("previews") or {}):
            _write(self.folder, {**got, "pick": letter})

    def _arena(self, ws, args: dict) -> tuple[str, bool]:
        wish, change = str(args.get("request") or "").strip()[:12_000], args.get("change") is True
        kind = "game" if args.get("kind") == "game" else "site"
        item = self._item("tool", tool=NAME, target=" ".join(wish.split())[:300], status="run", output="", diff="", add=0)
        if not wish:
            self._update(item, status="fail", output="istek boş")
            return "Hata: request boş.", True
        if (self.mode == "ask" or self._ruled == "ask") and not self._allowed(item, "edit"):
            return "Kullanıcı bunu reddetti.", False
        self._update(item, status="run")
        try:
            said = (self._by_gemini if args.get("who") == "gemini" else self._by_arena)(ws, item, self._safe(wish), kind, change)
        except (ValueError, OSError) as exc:
            said = f"Hata: {exc}"
        if item["status"] == "run":
            self._update(item, status="fail" if said.startswith("Hata") else "ok")
        return said, True

    def _told(self, item: dict):
        """(what goes on, a sentence for the user): both on the step, the second also in the talk when he has to do something."""
        def stage(text):
            self._state(str(text)[:80])
            self._update(item, output=(item["output"] + "\n" + time.strftime("%H:%M ") + str(text)).strip()[-3000:])

        def say(text):
            stage(text)
            if re.search(r"doğrula|giriş", str(text)):
                self._item("notice", text=str(text))
        return stage, say

    def _by_arena(self, ws, item, wish: str, kind: str, change: bool) -> str:
        from core import arena_web
        stage, say = self._told(item)
        old, stop = read(self.folder), threading.Event()
        where = str(old.get("conversation") or "") if change else ""
        where = where if where.startswith("https://arena.ai/") else ""       # the file may have come with somebody else's project
        if change and not where:
            return "Hata: bu projede Arena'da yapılmış bir tasarım yok. Değişikliği dosyalarda kendin yap."
        pick = str(old.get("pick") or "") if change else ""
        mine = [f for letter in ([pick] if pick else ["A", "B"]) for f in touched(self.folder, letter)] if change else []
        if mine:
            return (f"Hata: {', '.join(mine[:6])} Arena'dan geldikten sonra burada değişmiş; Arena bunu bilmez ve üstüne yazar. "
                    "Bu yüzden Arena'ya gitmedim. İstenen değişikliği bu dosyalarda edit_file ile kendin yap.")
        try:
            ready, why = self._beside(lambda: arena_web.ready(stage))
            if ready:
                got = self._beside(lambda: arena_web.build(arena_web.asked(wish, kind) if not change else wish, conversation=where, say=say, stage=stage, stop=stop))
                ready, why = got["ok"], got.get("note", "")
            if not ready:
                self._item("notice", text=f"Arena yapamadı: {why} Kod Ajanı kendi modelleriyle sürdürüyor.")
                return f"Hata: Arena yapamadı ({why}). Kullanıcıya tek cümleyle söyle, sonra " + ("değişikliği dosyalarda kendin yap." if change else "'tasarla' yönergesini okuyup işi kendin yap.")
            letters = [x for x in got["previews"] if not pick or x == pick] or list(got["previews"])
            rows, marks = [], dict(old.get("marks") or {}) if change else {}
            for letter in letters:
                stage(f"{letter} tasarımının dosyaları alınıyor")
                rows.append(self._bring_down(ws, letter, got["previews"][letter], marks))
        except BaseException:
            stop.set()                                       # Durdur: the waiting in Chrome ends too
            raise
        _write(self.folder, {"name": self.folder.name, "kind": kind, "conversation": got.get("url") or where, "previews": {**(old.get("previews") or {} if change else {}), **got["previews"]},
                             "marks": marks, "pick": pick})
        live = [r["letter"] for r in rows if not r["path"]]
        note = "Arena iki tasarım yaptı. Yanda A ve B arasında geç, beğendiğini seç." if len(rows) > 1 else "Arena'nın tasarımı yanda açık."
        if live:
            why = next(r["why"] for r in rows if not r["path"])
            note += f" {' ve '.join(live)} tasarımının kodu alınamadı ({why}); canlı sayfası Arena'da duruyor."
        self._present(rows[0]["path"], note, [r["picture"] for r in rows if r["picture"]][:1], [], "", variants=[{"letter": r["letter"], "url": r["url"], "path": r["path"], "shot": r["picture"]["id"] if r["picture"] else ""} for r in rows],
                      at=rows[0]["letter"])
        ws.dirty_since_test = False                          # each page that came was opened in a browser before it was kept
        return "Kullanıcıya gösterildi. " + note + " Cevabını bekle; şimdi başka bir şey yapma."

    def _bring_down(self, ws, letter: str, url: str, marks: dict) -> dict:
        """One design's files into the project, when the page really stands without Arena; its picture either way."""
        out, room = {"letter": letter, "url": url, "path": "", "why": "", "picture": None}, Path(tempfile.mkdtemp(prefix="kod-arena-"))
        shelf = None
        try:
            files = {}
            try:
                files = self._beside(lambda: bring(url))
                for rel, data in files.items():
                    p = room / "sayfa" / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(data)
                shelf = studio.Shelf(room / "sayfa")
                shots, bad = self._beside(lambda: studio.look(shelf.url("index.html"), room / "resim"))
                bad = [b for b in bad if re.search(r"boş görünüyor|yüklenmeyen dosya|JavaScript hatası|tam yüklenmedi", b)]
                if bad:
                    raise NotWhole("indirilen kopya tek başına çalışmıyor")
            except NotWhole as exc:
                out["why"], files = str(exc), {}
                try:
                    shots, _bad = self._beside(lambda: studio.look(url, room / "canli"))
                except studio.NoBrowser:
                    shots = []
            except studio.NoBrowser:                         # it cannot be tried here: the live page is the sure one
                out["why"], files, shots = "bu bilgisayarda denenemedi, Chrome gerekiyor", {}, []
            if shots:
                out["picture"] = self.attach(shots[0][1], f"{letter} tasarımı")
                out["picture"].update(shot=True)
            if files:
                base = f"tasarim-{letter.lower()}"
                for rel in ((marks.get(letter)) or {}):      # what the design does not use any more
                    p = self.folder / rel
                    if rel.startswith(base + "/") and rel[len(base) + 1:] not in files and p.is_file():
                        ws._remember_original(p)
                        p.unlink()
                marks[letter] = {}
                for rel, data in files.items():
                    ws.save_bytes(f"{base}/{rel}", data)
                    marks[letter][f"{base}/{rel}"] = _mark(data)
                out["path"] = f"{base}/index.html"
            return out
        finally:
            if shelf is not None:
                shelf.server.shutdown()
                shelf.server.server_close()
            shutil.rmtree(room, ignore_errors=True)

    def _by_gemini(self, ws, item, wish: str, kind: str, change: bool) -> str:
        from core import gemini_web, web_studio
        stage, say = self._told(item)
        page = self.folder / "index.html"
        if page.exists() and not change:
            return "Hata: projede zaten index.html var. Onu değiştirmek için change=true ver ya da kullanıcıya sor."
        current = page.read_text("utf-8", errors="replace") if change and page.is_file() else ""
        stage("Gemini yazıyor (senin Chrome'unda)")
        text = self._beside(lambda: web_studio.write_page({"request": wish, "kind": kind, "language": "Turkish unless the request says otherwise"}, hero=False, current=current, change=wish if current else "",
                                                          ask=lambda p: gemini_web.ask_code(p + web_studio.GEMINI_NOTE, say=say)))
        if not text:
            why = web_studio.last_reply.get("why") or "cevap gelmedi"
            self._item("notice", text=f"Gemini yazamadı: {why}")
            return f"Hata: Gemini yazamadı ({why}). Kullanıcıya söyle, sonra işi kendin yap."
        ws.save_bytes("index.html", text.encode("utf-8"))
        return "index.html yazıldı (Gemini). look_at_page ile bak, sorun varsa düzelt, sonra show_design ile göster."


__all__ = ["Arena", "NAME", "RULE", "TOOL", "bring", "designs", "home", "read", "touched"]
