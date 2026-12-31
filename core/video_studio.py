"""FRIDAY's video studio: animations, explainers, game-style trailers as real MP4s, free.

Remotion (video_engine/, React → MP4) does the rendering on this computer with
the Chrome program that is installed as the browser (without a window), so nothing else is downloaded at render
time. The model FRIDAY already talks to writes the scene (one React component,
src/Scene.jsx). Free for individuals and companies of up to three people.

One job (`make`):
  1. SCENE    the model writes Scene.jsx for the request, length and size.
  2. GUARD    the code may import only `react` and `remotion` and may not
              reach the network, the disk or the process; anything else is
              refused before it runs (`guard_problems`).
  3. RENDER   node render.mjs → MP4, progress reported as it goes.
  4. FIX      if bundling or rendering fails, the error goes back to the
              model once and the scene is rendered again.
Optional pictures: FRIDAY's image pipeline (Gemini web accounts → API → free
painter) draws them into public/, and the scene shows them with staticFile().

Installing the engine (~220 MB of npm packages, `npm ci` from the shipped lock
file) is the user's decision: the plugin asks on the HUD first. Node.js itself
must already be installed (free, nodejs.org); FRIDAY only tells the user where.
"""
from __future__ import annotations
from core.identity import works_home
from core.swallowed import note as _swallowed

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = BASE_DIR / "video_engine"
HOME = works_home() / "Video Stüdyosu"
MODEL_TIMEOUT_MS = 180_000
RENDER_TIMEOUT_S = 1800
_WIN = platform.system() == "Windows"
_HIDE = {"creationflags": subprocess.CREATE_NO_WINDOW} if _WIN else {}
_lock = threading.Lock()

SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350)}

KINDS = {
    "animation": "a polished motion-graphics animation",
    "explainer": "a clear animated explainer with short on-screen captions, scene by scene",
    "game": "a game-style trailer: energetic camera moves, HUD overlays, title cards, impact flashes, "
            "a score/level reveal — original, no real game's characters, logos or names",
    "social": "a vertical social-media clip with bold kinetic typography and quick cuts",
    "intro": "a logo / title intro with a reveal and a confident end card",
}

SCENE_RULES = """You write ONE React component file for Remotion 4 that renders a video.
Hard rules:
- File exports `export const Scene = (props) => ...`. JavaScript with JSX (no TypeScript types).
- Imports ONLY from 'react' and 'remotion' (AbsoluteFill, Sequence, Series, useCurrentFrame,
  useVideoConfig, interpolate, spring, Easing, Img, staticFile, random). Nothing else.
- No network, no fetch, no timers, no Date/Math.random for motion (use remotion's random(seed)),
  no window/document access, no external fonts or URLs. Animate ONLY from useCurrentFrame().
- Pictures: only the files listed under PICTURES, as <Img src={staticFile('name.png')} />.
- Fill the whole duration with real motion and scene changes; text in the request's language;
  readable sizes for the given width/height; premium, original design; nothing copyrighted.
Reply with the file only."""

ALLOWED_IMPORTS = {"react", "remotion"}
BANNED = [
    (r"\brequire\s*\(", "require"), (r"\bimport\s*\(", "dinamik import"), (r"\bprocess\.", "process"),
    (r"\beval\s*\(", "eval"), (r"\bnew\s+Function\b|\bFunction\s*\(", "Function"),
    (r"\bfetch\s*\(", "fetch"), (r"XMLHttpRequest|WebSocket|EventSource|navigator\.sendBeacon", "ağ erişimi"),
    (r"\bwindow\.(open|location)|document\.cookie|localStorage|sessionStorage|indexedDB", "tarayıcı erişimi"),
    (r"child_process|\bfs\b\s*\.|node:", "Node erişimi"),
    (r"https?://", "dış adres"),
    (r"dangerouslySetInnerHTML", "ham HTML"),
]


# ── paths, node, the engine ─────────────────────────────────────────────────
def engine_dir(home: Path | None = None) -> Path:
    return (home or HOME) / ".motor"


def node_exe() -> str | None:
    return shutil.which("node")


def npm_exe() -> str | None:
    return shutil.which("npm.cmd" if _WIN else "npm") or shutil.which("npm")


def _lock_hash(p: Path) -> str:
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return ""


def engine_ready(home: Path | None = None) -> bool:
    e = engine_dir(home)
    return ((e / "node_modules" / "remotion" / "package.json").is_file()
            and (e / "node_modules" / "@remotion" / "renderer").is_dir()
            and _lock_hash(e / "package-lock.json") == _lock_hash(TEMPLATE / "package-lock.json")
            and (e / ".kuruldu").is_file())


def install_engine(home: Path | None = None, log=lambda t: None, timeout_s: int = 1200) -> tuple[bool, str]:
    """Copy the template and `npm ci` it. Only call after the user said yes."""
    npm = npm_exe()
    if not node_exe() or not npm:
        return False, "Node.js kurulu değil."
    e = engine_dir(home)
    e.mkdir(parents=True, exist_ok=True)
    for name in ("package.json", "package-lock.json", "render.mjs"):
        shutil.copy2(TEMPLATE / name, e / name)
    (e / "src").mkdir(exist_ok=True)
    for f in (TEMPLATE / "src").iterdir():
        shutil.copy2(f, e / "src" / f.name)
    (e / ".kuruldu").unlink(missing_ok=True)
    log("Video motoru kuruluyor (npm ci, birkaç dakika)…")
    try:
        r = subprocess.run([npm, "ci", "--no-audit", "--no-fund", "--loglevel=error"], cwd=e,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s, **_HIDE)
    except subprocess.TimeoutExpired:
        return False, "Video motoru kurulumu zaman aşımına uğradı."
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "")[-400:]
        print("[Video] npm ci failed:\n" + tail)
        return False, "Video motoru kurulamadı: " + tail.strip().splitlines()[-1][:200] if tail.strip() else "npm hata verdi"
    (e / ".kuruldu").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), "utf-8")
    return (True, "Video motoru kuruldu.") if engine_ready(home) else (False, "Kurulum bitti ama motor eksik görünüyor.")


def refresh_engine(home: Path | None = None) -> None:
    """FRIDAY's own drawing files as this version ships them: an update of FRIDAY does not install the packages again."""
    e = engine_dir(home)
    (e / "src").mkdir(parents=True, exist_ok=True)
    shutil.copy2(TEMPLATE / "render.mjs", e / "render.mjs")
    for f in (TEMPLATE / "src").iterdir():
        if f.name != "Scene.jsx":
            shutil.copy2(f, e / "src" / f.name)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).translate(str.maketrans("ıİşŞğĞüÜöÖçÇ", "iissgguuoocc")).lower())[:40].strip("-") or "video"


def browser() -> str | None:
    """The Chrome that is installed; Playwright's Chromium when there is no Chrome (CI)."""
    try:
        from core import chrome_bridge
        exe = chrome_bridge.chrome_exe()
        if exe:
            return exe
    except Exception as e:
        _swallowed(e)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            p = pw.chromium.executable_path
            return p if p and Path(p).is_file() else None
    except Exception:
        return None


# ── the scene ───────────────────────────────────────────────────────────────
_FENCE = re.compile(r"```(?:jsx|tsx|javascript|js|typescript|ts)?\s*(.*?)```", re.S)


def extract_code(reply: str) -> str:
    s = str(reply or "")
    m = _FENCE.search(s)
    if m:
        s = m.group(1)
    return s.strip() + "\n" if "export const Scene" in s else ""


def guard_problems(code: str, pictures: list[str] | None = None) -> list[str]:
    out = []
    if "export const Scene" not in code:
        out.append("Scene bileşeni dışa aktarılmamış")
    for m in re.finditer(r"""^\s*import\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]""", code, re.M):
        if m.group(1) not in ALLOWED_IMPORTS:
            out.append(f"izin verilmeyen içe aktarma: {m.group(1)}")
    for pat, what in BANNED:
        if re.search(pat, code):
            out.append(f"yasak: {what}")
    allowed = set(pictures or [])
    for m in re.finditer(r"staticFile\(\s*['\"]([^'\"]+)['\"]", code):
        if m.group(1) not in allowed:
            out.append(f"olmayan resim: {m.group(1)}")
    return out


def _model_text(prompt) -> str:
    from core import gemini
    return gemini.text(prompt, tier=gemini.SMART, timeout_ms=MODEL_TIMEOUT_MS) or ""


def write_scene(request: str, *, kind: str, seconds: float, size: tuple, pictures: list[str],
                ask=None, previous: str = "", error: str = "") -> str:
    ask = ask or _model_text
    w, h = size
    prompt = (SCENE_RULES + f"\n\nVIDEO: {KINDS.get(kind, KINDS['animation'])}.\nREQUEST: {request}\n"
              f"LENGTH: {seconds:g} seconds at 30 fps ({round(seconds * 30)} frames). SIZE: {w}x{h}.\n"
              f"PICTURES: {', '.join(pictures) if pictures else '(none)'}")
    if previous:
        prompt += ("\n\nThe previous Scene.jsx failed. Fix it and change nothing else.\nERROR:\n"
                   + error[:1500] + "\n\nPREVIOUS FILE:\n" + previous)
    return extract_code(ask(prompt))


# ── rendering ───────────────────────────────────────────────────────────────
def render(engine: Path, scene: str, props: dict, out: Path, *, on_progress=lambda p: None,
           browser_exe: str | None = None, timeout_s: int = RENDER_TIMEOUT_S,
           node: str | None = None, cover: Path | None = None, sheet: bool = False, brand: bool = False, still: bool = False, check: bool = False, stop: threading.Event | None = None) -> tuple[bool, str]:
    """(ok, error text). Writes Scene.jsx and props, runs render.mjs, reads its JSON lines."""
    node = node or node_exe()
    if not node:
        return False, "Node.js kurulu değil."
    (engine / "src" / "Scene.jsx").write_text(scene, "utf-8")
    pfile = engine / "props.json"
    pfile.write_text(json.dumps(props, ensure_ascii=False), "utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [node, "render.mjs", f"--props={pfile}", f"--out={out}"]
    if browser_exe:
        cmd.append(f"--browser={browser_exe}")
    if sheet:
        cmd.append(f"--sheet={out}")
    if brand:
        cmd.append(f"--brand={out}")
    if still:
        cmd.append(f"--still={out}")
    if cover:
        cmd.append(f"--cover={cover}")
    cmd.append(f"--concurrency={max(1, min(4, (os.cpu_count() or 2) // 2))}")
    err = ""
    try:
        from core.redact import clean_env                  # the scene's code was written by a model
        proc = subprocess.Popen(cmd, cwd=engine, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=clean_env(),
                                text=True, encoding="utf-8", errors="replace", **_HIDE)
    except OSError as e:
        return False, f"node başlatılamadı: {e}"
    deadline = time.monotonic() + timeout_s
    stderr_box: list[str] = []
    t = threading.Thread(target=lambda: stderr_box.append(proc.stderr.read()), daemon=True)
    t.start()
    try:
        for line in proc.stdout:
            if time.monotonic() > deadline:
                proc.kill()
                return False, "Video zamanında bitmedi."
            if stop is not None and stop.is_set():
                proc.kill()
                return False, "Durdurdun; video yarım kaldı."
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if "progress" in msg:
                on_progress(float(msg["progress"]))
            elif msg.get("error"):
                err = msg["error"]
        proc.wait(timeout=max(5, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        proc.kill()
        return False, "Video zamanında bitmedi."
    t.join(timeout=5)
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size < 1000:
        tail = (stderr_box[0] if stderr_box else "")[-800:]
        if tail.strip():
            print("[Video] render stderr:\n" + tail)
        return False, (err or tail or f"render çıkış kodu {proc.returncode}").strip()
    why = broken(out, float(props.get("seconds") or 0)) if check else ""
    return not why, why


def broken(film: Path, seconds: float) -> str:
    """What is wrong with a finished film: cut short, silent, black. "" when it is as it should be."""
    import tempfile
    from core import media
    try:
        m = media.probe(film)
        if not m.film or not m.sound:
            return "videoda görüntü ya da ses yok"
        if seconds and abs(m.seconds - seconds) > max(1.5, seconds * 0.04):
            return f"video {seconds:.0f} saniye olacaktı, {m.seconds:.0f} saniye çıktı"
        if media.loudest(film) < -40:
            return "videonun sesi yok denecek kadar kısık"
        from PIL import Image, ImageStat
        flat = 0
        with tempfile.TemporaryDirectory() as d:
            for i, part in enumerate((0.15, 0.4, 0.65, 0.9)):
                pic = Path(d) / f"{i}.jpg"
                media.frame(film, pic, m.seconds * part)
                with Image.open(pic) as im:
                    flat += ImageStat.Stat(im.convert("L")).stddev[0] < 3
        return "videonun görüntüsü boş" if flat >= 2 else ""
    except media.MediaError as exc:
        return f"video denetlenemedi: {exc}"


def _pictures(request: str, n: int, engine: Path, say) -> list[str]:
    if n <= 0:
        return []
    pub = engine / "public"
    if pub.is_dir():
        shutil.rmtree(pub, ignore_errors=True)
    pub.mkdir(parents=True, exist_ok=True)
    names = []
    try:
        from core import image_studio
        for i in range(n):
            path, info = image_studio.make(f"{request}. Cinematic still {i + 1} of {n}, no text.",
                                           aspect="16:9", say=say)
            if not path:
                say(f"Resim {i + 1} yapılamadı ({info[:80]}); onsuz devam ediyorum.")
                continue
            name = f"resim{i + 1}{Path(path).suffix.lower()}"
            shutil.copy2(path, pub / name)
            names.append(name)
    except Exception as e:
        _swallowed(e)
    return names


def make(request: str, *, kind: str = "animation", seconds: float = 10, aspect: str = "16:9",
         pictures: int = 0, home: Path | None = None, ask=None, say=lambda t: None,
         stage=lambda t: None, browser_exe: str | None = None) -> dict:
    """Make one MP4. {"ok", "path", "note"}; never raises. Engine must be installed."""
    if not _lock.acquire(blocking=False):
        return {"ok": False, "note": "Bir video zaten yapılıyor."}
    try:
        e = engine_dir(home)
        if not engine_ready(home):
            return {"ok": False, "note": "Video motoru kurulu değil."}
        seconds = max(2.0, min(120.0, float(seconds or 10)))
        size = SIZES.get(aspect, SIZES["16:9"])
        kind = kind if kind in KINDS else "animation"
        refresh_engine(home)
        pics = []
        if pictures:
            stage("resimler çiziliyor")
            pics = _pictures(request, min(4, int(pictures)), e, say)
        elif (e / "public").is_dir():
            shutil.rmtree(e / "public", ignore_errors=True)
        stage("sahne yazılıyor")
        scene = write_scene(request, kind=kind, seconds=seconds, size=size, pictures=pics, ask=ask)
        if not scene:
            return {"ok": False, "note": "Model bir sahne yazmadı; biraz sonra tekrar deneyelim."}
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out = (home or HOME) / f"{stamp}-{slug(request)}.mp4"
        props = {"seconds": seconds, "fps": 30, "width": size[0], "height": size[1]}
        browser_exe = browser_exe or browser()
        error = ""
        for attempt in range(2):
            problems = guard_problems(scene, pics)
            if problems:
                error = "Kod denetimi: " + "; ".join(problems)
            else:
                stage("video işleniyor")
                ok, error = render(e, scene, props, out, browser_exe=browser_exe,
                                   on_progress=lambda p: stage(f"video işleniyor %{round(p * 100)}"))
                if ok:
                    (out.with_suffix(".jsx")).write_text(scene, "utf-8")      # the scene, for later changes
                    return {"ok": True, "path": str(out), "note": "", "seconds": seconds}
            if attempt == 0:
                stage("hata düzeltiliyor")
                fixed = write_scene(request, kind=kind, seconds=seconds, size=size, pictures=pics, ask=ask,
                                    previous=scene, error=error)
                if not fixed:
                    break
                scene = fixed
        return {"ok": False, "note": "Video yapılamadı: " + error[:300]}
    except Exception as ex:
        return {"ok": False, "note": f"Video işi yarıda kaldı: {ex}"}
    finally:
        _lock.release()
