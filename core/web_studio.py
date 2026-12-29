"""The sites and games FRIDAY made, and what is known about a good one.

They are made in Kod Ajanı (code_chat/arena.py: Arena, or Gemini when the user says so) and live in ~/Documents/FRIDAY/Web Tasarımları and
Oyunlar. Here: where they are, a page asked of a model until it is whole, the checks before a site is published, and its package.
"""
from __future__ import annotations

import functools
import html.parser
import http.server
import json
import re
import threading
import time
import unicodedata
from pathlib import Path

from core.statefile import put_text

ROOT = Path.home() / "Documents" / "FRIDAY" / "Web Tasarımları"
MODEL_TIMEOUT_MS = 240_000

DESIGN_RULES = """You are a senior web designer and front-end engineer. Produce ONE complete, production-quality
index.html for the brief below.
Hard rules:
- One file: <!doctype html>, <html lang="tr">, <meta charset>, <meta name="viewport" content="width=device-width, initial-scale=1">,
  a <title>, all CSS in one <style>, any JS in one <script> at the end. No frameworks, no build step.
- External requests: ONLY Google Fonts (fonts.googleapis.com / fonts.gstatic.com). No other CDNs, no remote images,
  no analytics, no forms that post anywhere (a form shows a thank-you message in place).
- Images: use "hero.png" if the brief says a hero image exists; otherwise CSS gradients, inline SVG and shapes.
- Real, specific copy in the brief's language — never lorem ipsum, never "Your Company".
- Premium, distinctive design: a clear typographic scale, generous spacing, a defined palette in CSS variables,
  subtle motion (respect prefers-reduced-motion), hover/focus states, accessible contrast, semantic sections.
- Fully responsive: no horizontal scrolling at 390 px wide; a working mobile menu if there is a nav.
- No JavaScript errors.
Reply with the HTML file only."""


GAME_RULES = """You are a senior game designer and HTML5 game programmer. Produce ONE complete, polished,
PLAYABLE browser game as index.html for the brief below.
Hard rules:
- One file: <!doctype html>, <html lang="tr">, <meta charset>, viewport meta, <title>, CSS in one <style>,
  the game in one <script> at the end. Plain JavaScript + <canvas> (2D) — no libraries, no build step,
  no external requests at all (no fonts, images, sounds from the network). Graphics are drawn in code
  (shapes, gradients, particles); sound effects, if any, are made with the Web Audio API in code.
- A real game loop with requestAnimationFrame and delta time; the canvas fills the window and resizes
  (size it on load AND on every 'resize' event; if the window reports 0×0, try again next frame).
- The title screen is drawn at once, before any key is pressed, so the page is never blank.
- A title screen ("Başlamak için Enter / dokun"), the game, a visible score/lives/level HUD, game over and
  restart. Pause on P or Escape.
- Controls: keyboard (arrow keys / WASD, Space) AND touch/mouse, explained on the title screen.
- Real gameplay: goals, increasing difficulty, collisions, feedback (particles, screen shake, flashes).
- Original: no real game's characters, names or logos. Text in the brief's language.
- No JavaScript errors.
Reply with the HTML file only."""

GAMES_ROOT = Path.home() / "Documents" / "FRIDAY" / "Oyunlar"


# ── names, folders, versions ────────────────────────────────────────────────
def slug(text: str) -> str:
    t = str(text or "").translate(str.maketrans("ıİ", "iI"))
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return (t[:48].strip("-") or "site")


def site_dir(name: str, root: Path | None = None) -> Path:
    return (root or ROOT) / slug(name)


def versions(d: Path) -> list[Path]:
    v = sorted((d / ".versions").glob("v*.html"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    return v


def save_version(d: Path, page: str) -> Path:
    vd = d / ".versions"
    vd.mkdir(parents=True, exist_ok=True)
    n = len(versions(d)) + 1
    p = vd / f"v{n}.html"
    p.write_text(page, "utf-8")
    tmp = d / "index.html.tmp"
    tmp.write_text(page, "utf-8")
    tmp.replace(d / "index.html")
    return p


def undo(d: Path) -> bool:
    v = versions(d)
    if len(v) < 2:
        return False
    put_text(d / "index.html", v[-2].read_text("utf-8"))
    v[-1].unlink()                                     # only once the older page is really back
    return True


def list_sites(root: Path | None = None, games: bool = False) -> list[Path]:
    r = root or (GAMES_ROOT if games else ROOT)
    if not r.is_dir():
        return []
    from code_chat import arena
    made = [(p, arena.home(p) / "index.html") for p in r.iterdir() if p.is_dir()]
    made = [(p, i if i.is_file() else p / arena.STATE) for p, i in made if i.is_file() or arena.designs(p)]
    return [p for p, _i in sorted(made, key=lambda x: x[1].stat().st_mtime, reverse=True)]


# ── the model's answer → a page ─────────────────────────────────────────────
_FENCE = re.compile(r"```(?:html|HTML)?\s*(.*?)```", re.S)


def extract_html(reply: str) -> str:
    s = str(reply or "")
    m = _FENCE.search(s)
    if m and "<html" in m.group(1).lower():
        s = m.group(1)
    i = s.lower().find("<!doctype")
    if i < 0:
        i = s.lower().find("<html")
    j = s.lower().rfind("</html>")
    if i < 0 or j < 0:
        return ""
    return s[i:j + len("</html>")].strip() + "\n"


class _Scan(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags: set = set()
        self.viewport = False
        self.remote: list = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.add(tag)
        if tag == "meta" and (a.get("name") or "").lower() == "viewport":
            self.viewport = True
        for key in ("src", "href"):
            v = (a.get(key) or "").strip()
            if v.startswith(("http://", "https://", "//")) and not re.match(
                    r"(https?:)?//fonts\.(googleapis|gstatic)\.com/", v):
                if not (tag == "a" and key == "href"):          # links to other sites are fine
                    self.remote.append(v[:80])


def static_problems(page: str) -> list[str]:
    """Things wrong with a page that need no browser to see."""
    if not page:
        return ["boş sayfa"]
    sc = _Scan()
    try:
        sc.feed(page)
    except Exception as e:
        return [f"HTML okunamadı: {e}"]
    out = []
    for t in ("html", "head", "body", "title"):
        if t not in sc.tags:
            out.append(f"<{t}> yok")
    if not sc.viewport:
        out.append("viewport meta etiketi yok (telefonda bozulur)")
    if sc.remote:
        out.append("izin verilmeyen dış kaynaklar: " + ", ".join(sc.remote[:4]))
    if re.search(r"lorem ipsum", page, re.I):
        out.append("lorem ipsum metni var")
    return out


_JS_CANVAS = r"""
() => {
  const c = [...document.querySelectorAll('canvas')].sort((a, b) => b.width * b.height - a.width * a.height)[0];
  if (!c) return {canvas: false};
  let sig = '', lit = 0;
  try {
    const x = document.createElement('canvas'); x.width = 64; x.height = 36;
    const g = x.getContext('2d'); g.drawImage(c, 0, 0, 64, 36);
    const d = g.getImageData(0, 0, 64, 36).data;
    let h = 0;
    for (let i = 0; i < d.length; i += 4) { const v = d[i] + d[i + 1] + d[i + 2]; h = (h * 31 + v) | 0; if (v > 30) lit++; }
    sig = String(h);
  } catch (e) { sig = 'x'; }
  const r = c.getBoundingClientRect();
  return {canvas: true, w: r.width, h: r.height, sig, lit};
}
"""


def game_check(index: Path, shot: Path | None = None, timeout_s: float = 40) -> tuple[list[str], str]:
    """Play the game for a few seconds in a headless browser: it must draw, move,
    take input and raise no errors. (problems, note)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [], "oyun denetimi yapılamadı (playwright yok)"
    problems: list[str] = []
    try:
        with sync_playwright() as pw:
            try:
                b = pw.chromium.launch()
            except Exception:
                try:
                    b = pw.chromium.launch(channel="chrome")
                except Exception as e:
                    return [], f"oyun denetimi yapılamadı ({str(e)[:80]})"
            try:
                page = b.new_page(viewport={"width": 1280, "height": 720})
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)[:160]))
                page.route(re.compile(r"^https?://"), lambda route: route.abort())
                page.goto(index.as_uri(), wait_until="load", timeout=timeout_s * 1000)
                page.wait_for_timeout(700)
                first = page.evaluate(_JS_CANVAS)
                if not first.get("canvas"):
                    problems.append("oyunda <canvas> yok")
                else:
                    if first.get("w", 0) < 300 or first.get("h", 0) < 200:
                        problems.append("oyun alanı çok küçük (pencereyi doldurmuyor)")
                    for key in ("Enter", "Space"):
                        page.keyboard.press(key)
                        page.wait_for_timeout(250)
                    page.mouse.click(640, 360)
                    for key in ("ArrowRight", "ArrowLeft", "ArrowUp", "KeyD", "Space"):
                        page.keyboard.down(key)
                        page.wait_for_timeout(180)
                        page.keyboard.up(key)
                    page.wait_for_timeout(600)
                    a = page.evaluate(_JS_CANVAS)
                    page.wait_for_timeout(700)
                    z = page.evaluate(_JS_CANVAS)
                    if a.get("lit", 0) < 4 and z.get("lit", 0) < 4:
                        problems.append("ekran boş görünüyor (bir şey çizilmiyor)")
                    if len({first.get("sig"), a.get("sig"), z.get("sig")}) < 2:
                        problems.append("oyun hareket etmiyor (başladıktan sonra görüntü değişmedi)")
                    if shot is not None:
                        page.screenshot(path=str(shot))
                for e in errs:
                    problems.append(f"JavaScript hatası: {e}")
            finally:
                b.close()
    except Exception as e:
        return [], f"oyun denetimi yapılamadı ({str(e)[:80]})"
    return problems, ""


# ── local preview server ────────────────────────────────────────────────────
class _Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8",
                      ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                      ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml"}

    def log_message(self, *a):
        pass

    def send_head(self):
        """Only the sites and games that were opened, only to this computer's own address. The folder above them also holds
        meeting notes and the like, and a page a model wrote runs in here: it must not be able to read them."""
        name = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        path = Path(self.translate_path(self.path)).resolve()
        if name not in ("127.0.0.1", "localhost") or not any(path == d or d in path.parents for d in list(_shown)):
            self.send_error(404)
            return None
        return super().send_head()

    def list_directory(self, path):
        self.send_error(404)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


_srv = {"server": None, "root": None}
_shown: set[Path] = set()                          # the folders url_for() was asked for
_srv_lock = threading.Lock()


class _Parts(html.parser.HTMLParser):
    """What the last look before publishing needs: links, places they point to, pictures, the words for search engines."""

    def __init__(self):
        super().__init__()
        self.ids, self.links, self.files, self.blind, self.lang, self.about, self.title, self._in = set(), [], [], 0, "", "", "", ""

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "").strip() for k, v in attrs}
        self.ids |= {a[k] for k in ("id", "name") if a.get(k)}
        if tag == "html":
            self.lang = a.get("lang", "")
        if tag == "title":
            self._in = "title"
        if tag == "meta" and a.get("name", "").lower() == "description":
            self.about = a.get("content", "")
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
        if tag == "img" and "alt" not in a:
            self.blind += 1
        for v in (a.get("src"), a.get("poster"), a.get("href") if tag == "link" else None):
            if v:
                self.files.append(v)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in = ""

    def handle_data(self, data):
        if self._in:
            self.title += data


def publish_check(d: Path) -> dict:
    """{"wrong": [...], "better": [...], "bytes"}: read from the files alone — dead links, missing pictures, what a phone and a search engine miss."""
    from urllib.parse import unquote
    page = (d / "index.html").read_text("utf-8", errors="replace")
    sc = _Parts()
    sc.feed(page)
    wrong, better = list(static_problems(page)), []
    here = d.resolve()

    def missing(ref: str) -> bool:
        path = unquote(ref.split("#")[0].split("?")[0])
        return bool(path) and not re.match(r"[a-z][a-z0-9+.-]*:|//", ref, re.I) and not (here / path.lstrip("/")).exists()
    gone = list(dict.fromkeys(f for f in sc.files + [x for x in sc.links if not x.startswith("#")] if missing(f)))
    if gone:
        wrong.append("olmayan dosya: " + ", ".join(gone[:5]))
    lost = list(dict.fromkeys(x for x in sc.links if len(x) > 1 and x.startswith("#") and unquote(x[1:]) not in sc.ids and x.lower() != "#top"))
    if lost:
        wrong.append("sayfada olmayan bölüme bağlantı: " + ", ".join(lost[:5]))
    empty = sum(x in ("", "#", "javascript:void(0)", "javascript:;") for x in sc.links)
    if empty:
        wrong.append(f"bir yere gitmeyen {empty} bağlantı")
    sample = sorted(set(re.findall(r"(?:555[ -]?\d{2,3}[ -]?\d{2}[ -]?\d{2}|\b[\w.]+@(?:example|ornek|örnek|domain)\.\w+)", page)))
    if sample:
        wrong.append("örnek iletişim bilgisi kalmış: " + ", ".join(sample[:3]))
    if sc.blind:
        better.append(f"{sc.blind} resmin açıklaması (alt) yok")
    if not sc.lang:
        better.append("sayfanın dili yazılmamış (lang)")
    if not sc.about:
        better.append("arama motoru için açıklama (description) yok")
    if len(" ".join(sc.title.split())) > 65:
        better.append("başlık arama sonucunda kesilecek kadar uzun")
    files = [p for p in site_files(d)]
    heavy = [f"{p.name} ({p.stat().st_size / 1048576:.1f} MB)" for p in files if p.stat().st_size > 1_500_000 and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif")]
    if heavy:
        better.append("yavaş açtıracak büyük resim: " + ", ".join(heavy[:4]))
    return {"wrong": wrong, "better": better, "bytes": sum(p.stat().st_size for p in files)}


def site_files(d: Path) -> list[Path]:
    """What belongs on the server: not the older versions, not FRIDAY's own notes."""
    return sorted(p for p in d.rglob("*") if p.is_file() and not any(x.startswith(".") for x in p.relative_to(d).parts) and p.name not in ("arena.json", "brief.json")
                  and p.suffix not in (".tmp", ".zip"))


def pack(d: Path, name: str = "") -> Path:
    """The site as one .zip to upload to a host; index.html stands at the top of it."""
    import zipfile
    out = (d.parent.parent if name and name != d.name else d.parent) / f"{name or d.name}.zip"
    part = out.with_suffix(".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for p in site_files(d):
                z.write(p, p.relative_to(d).as_posix())
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    return out


def serve(root: Path | None = None) -> str:
    """Base URL of the preview server for `root` (started once, 127.0.0.1 only)."""
    root = Path(root or ROOT)
    root.mkdir(parents=True, exist_ok=True)
    with _srv_lock:
        s = _srv["server"]
        if s is not None and _srv["root"] == root:
            return f"http://127.0.0.1:{s.server_port}"
        if s is not None:
            s.shutdown()
        handler = functools.partial(_Quiet, directory=str(root))
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=s.serve_forever, daemon=True, name="web-studio-preview").start()
        _srv.update(server=s, root=root)
        return f"http://127.0.0.1:{s.server_port}"


def url_for(d: Path, root: Path | None = None) -> str:
    """One preview server for sites and games: it serves the folder above both
    (Documents/FRIDAY), so opening a game never closes a site's preview."""
    from urllib.parse import quote
    d = Path(d)
    _shown.add(d.resolve())
    return f"{serve(d.parent.parent)}/{quote(d.parent.name)}/{quote(d.name)}/index.html?v={int(time.time())}"


# ── the job ─────────────────────────────────────────────────────────────────
GEMINI_NOTE = ("\n\nAnswer right here in the chat with exactly ONE ```html code block holding the complete "
               "file. Do not open Canvas or any editor, do not split it into several files.")
def write_page(brief: dict, *, hero: bool, ask, current: str = "", change: str = "",
               problems: list | None = None) -> str:
    b = dict(brief)
    b["hero_image_file"] = "hero.png" if hero else ""
    rules = GAME_RULES if b.get("kind") == "game" else DESIGN_RULES
    if current:
        prompt = (rules + "\n\nCHANGE the existing page below as the user asks. Keep everything "
                  "they did not ask to change. Return the whole updated file.\n\nUSER'S CHANGE: " + change +
                  "\n\nBRIEF:\n" + json.dumps(b, ensure_ascii=False) + "\n\nCURRENT index.html:\n" + current)
    else:
        prompt = rules + "\n\nBRIEF:\n" + json.dumps(b, ensure_ascii=False)
    if problems:
        prompt += ("\n\nThe last version had these problems; fix every one and change nothing else:\n- "
                   + "\n- ".join(problems))
    return complete_page(ask, prompt)


# What the last model reply was when no page came out of it, for the message.
last_reply = {"text": "", "why": ""}
MAX_CONTINUE = 4


def _start_of_page(s: str) -> int:
    low = s.lower()
    i = low.find("<!doctype")
    return i if i >= 0 else low.find("<html")


def complete_page(ask, prompt: str) -> str:
    """Ask for the page and make sure the WHOLE page comes back.

    Many free models stop after a few thousand words: the page arrives cut off
    with no </html>. Then the model is asked to continue from exactly where it
    stopped, and the pieces are joined (up to MAX_CONTINUE times). An empty or
    page-less reply is recorded in `last_reply` so the user hears why."""
    reply = str(ask(prompt) or "")
    last_reply.update(text=reply[:400], why="")
    if not reply.strip():
        last_reply["why"] = "model cevap vermedi (bağlantı, kota ya da model kapalı olabilir)"
        return ""
    page = extract_html(reply)
    if page:
        return page
    m = _FENCE.search(reply + "\n```")
    body = m.group(1) if (m and "<html" in m.group(1).lower()) else reply
    i = _start_of_page(body)
    if i < 0:
        last_reply["why"] = "model sayfa yerine yazı döndürdü: " + " ".join(reply.split())[:160]
        return ""
    page = body[i:].rstrip().rstrip("`").rstrip()
    for _ in range(MAX_CONTINUE):
        tail = page[-1500:]
        more = str(ask("You were writing one HTML file and stopped in the middle. Continue EXACTLY where it "
                       "stopped — the next characters only, no repetition, no explanation, no code fence — "
                       "until the file ends with </html>.\n\nTHE LAST CHARACTERS YOU WROTE:\n" + tail) or "")
        if not more.strip():
            break
        mm = _FENCE.search(more + "\n```")
        if mm:
            more = mm.group(1)
        more = more.lstrip("\n")
        # the model sometimes repeats the end it was shown: drop the overlap
        for k in range(min(len(tail), len(more), 400), 20, -1):
            if tail.endswith(more[:k]):
                more = more[k:]
                break
        page += more
        j = page.lower().rfind("</html>")
        if j >= 0:
            return page[:j + len("</html>")].strip() + "\n"
    last_reply["why"] = "model sayfayı yarıda kesti ve tamamlayamadı"
    return ""
