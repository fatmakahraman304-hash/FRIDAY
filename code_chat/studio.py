"""What Kod Ajanı makes to be looked at or taken away: pages shown beside the talk, files to download, programs kept running, web search and pictures.

    Shelf     one project's pages on 127.0.0.1, so a page works as it will on a real address
    look      opens a page in a hidden browser at desktop and phone width: pictures of it, and what is broken
    App       a development server ("npm run dev") that stays up while the page is looked at
    Studio    the tools of the conversation built on these (engine.Session takes them in)

No Qt here; the screen's side of it is preview.py.
"""
from __future__ import annotations

import atexit
import http.server
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path
from urllib.parse import quote, urlsplit

from core.swallowed import note as _swallowed

PAGES = (".html", ".htm")
SHOWN = (*PAGES, ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf")
WEB = {".html", ".htm", ".css", ".js", ".mjs", ".svg"}
SERVED = {*SHOWN, ".css", ".js", ".mjs", ".json", ".map", ".ico", ".avif", ".bmp", ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm",
          ".wasm", ".glb", ".gltf", ".bin", ".hdr", ".obj", ".mtl", ".stl", ".txt", ".md", ".csv", ".xml", ".webmanifest", ".frag", ".vert", ".glsl"}
OPENED = {".pdf", ".docx", ".xlsx", ".pptx", ".csv", ".txt", ".md", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp3", ".wav", ".mp4", ".webm"}      # shown by their program; none of these runs
LEFT_OUT = {"node_modules", "venv", ".venv", "env", "__pycache__", ".git", ".hg", ".svn"}
MOST_FILES, MOST_BYTES = 20_000, 2_000_000_000


def _secret(rel: str) -> bool:
    from core.code_checks import _SECRET_RE
    return bool(_SECRET_RE.search(rel))


# ── the project's pages on this computer's own address ───────────────────────
class _Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8",
                      ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                      ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".wasm": "application/wasm", ".webp": "image/webp", ".woff2": "font/woff2"}

    def log_message(self, *_a):
        pass

    def send_head(self):
        """Only to this computer's own name (no other site can reach in through a borrowed address), and never a file of keys, a hidden one or source code."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        root = Path(self.directory).resolve()
        path = Path(self.translate_path(self.path)).resolve()
        if path.is_dir():
            path = path / "index.html"
        ok = host in ("127.0.0.1", "localhost") and root in path.parents and path.is_file() and path.suffix.lower() in SERVED
        rel = path.relative_to(root).as_posix() if ok else ""
        if not ok or any(p.startswith(".") for p in rel.split("/")) or _secret(rel):
            self.send_error(404)
            return None
        self.server.given.add(rel)
        return super().send_head()

    def list_directory(self, _path):
        self.send_error(404)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class Shelf:
    def __init__(self, folder: Path):
        self.folder = Path(folder).resolve()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: _Handler(*a, directory=str(self.folder), **k))
        self.server.daemon_threads = True
        self.server.given = set()                            # what was asked for: the proof that a changed script was really loaded
        threading.Thread(target=self.server.serve_forever, daemon=True, name="kod-sayfa").start()

    def url(self, rel: str) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/{quote(str(rel).replace(os.sep, '/'))}"


_shelves: dict[Path, Shelf] = {}
_lock = threading.RLock()


def shelf(folder: Path) -> Shelf:
    folder = Path(folder).resolve()
    with _lock:
        if folder not in _shelves:
            _shelves[folder] = Shelf(folder)
        return _shelves[folder]


# ── a development server that stays up ───────────────────────────────────────
class App:
    ADDRESS = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\]):(\d{2,5})")

    def __init__(self, folder: Path, argv: list[str], env: dict):
        self.folder, self.url = Path(folder), ""
        handle, self._log = tempfile.mkstemp(prefix="kod-uygulama-", suffix=".log")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
        try:
            self.proc = subprocess.Popen(argv, cwd=str(folder), stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT, env=env,
                                         creationflags=flags, start_new_session=os.name != "nt")
        except OSError:
            os.unlink(self._log)
            raise
        finally:
            os.close(handle)

    def said(self) -> str:
        with open(self._log, "rb") as f:                     # its own reader: the program goes on writing at the end
            f.seek(max(0, os.path.getsize(self._log) - 12_000))
            text = f.read().decode("utf-8", "replace")
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)

    def wait(self, seconds: float, check) -> str:
        """Its address once it answers, or ''."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            check()
            found = self.ADDRESS.findall(self.said())
            if found:
                self.url = f"http://localhost:{found[-1]}/"
                return self.url
            if self.proc.poll() is not None:
                return ""
            time.sleep(0.2)
        return ""

    def running(self) -> bool:
        return self.proc.poll() is None

    def stop(self) -> None:
        from core.agent_process import _kill_tree
        _kill_tree(self.proc)
        try:
            Path(self._log).unlink(missing_ok=True)
        except OSError as exc:
            _swallowed(exc)


_apps: dict[Path, App] = {}


def stop_app(folder: Path) -> None:
    with _lock:
        app = _apps.pop(Path(folder).resolve(), None)
    if app is not None:
        app.stop()


def app_of(folder: Path) -> App | None:
    with _lock:
        app = _apps.get(Path(folder).resolve())
    return app if app is not None and app.running() else None


def stop_apps() -> None:
    for folder in list(_apps):
        stop_app(folder)


atexit.register(stop_apps)


# ── looking at a page ────────────────────────────────────────────────────────
class NoBrowser(RuntimeError):
    pass


def _browser(pw, **more):
    why = ""
    for how in ({}, {"channel": "chrome"}):
        try:
            return pw.chromium.launch(**how, **more)
        except Exception as exc:                             # noqa: BLE001 - the next one is tried, then it is said
            why = str(exc).splitlines()[0][:160] if str(exc) else type(exc).__name__
    raise NoBrowser(why)


def _outside(url: str, home: str) -> bool:
    """May the page being looked at fetch this? Its own address and the open web; nothing else on this computer or its network."""
    from core.friday_agent import Workspace
    u = urlsplit(url)
    return u.scheme not in ("http", "https", "ws", "wss") or f"{u.hostname}:{u.port}" == home or Workspace._public_url(url)


_MEASURE = r"""() => {
  const wide = document.documentElement.scrollWidth - window.innerWidth, out = [];
  if (wide > 4) for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect();
    if (r.right > window.innerWidth + 4 && r.width && !(e.parentElement && e.parentElement.getBoundingClientRect().right > window.innerWidth + 4)) {
      out.push(e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\s+/)[0] : ''));
      if (out.length > 3) break;
    }
  }
  const b = document.body;
  const seen = !!b && ((b.innerText || '').trim().length > 0 || !!b.querySelector('canvas, svg, img, video, input, button, iframe'));
  return {wide, out, seen, high: document.documentElement.scrollHeight,
          broken: [...document.images].filter(i => i.complete && !i.naturalWidth && i.src).map(i => i.getAttribute('src').slice(0, 80)).slice(0, 5)};
}"""


def look(url: str, room: Path, seconds: float = 30) -> tuple[list[tuple[str, Path]], list[str]]:
    """([(what, picture)], problems). Raises NoBrowser when there is nothing to look with."""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise NoBrowser("playwright kurulu değil") from None
    room.mkdir(parents=True, exist_ok=True)
    pictures, problems = [], []
    home = f"{urlsplit(url).hostname}:{urlsplit(url).port}"

    def tell(text: str) -> None:
        if text not in problems and len(problems) < 12:
            problems.append(text)
    with sync_playwright() as pw:
        b = _browser(pw)
        try:
            for w, h, what in ((1280, 800, "masaüstü"), (390, 844, "telefon")):
                page = b.new_page(viewport={"width": w, "height": h})
                page.on("pageerror", lambda e: tell(f"JavaScript hatası: {str(e)[:240]}"))
                page.on("console", lambda m: tell(f"konsol hatası: {m.text[:240]}") if m.type == "error" and "Failed to load resource" not in m.text else None)
                page.on("response", lambda r: tell(f"yüklenmeyen dosya ({r.status}): {r.url[:160]}") if r.status >= 400 and not r.url.endswith("/favicon.ico") else None)
                page.on("dialog", lambda d: d.dismiss())
                page.route("**/*", lambda route: route.continue_() if _outside(route.request.url, home) else route.abort())
                try:
                    page.goto(url, wait_until="load", timeout=seconds * 1000)
                except Error as exc:
                    tell(f"{what}: sayfa tam yüklenmedi: {str(exc).splitlines()[0][:160]}")
                page.wait_for_timeout(700)
                got = page.evaluate(_MEASURE)
                if not got["seen"]:
                    tell(f"{what}: sayfa boş görünüyor")
                if got["wide"] > 4:
                    tell(f"{what}: sayfa {got['wide']} px yana taşıyor" + (f" ({', '.join(got['out'])})" if got["out"] else ""))
                for src in got["broken"]:
                    tell(f"görünmeyen resim: {src}")
                shot = room / f"{what}.png"
                page.screenshot(path=str(shot))
                pictures.append((what, shot))
                if w > 500 and got["high"] > h * 1.3:        # the rest of a long page, scrolled first so what appears on the way is there
                    high = min(got["high"], 3200)
                    page.evaluate("async to => { for (let y = 0; y < to; y += 500) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 90)); } window.scrollTo(0, 0); }", high)
                    page.wait_for_timeout(300)
                    shot = room / "bütün sayfa.png"
                    page.screenshot(path=str(shot), full_page=True, clip={"x": 0, "y": 0, "width": w, "height": high})
                    pictures.append(("bütün sayfa", shot))
                page.close()
        finally:
            b.close()
    return pictures, problems


_PARTS = """() => [...document.querySelectorAll('button,a[href],input,select,textarea,[role=button],[onclick]')].filter(e => e.offsetParent !== null).slice(0, 80).map(e => {
  const l = e.labels && e.labels[0] ? e.labels[0].innerText : '';
  return `${e.tagName.toLowerCase()}${e.type ? '[' + e.type + ']' : ''}${e.id ? '#' + e.id : ''} “${(e.innerText || l || e.placeholder || e.getAttribute('aria-label') || e.name || '').trim().slice(0, 60)}”`; })"""


def use(url: str, steps: list[dict], room: Path, seconds: float = 90, show: bool = False) -> tuple[list[str], list[str], Path]:
    """Do these things on the page like a person. (what happened at each step, faults, a picture of the end). It stops at the first step that fails."""
    from playwright.sync_api import Error, sync_playwright
    room.mkdir(parents=True, exist_ok=True)
    said, faults, home, shot = [], [], f"{urlsplit(url).hostname}:{urlsplit(url).port}", room / "sonuç.png"
    end = time.monotonic() + seconds

    def tell(text):
        if text not in faults and len(faults) < 12:
            faults.append(text)
    with sync_playwright() as pw:
        b = _browser(pw, **({"headless": False, "slow_mo": 450} if show else {}))
        try:
            page = b.new_page(viewport={"width": 1280, "height": 800})
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: tell(f"JavaScript hatası: {str(e)[:240]}"))
            page.on("console", lambda m: tell(f"konsol hatası: {m.text[:240]}") if m.type == "error" and "Failed to load resource" not in m.text else None)
            page.on("response", lambda r: tell(f"ağ hatası ({r.status}): {r.request.method} {r.url[:160]}") if r.status >= 400 and not r.url.endswith("/favicon.ico") else None)
            page.on("requestfailed", lambda r: tell(f"ulaşılamadı: {r.method} {r.url[:160]}") if _outside(r.url, home) else None)
            page.on("dialog", lambda d: (said.append(f"sayfa sordu: “{d.message[:200]}”, tamam dendi"), d.accept()))
            page.route("**/*", lambda route: route.continue_() if _outside(route.request.url, home) else route.abort())
            page.goto(url, wait_until="load", timeout=30_000)
            page.wait_for_timeout(300)

            def find(on):
                if re.match(r"[#.\[]|\w+[#.\[>]", on):
                    return page.locator(on).first
                for got in (page.get_by_role("button", name=on), page.get_by_role("link", name=on), page.get_by_label(on), page.get_by_placeholder(on), page.get_by_role("textbox", name=on), page.get_by_text(on)):
                    if got.count():
                        return got.first
                return page.locator(on).first
            if not steps:
                said += ["Sayfadaki düğme, bağlantı ve alanlar:"] + (page.evaluate(_PARTS) or ["hiç yok"])
            for n, step in enumerate(steps[:40], 1):
                do, on, value = str(step.get("do") or ""), str(step.get("on") or ""), str(step.get("value") or "")
                try:
                    if time.monotonic() > end:
                        raise Error("süre doldu")
                    if do in ("click", "see", "gone") and not (on or value).strip() or do == "fill" and not on.strip() or do == "press" and not value.strip():
                        raise Error("neye uygulanacağı yazılmamış; on (düğme ya da alan) ve value (yazı) alanlarını doldur")      # an empty name would fit anything, and prove nothing
                    if do == "click":
                        find(on or value).click()
                    elif do == "fill":
                        at = find(on)
                        kind = at.evaluate("e => e.tagName + ':' + (e.type || '')")
                        at.select_option(value) if kind.startswith("SELECT") else at.set_checked(value.lower() not in ("", "false", "hayır", "0")) if kind in ("INPUT:checkbox", "INPUT:radio") else at.fill(value)
                    elif do == "press":
                        find(on).press(value) if on else page.keyboard.press(value)
                    elif do in ("see", "gone"):
                        page.get_by_text(value or on).first.wait_for(state="visible" if do == "see" else "hidden")
                    elif do == "wait":
                        page.wait_for_timeout(min(5000, int(re.sub(r"\D", "", value) or 500)))
                    else:
                        raise Error("bilinmeyen adım; click, fill, press, see, gone ya da wait yaz")
                    page.wait_for_timeout(120)
                    said.append(f"{n}. {do} {on or value}: oldu")
                except Error as exc:
                    said.append(f"{n}. {do} {on or value}: OLMADI ({str(exc).splitlines()[0][:200]})")
                    faults.append(f"{n}. adım olmadı")
                    break
            page.screenshot(path=str(shot))
        finally:
            b.close()
    return said, faults, shot


def print_page(url: str, kind: str) -> bytes:
    """The page as a PDF or a picture of its whole length."""
    from playwright.sync_api import sync_playwright
    home = f"{urlsplit(url).hostname}:{urlsplit(url).port}"
    with sync_playwright() as pw:
        b = _browser(pw)
        try:
            page = b.new_page(viewport={"width": 1280, "height": 800})
            page.route("**/*", lambda route: route.continue_() if _outside(route.request.url, home) else route.abort())
            page.goto(url, wait_until="load", timeout=30_000)
            page.wait_for_timeout(500)
            return page.pdf(print_background=True, prefer_css_page_size=True) if kind == ".pdf" else page.screenshot(full_page=True)
        finally:
            b.close()


def main_page(folder: Path, changed) -> str:
    """The page these changed files belong to, or '' when none of them can be opened as it is."""
    folder = Path(folder)
    web = [Path(p) for p in changed if Path(p).suffix.lower() in WEB and (folder / p).is_file()]
    pages = [p for p in web if p.suffix.lower() in PAGES]
    pages.sort(key=lambda p: (p.name.lower() != "index.html", len(p.parts), -(folder / p).stat().st_mtime))
    if not pages and any(p.suffix.lower() != ".svg" for p in web):
        for p in web:
            pages += [d / "index.html" for d in p.parents if (folder / d / "index.html").is_file()][:1]
    for p in pages:
        text = (folder / p).read_text(encoding="utf-8", errors="replace")
        if "{%" in text or "{{" in text and "<script" not in text or re.search(r"src=[\"'][^\"']+\.(?:jsx|tsx|ts)[\"']", text) or "<body" not in text.lower() and "<html" not in text.lower():
            continue                                         # a template, or a source that must be built first
        return p.as_posix()
    return ""


# ── taking things away ───────────────────────────────────────────────────────
def downloads() -> Path:
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                got = Path(os.path.expandvars(winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")[0]))
            if got.is_dir():
                return got
        except OSError as exc:
            _swallowed(exc)
    return next((p for p in (Path.home() / "Downloads", Path.home() / "İndirilenler") if p.is_dir()), Path.home() / "Downloads")


def _free(to: Path) -> Path:
    n, first = 1, to
    while to.exists():
        n += 1
        to = first.with_name(f"{first.stem} ({n}){first.suffix}")
    return to


def carried(folder: Path):
    """The files of a folder that belong in a package: no keys, nothing hidden, nothing that is installed again."""
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in LEFT_OUT and not d.startswith("."))
        for f in sorted(files):
            p = Path(root) / f
            rel = p.relative_to(folder).as_posix()
            if not p.is_symlink() and not f.startswith(".") and not _secret(rel):
                yield p, rel


def take_away(source: Path, to: Path | None = None) -> Path:
    """Copy a file, or a folder as .zip, into Downloads; nothing there is written over. Raises OSError with the reason."""
    source, to = Path(source), Path(to) if to else downloads()
    to.mkdir(parents=True, exist_ok=True)
    if source.is_file():
        out = _free(to / source.name)
        part = out.with_name(out.name + ".yaziliyor")
        try:
            shutil.copyfile(source, part)
            os.replace(part, out)
        finally:
            part.unlink(missing_ok=True)
        return out
    out = _free(to / f"{source.name}.zip")
    part, n, size = out.with_name(out.name + ".yaziliyor"), 0, 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for p, rel in carried(source):
                n, size = n + 1, size + p.stat().st_size
                if n > MOST_FILES or size > MOST_BYTES:
                    raise OSError("klasör paketlenemeyecek kadar büyük")
                z.write(p, f"{source.name}/{rel}")
        if not n:
            raise OSError("klasörde indirilecek dosya yok")
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out


# ── the tools ────────────────────────────────────────────────────────────────
def _tool(name, about, needed=(), /, **fields):
    return {"name": name, "description": about, "parameters": {"type": "object", "properties": {k: v if isinstance(v, dict) else {"type": "string", "description": v}
                                                                                               for k, v in fields.items()}, "required": list(needed)}}


_TEXTS = {"type": "array", "items": {"type": "string"}}
TOOLS = [
    _tool("web_search", "İnternette ara: güncel bilgi, kütüphane sürümü, hata çözümü. Bir sayfanın tamamı için sonra fetch_url kullan.", ["query"], query="Aranacak sözler"),
    _tool("look_at_page", "Yaptığın sayfayı gizli bir tarayıcıda aç: masaüstü ve telefon görüntüsünü gör, JavaScript hatalarını, yana taşmayı, açılmayan dosyaları öğren. "
          "Kullanıcıya göstermeden önce kendi işini bununla denetle.", path="Projedeki .html ya da .svg yolu; çalışan uygulama için boş bırak"),
    _tool("try_page", "Sayfayı gizli tarayıcıda kullanarak dene: tıkla, form doldur, tuşa bas, sonuç yazısını kontrol et. Düğme ve formların gerçekten çalıştığını bununla kanıtla. steps boşsa sayfadaki düğme, bağlantı ve alanları listeler.", ["steps"],
          path="Projedeki .html; çalışan uygulama için boş bırak", show={"type": "boolean", "description": "true: kullanıcı izlesin diye görünür pencerede, yavaşça"},
          steps={"type": "array", "items": {"type": "object", "properties": {"do": {"type": "string", "enum": ["click", "fill", "press", "see", "gone", "wait"]}, "on": {"type": "string", "description": "Üstündeki yazı, etiketi ya da CSS seçicisi"},
                                                                            "value": {"type": "string", "description": "fill için metin, press için tuş, see/gone için beklenen yazı"}}, "required": ["do"]}}),
    _tool("show_design", "Bir tasarımı (.html, .svg, .png, .jpg, .pdf) kullanıcıya sohbetin yanında göster ve beğenip beğenmediğini sor. Turun burada biter; cevabı yeni mesajla gelir. "
          "Büyük işlerde önce tasarımı göster, beğenilince kalanını yap.", ["note"], path="Dosya yolu; çalışan uygulama için boş bırak", note="Tek cümle: ne gösterdiğin"),
    _tool("start_app", "Geliştirme sunucusunu başlat ve açık tut (npm run dev, python app.py gibi). Adresi çıkınca look_at_page ve show_design path verilmeden onu gösterir.", ["command"],
          command="Komut"),
    _tool("stop_app", "start_app ile başlatılanı kapat."),
    _tool("deliver", "Bitmiş dosya ya da klasörü kullanıcıya indirilebilir olarak ver (klasör .zip olur). Belge, tablo, sunum, resim, program: kullanıcının alacağı her şey için.", ["paths"],
          paths=_TEXTS, note="Kısa açıklama"),
    _tool("export_page", "Bir .html sayfasını PDF ya da PNG dosyası yap.", ["path", "out"], path="Sayfa", out="Yeni dosya: .pdf ya da .png"),
    _tool("make_image", "Tarife göre resim çiz ve projeye koy.", ["prompt", "path"], prompt="Ayrıntılı tarif; içinde yazı isteme", path=".png ya da .jpg yolu", aspect="1:1, 16:9, 9:16, 4:3, 3:4"),
    _tool("ask_user", "Yalnız cevabı işi değiştirecekse sor: seçenekler düğme olarak çıkar, kullanıcı kendi cevabını da yazabilir. Turun burada biter.", ["question", "options"],
          question="Tek soru", options=_TEXTS),
    _tool("delete_file", "Projeden bir dosya sil (geri alınabilir).", ["path"], path="Dosya"),
    _tool("move_file", "Projede bir dosyayı taşı ya da adını değiştir.", ["path", "to"], path="Şimdiki yol", to="Yeni yol"),
]
NAMES = {t["name"] for t in TOOLS}
LOOKS = {"web_search", "ask_user"}                           # allowed in plan mode too

LIKED = "Beğendim, devam et."
AGAIN = "Bu tasarımı beğenmedim. Baştan, öncekine benzemeyen yeni bir tasarım yap ve yeniden göster."
JUDGE = ("Araç çağırma, yalnız yaz. Bu, bir sayfanın ekran görüntüsü. Onu düzeltecek ama göremeyen birine anlat: yerleşim, renkler, yazıların okunurluğu; üst üste binen, kesilen, "
         "taşan, boş kalan, hizasız ya da soluk duran her yeri tek tek yaz. Kusur yoksa bunu söyle.\n")


class Studio:
    """The part of a conversation that shows and hands over. Mixed into engine.Session, whose fields it uses."""

    code_kinds: set = set()

    def _new_turn(self) -> None:
        self._shown = self._over = self._reviewed = self._summed = False
        self._sent_back, self._seen_at, self._pictures, self._eyes = 0, {}, None, False

    def _beside(self, fn):
        """Run fn on its own thread so Durdur works at once."""
        box, ready = {}, threading.Event()

        def go():
            try:
                box["got"] = fn()
            except BaseException as exc:                     # noqa: BLE001 - raised again below
                box["error"] = exc
            ready.set()
        threading.Thread(target=go, daemon=True, name="kod-yan-is").start()
        while not ready.wait(0.1):
            self._check()
        self._check()
        if "error" in box:
            raise box["error"]
        return box["got"]

    def _studio(self, ws, name: str, args: dict) -> tuple[str, bool]:
        """(result for the model, False when the user said no)"""
        text = lambda k: str(args.get(k) or "").strip()                                   # noqa: E731
        listed = lambda k: [str(x) for x in args[k]] if isinstance(args.get(k), list) else [text(k)] if text(k) else []    # noqa: E731
        self._steps = args.get("steps") if isinstance(args.get("steps"), list) else []
        self._show = args.get("show") is True
        target = {"deliver": ", ".join(listed("paths")), "ask_user": text("question"), "move_file": f"{text('path')} → {text('to')}",
                  "make_image": text("path"), "export_page": text("out")}.get(name) or text("query") or text("command") or text("path") or "çalışan uygulama"
        item = self._item("tool", tool=name, target=target, status="run", output="", diff="", add=0)
        self._state({"web_search": "İnternette arıyor", "look_at_page": "Sayfaya bakıyor", "show_design": "Tasarımı hazırlıyor", "try_page": "Sayfayı deniyor", "start_app": "Uygulamayı başlatıyor",
                     "make_image": "Resim çiziyor", "export_page": "Dosyayı hazırlıyor"}.get(name, "Çalışıyor"))
        try:
            said, ok = getattr(self, "_do_" + name)(ws, item, text, listed)
        except (ValueError, OSError, NoBrowser) as exc:
            said, ok = f"Hata: {exc}", True
        if item["status"] in ("run", "ask"):
            self._update(item, status="fail" if said.startswith("Hata") else "ok", output=said[:6000] if name in ("web_search", "look_at_page", "start_app", "try_page") or said.startswith("Hata") else "")
        return said, ok

    # ── each tool ─────────────────────────────────────────────────────────
    def _do_web_search(self, _ws, _item, text, _listed):
        from actions.web_search import web_search
        return self._beside(lambda: str(web_search({"query": text("query")})))[:14_000], True

    def _address(self, ws, path: str) -> str:
        if not path:
            app = app_of(self.folder)
            if app is None:
                raise ValueError("path ver ya da önce start_app ile uygulamayı başlat.")
            return app.url
        p = ws._path(path)
        if not p.is_file() or p.suffix.lower() not in SHOWN:
            raise ValueError(f"{path} gösterilebilecek bir dosya değil ({', '.join(SHOWN)}).")
        return shelf(self.folder).url(p.relative_to(self.folder).as_posix())

    def _examine(self, ws, path: str) -> tuple[list[dict], list[str], str]:
        """(pictures kept with the conversation, problems, why it could not be looked at)"""
        url = self._address(ws, path)
        if path and Path(path).suffix.lower() not in (*PAGES, ".svg"):
            return [], [], ""
        room, own = self._room() / ("." + uuid.uuid4().hex), None
        if path:
            own = shelf(self.folder).server
            own.given.clear()
        try:
            try:
                pictures, problems = self._beside(lambda: look(url, room))
            except NoBrowser as exc:
                return [], [], str(exc)
            shots = []
            for what, picture in pictures:
                got = self.attach(picture, f"{what} görüntüsü")
                got.update(shot=True)
                shots.append(got)
        finally:
            shutil.rmtree(room, ignore_errors=True)
        scripts = {p for p in ws.changed if Path(p).suffix.lower() in (".js", ".mjs")}
        others = {p for p in ws.changed if Path(p).suffix.lower() in self.code_kinds} - scripts
        if own is not None and not problems and not others and scripts <= own.given:
            ws.dirty_since_test = False                      # it ran, in a browser, without an error
        self._seen_at = dict(self._marks(ws))
        return shots, problems, ""

    def _marks(self, ws) -> dict:
        return {p: (self.folder / p).stat().st_mtime_ns for p in ws.changed if Path(p).suffix.lower() in WEB and (self.folder / p).is_file()}

    def _hand_pictures(self, shots: list[dict], words: str) -> None:
        """The model sees its own page after this step's results. Older pictures of it go: they would be sent again with every request."""
        from code_chat.wire import PICTURE
        for h in self.history:
            if h["role"] == "user" and "[Otomatik görüntü]" in h["text"]:
                h["text"] = PICTURE.sub("(eski görüntü)", h["text"])
        self._pictures = {"role": "user", "text": "[Otomatik görüntü] " + words + "\n" + "\n".join(f"{s['name']}:\n[[gorsel:{s['id']}]]" for s in shots)}

    def _do_look_at_page(self, ws, _item, text, _listed):
        shots, problems, why = self._examine(ws, text("path"))
        if why:
            return f"Hata: sayfaya bakılamadı ({why}).", True
        if shots:
            self._hand_pictures(shots, "Sayfanın şu anki hâli. Bir tasarımcı gözüyle bak: hiyerarşi, boşluk, hizalama, okunurluk, telefon görünümü. Kusur varsa düzelt.")
        return ("Bulunan sorunlar:\n- " + "\n- ".join(problems) if problems else "Ölçülen bir sorun yok; görüntüler aşağıda."), True

    def _do_try_page(self, ws, _item, text, _listed):
        url, room = self._address(ws, text("path")), self._room() / ("." + uuid.uuid4().hex)
        steps, show = [s for s in self._steps if isinstance(s, dict)], self._show
        try:
            said, faults, shot = self._beside(lambda: use(url, steps, room, show=show))
            got = self.attach(shot, "deneme sonrası görüntü")
            got.update(shot=True)
        finally:
            shutil.rmtree(room, ignore_errors=True)
        if self._eyes:
            self._hand_pictures([got], "Adımlardan sonra sayfa böyle görünüyor.")
        return ("Hata: deneme geçmedi.\n" if faults else "") + "\n".join(said) + ("\nSorunlar:\n- " + "\n- ".join(faults) if faults else "\nHata görülmedi." if steps else ""), True

    def _do_show_design(self, ws, item, text, _listed):
        path = text("path")
        shots, problems, why = self._examine(ws, path)
        if problems and self._sent_back < 2:
            self._sent_back += 1
            self._hand_pictures(shots, "Kullanıcıya gösterilmedi; önce bunlar düzelecek.")
            self._update(item, status="fail", output="\n".join(problems))
            return "Gösterilmedi, önce düzelt:\n- " + "\n- ".join(problems), True
        self._present(path, text("note"), shots, problems, why)
        return "Kullanıcıya gösterildi. Cevabını bekle; şimdi başka bir şey yapma.", True

    def _present(self, path: str, note: str, shots: list[dict], problems: list[str], why: str = "", **more) -> None:
        self._answered()
        self._item("design", path=path, note=note, shot=shots[0]["id"] if shots else "", problems=problems, unseen=why, **more)
        self._shown = self._over = True

    def _answered(self) -> None:
        """Only the newest design or question is asked about, and only until the user has spoken."""
        for i in self.items:
            if i["kind"] in ("design", "choice") and not i.get("past"):
                self._update(i, past=True)

    def _do_start_app(self, ws, item, text, _listed):
        command = text("command")
        got = ws._commands(command)
        why = "" if len(got) == 1 and got[0][0].lower() not in ("git", "gh") else "tek bir geliştirme sunucusu komutu ver"
        why = why or ws.outside(command)
        if why:
            raise ValueError(why)
        programs = {" ".join(got[0][:3]).lower()}
        if self.mode != "full" and not programs <= self._always and not self._allowed(item, "run", programs):
            return "Kullanıcı bunu başlatmayı reddetti.", False
        self._update(item, status="run")
        stop_app(self.folder)
        app = App(self.folder, [ws._resolve_python(got[0][0]), *got[0][1:]], ws.child_env())
        try:
            url = app.wait(90, self._check)
        except BaseException:
            app.stop()
            raise
        said = app.said()[-4000:]
        if not url:
            app.stop()
            raise ValueError(f"Uygulama bir adres vermedi.\n{said}")
        with _lock:
            _apps[self.folder] = app
        return f"Çalışıyor: {url}\n{said}", True

    def _do_stop_app(self, _ws, _item, _text, _listed):
        stop_app(self.folder)
        return "Kapatıldı.", True

    def _do_deliver(self, ws, _item, text, listed):
        rows = []
        for rel in listed("paths")[:12]:
            p = ws._path(rel)
            if not p.exists():
                raise ValueError(f"{rel} yok; önce oluştur.")
            rel = p.relative_to(self.folder).as_posix()
            if p.is_file() and not p.stat().st_size:
                raise ValueError(f"{rel} boş.")
            rows.append({"path": rel, "folder": p.is_dir(), "size": p.stat().st_size if p.is_file() else sum(f.stat().st_size for f, _r in carried(p))})
        if not rows:
            raise ValueError("paths boş.")
        self._item("files", note=text("note"), given=rows)
        return "Kullanıcının önüne indirilebilir olarak kondu.", True

    def _do_export_page(self, ws, item, text, _listed):
        out = text("out")
        kind = Path(out).suffix.lower()
        if Path(text("path")).suffix.lower() not in PAGES or kind not in (".pdf", ".png"):
            raise ValueError("path bir .html, out bir .pdf ya da .png olmalı.")
        ws._path(out)
        url = self._address(ws, text("path"))
        if (self.mode == "ask" or self._ruled == "ask") and not self._allowed(item, "edit"):
            return "Kullanıcı bunu reddetti.", False
        self._update(item, status="run")
        return ws.save_bytes(out, self._beside(lambda: print_page(url, kind))), True

    def _do_make_image(self, ws, item, text, _listed):
        from io import BytesIO

        from PIL import Image

        from core import image_studio
        kind = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}.get(Path(text("path")).suffix.lower())
        if not kind:
            raise ValueError("path .png, .jpg ya da .webp olmalı.")
        ws._path(text("path"))
        if (self.mode == "ask" or self._ruled == "ask") and not self._allowed(item, "edit"):
            return "Kullanıcı bunu reddetti.", False
        self._update(item, status="run")
        aspect = text("aspect") if text("aspect") in image_studio.ASPECTS else ""
        made, why = self._beside(lambda: image_studio.make(text("prompt"), aspect=aspect))
        if made is None:
            raise ValueError(why)
        out = BytesIO()
        with Image.open(made) as im:
            im.convert("RGB" if kind == "JPEG" else "RGBA").save(out, kind)
            size = im.size
        return f"{ws.save_bytes(text('path'), out.getvalue())} {size[0]}×{size[1]} px.", True

    def _do_ask_user(self, _ws, _item, text, listed):
        options = [" ".join(o.split())[:120] for o in listed("options") if o.strip()][:5]
        if not text("question") or len(options) < 2:
            raise ValueError("question ve en az iki seçenek gerekir.")
        self._item("choice", text=text("question")[:600], options=options)
        self._over = True
        return "Soruldu. Cevabını bekle; şimdi başka bir şey yapma.", True

    def _do_delete_file(self, ws, item, text, _listed):
        p = ws._path(text("path"))
        if not p.is_file():
            raise ValueError(f"{text('path')} bir dosya değil.")
        if (self.mode != "full" or self._ruled == "ask") and not self._allowed(item, "delete"):
            return "Kullanıcı silmeyi reddetti; dosya duruyor.", False
        ws._remember_original(p)
        p.unlink()
        ws.changed.discard(p.relative_to(ws.root).as_posix())
        ws.dirty_since_test = True
        return "Silindi.", True

    def _do_move_file(self, ws, item, text, _listed):
        p, to = ws._path(text("path")), ws._path(text("to"))
        if not p.is_file() or to.exists():
            raise ValueError("Taşınacak dosya yok." if not p.is_file() else f"{text('to')} zaten var.")
        if (self.mode == "ask" or self._ruled == "ask") and not self._allowed(item, "edit"):
            return "Kullanıcı bunu reddetti.", False
        self._update(item, status="run")
        ws._remember_original(p)
        ws._remember_original(to)
        to.parent.mkdir(parents=True, exist_ok=True)
        os.replace(p, to)
        ws.changed.discard(p.relative_to(ws.root).as_posix())
        ws.changed.add(to.relative_to(ws.root).as_posix())
        ws.dirty_since_test = True
        return "Taşındı.", True

    # ── what happens even when the model forgets ──────────────────────────
    def _show_page(self, ws) -> bool:
        """At the end of a turn that changed a page: it is looked at, its faults go back to the model, then the user sees it.
        True when the model has something to put right."""
        marks = self._marks(ws)
        page = main_page(self.folder, marks) if marks and not self._shown else ""
        if not page:
            return False
        self._state("Sayfaya bakıyor")
        first = self._seen_at != marks                       # the model has not seen it in this state
        shots, problems, why = self._examine(ws, page)
        if not why and self._sent_back < 2 and (problems or first and self._eyes and not self._reviewed):
            self._sent_back += bool(problems)
            self._reviewed = True
            self._hand_pictures(shots, f"{page} böyle görünüyor. " + ("Ölçülen sorunlar:\n- " + "\n- ".join(problems) if problems else "Ölçülen bir sorun yok.")
                                + "\nKendi işine tasarımcı gözüyle bak. Gerçek bir kusur varsa düzelt; yoksa araç çağırmadan sonucu kısaca yaz.")
            self.history.append(self._pictures)
            self._pictures = None
            return True
        self._present(page, "", shots, problems, why)
        return False

