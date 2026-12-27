"""FRIDAY's web-design studio: a site designed, written, checked and served in the background.

Free and without limits of its own: the design and the code come from the
model FRIDAY already talks to (core.gemini, the user's chosen provider), the
hero picture from FRIDAY's own image pipeline (Gemini web accounts → API →
free painter), and the site is served from this computer. The user never sees
a browser or an editor: the result opens on the HUD (player.show_web) and is
changed by voice ("başlığı büyüt", "renkleri koyulaştır", "geri al").

One job, start to finish (`build` / `revise`):
  1. BRIEF    a short JSON design brief: name, sections, palette, fonts, tone.
  2. HERO     optionally one picture for the top of the page.
  3. CODE     one complete, self-contained index.html (inline CSS/JS).
  4. CHECK    opened in a headless browser at desktop and phone width:
              script errors, a horizontal scrollbar on the phone, missing
              basics. Problems found go back to the model once to be fixed.
  5. SERVE    127.0.0.1 only; every version is kept so "geri al" works.

Sites live in ~/Documents/FRIDAY/Web Tasarımları/<name>/.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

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
    return sorted((p for p in r.iterdir() if (p / "index.html").is_file()),
                  key=lambda p: (p / "index.html").stat().st_mtime, reverse=True)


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


def browser_check(index: Path, shot: Path | None = None, timeout_s: float = 40) -> tuple[list[str], str]:
    """(problems, note). Opens the page at desktop and phone width in a headless
    browser. If no browser can run here the page is not judged by it (note says so)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [], "tarayıcı denetimi yapılamadı (playwright yok)"
    problems: list[str] = []
    try:
        with sync_playwright() as pw:
            try:
                b = pw.chromium.launch()
            except Exception:
                try:
                    b = pw.chromium.launch(channel="chrome")
                except Exception as e:
                    return [], f"tarayıcı denetimi yapılamadı ({str(e)[:80]})"
            try:
                for w, h, label in ((1280, 800, "masaüstü"), (390, 844, "telefon")):
                    page = b.new_page(viewport={"width": w, "height": h})
                    errs: list[str] = []
                    page.on("pageerror", lambda e, errs=errs: errs.append(str(e)[:160]))
                    page.on("console", lambda m, errs=errs: m.type == "error" and
                            "fonts.g" not in (m.text or "") and errs.append(m.text[:160]))
                    page.route(re.compile(r"^https?://(?!fonts\.(googleapis|gstatic)\.com)"),
                               lambda route: route.abort())
                    page.goto(index.as_uri(), wait_until="load", timeout=timeout_s * 1000)
                    page.wait_for_timeout(600)
                    for e in errs:
                        if "net::ERR" not in e and "Failed to load resource" not in e:
                            problems.append(f"{label}: JavaScript hatası: {e}")
                    if w < 500:
                        over = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                        if over > 4:
                            problems.append(f"telefonda sayfa {int(over)} px yana taşıyor")
                    else:
                        empty = page.evaluate("(document.body.innerText || '').trim().length < 80")
                        if empty:
                            problems.append("sayfada neredeyse hiç yazı yok")
                        if shot is not None:
                            page.screenshot(path=str(shot), full_page=False)
                    page.close()
            finally:
                b.close()
    except Exception as e:
        return [], f"tarayıcı denetimi yapılamadı ({str(e)[:80]})"
    return problems, ""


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


def pack(d: Path) -> Path:
    """The site as one .zip to upload to a host; index.html stands at the top of it."""
    import zipfile
    out = d.parent / f"{d.name}.zip"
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
def _model_text(prompt, tier=None) -> str:
    from core import gemini
    return gemini.text(prompt, tier=tier or gemini.SMART, timeout_ms=MODEL_TIMEOUT_MS) or ""


GEMINI_NOTE = ("\n\nAnswer right here in the chat with exactly ONE ```html code block holding the complete "
               "file. Do not open Canvas or any editor, do not split it into several files.")
last_writer = {"who": ""}


def _page_text(prompt, tier=None, say=lambda t: None) -> str:
    """The page or game is written by Gemini in the owner's own Chrome when the
    FRIDAY Köprüsü is connected (the strongest free model, their 7 accounts in
    turn); otherwise, or if Gemini cannot, by FRIDAY's own model."""
    try:
        from core import gemini_web
        reply = gemini_web.ask_code(prompt + GEMINI_NOTE, say=say)
        if reply and extract_html(reply):
            last_writer["who"] = "Gemini (senin Chrome'un)"
            return reply
    except Exception as e:
        _swallowed(e)
    last_writer["who"] = "FRIDAY'in modeli"
    return _model_text(prompt, tier)


def make_brief(request: str, ask=None, kind: str = "site") -> dict:
    ask = ask or _model_text
    from core import gemini
    if kind == "game":
        raw = ask(
            "Write a JSON design brief for this browser game request. Keys: name (short title), "
            "language (Turkish unless the request says otherwise), genre, goal, mechanics (list), controls, "
            "difficulty_curve, palette (4-5 hex colours), art_style, sounds (list of effects), "
            "screens (title/game/game over), notes. JSON only.\n\n"
            f"REQUEST: {request}")
        brief = gemini.parse_json(raw, default=None) if raw else None
        if not isinstance(brief, dict):
            brief = {"name": request[:40], "language": "Turkish"}
        brief.update(request=request, kind="game")
        return brief
    raw = ask(
        "Write a JSON design brief for this website request. Keys: name (short site/brand name), "
        "language (the language of the copy; Turkish unless the request says otherwise), audience, "
        "tone, palette (4-5 hex colours with roles), fonts (two Google Fonts: display, body), "
        "sections (ordered list of {id, purpose, content}), hero_image (an English prompt for one "
        "striking hero photo/illustration, or empty if none fits), notes. JSON only.\n\n"
        f"REQUEST: {request}")
    brief = gemini.parse_json(raw, default=None) if raw else None
    if not isinstance(brief, dict):
        brief = {"name": request[:40], "language": "Turkish", "sections": [], "hero_image": ""}
    brief["request"] = request
    return brief


def write_page(brief: dict, *, hero: bool, ask=None, current: str = "", change: str = "",
               problems: list | None = None) -> str:
    ask = ask or _page_text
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


def _hero(brief: dict, d: Path, say) -> bool:
    prompt = str(brief.get("hero_image") or "").strip()
    if not prompt:
        return (d / "hero.png").is_file()
    try:
        from core import image_studio
        path, info = image_studio.make(prompt + ". Wide 16:9 website hero image, no text.", aspect="16:9", say=say)
        if path:
            from PIL import Image
            im = Image.open(path).convert("RGB")
            im.thumbnail((1920, 1920))
            im.save(d / "hero.png", "PNG")
            return True
        say(f"Kapak resmi yapılamadı, resimsiz devam ediyorum ({info[:80]}).")
    except Exception as e:
        _swallowed(e)
    return False


ARENA_SITE = ("Design and build a premium, distinctive, fully responsive website for this request. Real, "
              "specific copy in the request's language (Turkish unless it says otherwise) — no lorem ipsum. "
              "Strong typography, generous spacing, a defined palette, subtle motion, working navigation and "
              "mobile menu.\n\nREQUEST: ")
ARENA_GAME = ("Build a complete, polished, PLAYABLE browser game for this request: title screen, the game, "
              "score / lives / levels, increasing difficulty, game over and restart, keyboard AND touch "
              "controls, juicy feedback (particles, screen shake, sounds made in code). Original — no real "
              "game's characters or names. Text in the request's language (Turkish unless it says "
              "otherwise).\n\nREQUEST: ")


def _redirect_page(url: str, name: str) -> str:
    from html import escape
    u = escape(url, quote=True)
    return (f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>{escape(name)}</title>'
            f'<meta http-equiv="refresh" content="0;url={u}"></head><body>'
            f'<p><a href="{u}">{escape(name)} — Arena önizlemesi</a></p></body></html>\n')


def _save_arena(d: Path, name: str, res: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "arena.json").write_text(json.dumps({"name": name, "conversation": res.get("url", ""),
                                              "previews": res.get("previews", {})},
                                             ensure_ascii=False, indent=1), "utf-8")
    save_version(d, _redirect_page(res["previews"].get("A") or next(iter(res["previews"].values())), name))


def arena_info(d: Path) -> dict:
    try:
        return json.loads((Path(d) / "arena.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _arena_result(d: Path, name: str, res: dict) -> dict:
    prev = res.get("previews", {})
    url = prev.get("A") or next(iter(prev.values()))
    other = " İkinci modelin tasarımı için 'diğer tasarımı göster' de." if len(prev) > 1 else ""
    return {"ok": True, "dir": str(d), "url": url, "problems": [], "shot": "", "name": name,
            "note": f"kodu yazan: Arena (iki model yan yana).{other}", "arena": True}


def _gemini_fallback_allowed() -> bool:
    """The owner wants sites from Arena. Gemini writes one only when they say so ("Gemini ile yap") or switch
    the setting `web_studio_fallback` to "gemini"."""
    try:
        from memory.config_manager import read_config
        return str(read_config().get("web_studio_fallback", "")).lower() == "gemini"
    except Exception as e:
        _swallowed(e)
        return False


def _arena_ready(stage=lambda t: None) -> tuple[bool, str]:
    """Arena needs the FRIDAY Köprüsü in the owner's Chrome: when Chrome is closed it is opened (minimised) and
    the extension waited for, instead of quietly handing the site to Gemini. (ready, why not)."""
    from core import arena_web
    if arena_web.available():
        return True, ""
    try:
        from core import chrome_bridge
        stage("Chrome köprüsü hazırlanıyor")
        if chrome_bridge.ensure() and arena_web.available():
            return True, ""
        return False, chrome_bridge.why_not() or "Chrome köprüsü kullanılamıyor."
    except Exception as e:
        _swallowed(e)
        return False, str(e)[:160]


def build(request: str, *, root: Path | None = None, ask=None, images: bool = True,
          check=None, say=lambda t: None, stage=lambda t: None, kind: str = "site",
          arena: bool | None = None, engine: str = "") -> dict:
    """Design a new site (kind="site") or game (kind="game").
    Arena's Code mode builds it in the owner's Chrome (core/arena_web.py). If Arena cannot, the owner is told
    why — Gemini / FRIDAY's model writes it only with engine="gemini" or the `web_studio_fallback` setting.
    Returns {"ok", "dir", "url", "note", "problems"}; never raises."""
    last_writer["who"] = ""
    wants_gemini = str(engine or "").lower() == "gemini"
    arena_why = ""
    if arena is None:
        arena = ask is None and check is None and not wants_gemini
        if arena:
            arena, arena_why = _arena_ready(stage)
            if not arena and not _gemini_fallback_allowed():
                return {"ok": False, "note": f"Arena'yı kullanamadım: {arena_why} Gemini'ye geçmedim; "
                                             "istersen 'Gemini ile yap' de."}
    if arena:
        try:
            from core import arena_web
            game = kind == "game"
            res = arena_web.build((ARENA_GAME if game else ARENA_SITE) + request, say=say, stage=stage)
            if res.get("ok"):
                name = request.strip()[:48] or ("oyun" if game else "site")
                d = site_dir(name, root or (GAMES_ROOT if game else ROOT))
                if (d / "index.html").exists():
                    d = d.with_name(d.name + "-" + time.strftime("%H%M%S"))
                (d / "brief.json").parent.mkdir(parents=True, exist_ok=True)
                (d / "brief.json").write_text(json.dumps({"request": request, "kind": "game" if game else "site",
                                                          "name": name}, ensure_ascii=False), "utf-8")
                _save_arena(d, name, res)
                return _arena_result(d, name, res)
            if not _gemini_fallback_allowed():
                return {"ok": False, "note": f"Arena yapamadı: {res.get('note', '')[:200]} Gemini'ye geçmedim; "
                                             "istersen 'Gemini ile yap' de."}
            say(f"Arena yapamadı ({res.get('note', '')[:120]}); ayarın gereği Gemini ile yapıyorum.")
        except Exception as e:
            _swallowed(e)
            if not _gemini_fallback_allowed():
                return {"ok": False, "note": f"Arena'da hata: {str(e)[:200]} Gemini'ye geçmedim."}
    try:
        game = kind == "game"
        if game:
            root = root or GAMES_ROOT
            images = False                     # a game draws its own graphics
        check = check or (game_check if game else browser_check)
        stage("oyun tasarımı" if game else "tasarım planı")
        brief = make_brief(request, ask, kind="game" if game else "site")
        d = site_dir(brief.get("name") or request, root)
        if (d / "index.html").exists():
            d = d.with_name(d.name + "-" + time.strftime("%H%M%S"))
        d.mkdir(parents=True, exist_ok=True)
        (d / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=1), "utf-8")
        hero = False
        if images:
            stage("kapak resmi")
            hero = _hero(brief, d, say)
        stage("kod yazılıyor")
        page = write_page(brief, hero=hero, ask=ask)
        return _finish(d, brief, page, hero, ask, check, stage, root, change="")
    except Exception as e:
        return {"ok": False, "note": f"Web tasarımı yarıda kaldı: {e}"}


def revise(d: Path, change: str, *, root: Path | None = None, ask=None, check=None,
           stage=lambda t: None) -> dict:
    last_writer["who"] = ""
    info = arena_info(d)
    if info.get("conversation") and ask is None and check is None:
        from core import arena_web
        ready, why = _arena_ready(stage)
        if ready:
            res = arena_web.build(change, conversation=info["conversation"], stage=stage)
            if res.get("ok"):
                _save_arena(Path(d), info.get("name") or Path(d).name, res)
                return _arena_result(Path(d), info.get("name") or Path(d).name, res)
            return {"ok": False, "note": "Arena'da değişiklik yapılamadı: " + res.get("note", "")}
        if not _gemini_fallback_allowed():          # an Arena site is changed in Arena, not rewritten by Gemini
            return {"ok": False, "note": f"Bu site Arena'da yapıldı ama Arena'yı şu an kullanamıyorum: {why}"}
    try:
        d = Path(d)
        brief = json.loads((d / "brief.json").read_text("utf-8")) if (d / "brief.json").is_file() else {}
        if brief.get("kind") == "game":
            check = check or game_check
            root = root or GAMES_ROOT
        check = check or browser_check
        current = (d / "index.html").read_text("utf-8")
        hero = (d / "hero.png").is_file()
        stage("değişiklik yapılıyor")
        page = write_page(brief, hero=hero, ask=ask, current=current, change=change)
        return _finish(d, brief, page, hero, ask, check, stage, root, change=change, current=current)
    except Exception as e:
        return {"ok": False, "note": f"Değişiklik yapılamadı: {e}"}


def _finish(d, brief, page, hero, ask, check, stage, root, *, change: str, current: str = "") -> dict:
    if not page:
        why = last_reply.get("why") or "model bir HTML sayfası döndürmedi"
        print(f"[Web Stüdyosu] sayfa yok: {why} | cevap: {last_reply.get('text', '')[:300]!r}")
        return {"ok": False, "dir": str(d), "note": f"Sayfa çıkmadı: {why}. Biraz sonra tekrar deneyelim."}
    stage("kontrol ediliyor")
    problems = static_problems(page)
    tmp = d / "_check.html"
    tmp.write_text(page, "utf-8")
    shot = d / "onizleme.png"
    found, note = check(tmp, shot) if check else ([], "")
    problems += found
    if problems:
        stage("hatalar düzeltiliyor")
        fixed = write_page(brief, hero=hero, ask=ask, current=page, change=change or "fix the problems",
                           problems=problems)
        if fixed:
            p2 = static_problems(fixed)
            tmp.write_text(fixed, "utf-8")
            f2, note = check(tmp, shot) if check else ([], "")
            if len(p2 + f2) <= len(problems):
                page, problems = fixed, p2 + f2
    try:
        tmp.unlink()
    except OSError as e:
        _swallowed(e)
    save_version(d, page)
    url = url_for(d, root)
    left = ("; kalan küçük sorunlar: " + "; ".join(problems[:3])) if problems else ""
    if last_writer.get("who"):
        note = (note + f"; kodu yazan: {last_writer['who']}").strip("; ")
    return {"ok": True, "dir": str(d), "url": url, "problems": problems,
            "shot": str(shot) if shot.is_file() else "",
            "name": brief.get("name") or d.name,
            "note": (note + left).strip("; ")}
