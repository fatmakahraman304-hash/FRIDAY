"""A model on this computer that answers at once and has no quota: llama.cpp's own server, started by FRIDAY, heard by nobody else.

It is Qwen4-35B-A3B in a small file. Only about three of its 35 billion parameters work for a word, so it is quick although it does not fit
on an 8 GB card: llama.cpp lays what fits on the card and the rest into the memory by itself (--fit).

It takes room, so it runs only while Skydive is open and a little after. Nothing is downloaded before the user asks for it in
Ayarlar → Zekâ. The server listens on this computer alone.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from core.swallowed import note as _swallowed

PORT = 47871
URL = f"http://127.0.0.1:{PORT}"
MODEL = "unsloth/Qwen4-35B-A3B-GGUF:UD-IQ3_XXS"
NAME = "Qwen 4 (35B)"
DISK_GB = 35
FREE_RAM_GB = 9.0                                         # less than this and Windows begins to swap: slower than no model at all
STAY_S = 600.0                                            # after Skydive is closed
INSTALL = ["winget", "install", "--id", "ggml.llamacpp", "--exact", "--accept-source-agreements", "--accept-package-agreements", "--disable-interactivity"]

_lock = threading.RLock()
_proc = [None]
_ready = [False]
_sleep = [None]
_line = [None]
_why = [""]


def _settings() -> dict:
    from core import brains
    return brains.saved("yerel")


def secret() -> str:
    """The key of the server on this computer, made once. Without one every web page he opens could ask it things."""
    has = str(_settings().get("api_key") or "")
    if not has:
        import secrets

        from core import brains
        has = secrets.token_urlsafe(24)
        brains.save("yerel", api_key=has)
    return has


def wanted() -> bool:
    """Set up, and not switched off."""
    s = _settings()
    return bool(s.get("model")) and s.get("off") is not True


def program() -> str:
    """llama-server on this computer, or ''. A window that was open while winget installed it does not know the new PATH yet."""
    found = shutil.which("llama-server")
    if found:
        return found
    if os.name != "nt":
        return ""
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    link = base / "Links" / "llama-server.exe"
    if link.is_file():
        return str(link)
    try:
        return next((str(p) for d in (base / "Packages").glob("ggml.llamacpp*") for p in d.rglob("llama-server.exe")), "")
    except OSError as exc:
        _swallowed(exc)
        return ""


def command(exe: str, model: str) -> list[str]:
    return [exe, "-hf", model, "--no-mmproj", "--load-mode", "mmap", "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU", "-c", "16384", "-np", "1",
            "-fa", "on", "--jinja", "--reasoning", "off", "--host", "127.0.0.1", "--port", str(PORT), "--no-webui"]


def _http():
    import httpx
    with _lock:
        if _line[0] is None or _line[0].is_closed:
            _line[0] = httpx.Client(trust_env=False, timeout=8.0)
        return _line[0]


def _alive() -> bool:
    import httpx
    try:
        return _http().get(URL + "/health", timeout=1.5).status_code == 200
    except httpx.HTTPError:
        return False


def ready() -> bool:
    """It is loaded and may be asked. Costs nothing: whoever starts it keeps the answer."""
    return _ready[0]


def why() -> str:
    """Why it is not running, for a person; '' when it runs or was never wanted."""
    return _why[0]


def _free_gb() -> float:
    import psutil
    return psutil.virtual_memory().available / 1e9


def start(wait: float = 120.0, say=None, check_room: bool = True) -> bool:
    """Start it and wait until it is loaded. The first time the file is downloaded, which only the settings page asks for (a long `wait`)."""
    with _lock:
        if _sleep[0] is not None:
            _sleep[0].cancel()
            _sleep[0] = None
        _why[0] = ""
        if _alive():                                      # FRIDAY was restarted meanwhile and it was not
            _warm()
            return True
        _ready[0] = False
        exe = program()
        if not exe:
            _why[0] = "llama.cpp kurulu değil"
            return False
        if check_room and _free_gb() < FREE_RAM_GB:
            _why[0] = f"boş bellek az ({_free_gb():.0f} GB); büyük programları kapatınca açılır"
            return False
        if _proc[0] is None or _proc[0].poll() is not None:
            from memory.continuity import data_dir
            log = Path(data_dir()) / "yerel_model.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
            with open(log, "w", encoding="utf-8", errors="replace") as out:
                _proc[0] = subprocess.Popen(command(exe, str(_settings().get("model") or MODEL)), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                            env={**os.environ, "LLAMA_API_KEY": secret()}, **flags)
        proc = _proc[0]
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if proc.poll() is not None:
            _why[0] = "model açılamadı; ekran kartı belleği ya da dosya eksik olabilir"
            return False
        if _alive():
            _warm()
            return True
        if say:
            say()
        time.sleep(0.5)
    _why[0] = "model zamanında yüklenmedi"
    return False


def _warm() -> None:
    """The part of the question that never changes is read now, not at his first word."""
    from core import skydive_swift
    try:
        ask(skydive_swift.HOW, "SÖZ: merhaba", most=1, timeout=60.0)
        _ready[0] = True
    except Exception as exc:                              # noqa: BLE001 - it is not ready then
        _swallowed(exc)


def ask(still: str, new: str, most: int = 160, timeout: float = 6.0) -> str:
    r = _http().post(URL + "/v1/chat/completions", timeout=timeout, headers={"Authorization": f"Bearer {secret()}"}, json={
        "model": "yerel", "messages": [{"role": "system", "content": still}, {"role": "user", "content": new}], "temperature": 0, "max_tokens": most, "cache_prompt": True,
        "chat_template_kwargs": {"enable_thinking": False}, "response_format": {"type": "json_object"}})
    r.raise_for_status()
    return str(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "")


def setup(say=print) -> tuple[bool, str]:
    """Install llama.cpp, download the model and open it once: what the button in the settings does. `say(text)`: how far it is."""
    import psutil
    room = shutil.disk_usage(Path.home())
    if not wanted() and room.free < DISK_GB * 1e9:
        return False, f"Diskte yer yetmiyor: {DISK_GB} GB boş yer gerekir, {room.free / 1e9:.0f} GB var."
    if psutil.virtual_memory().total < 15e9:
        return False, "Bu bilgisayarın belleği (RAM) bu model için az; en az 16 GB gerekir."
    if not program():
        if os.name != "nt" or not shutil.which("winget"):
            return False, "llama.cpp bulunamadı. Elle kur: github.com/ggml-org/llama.cpp"
        say("llama.cpp kuruluyor…")
        try:
            got = subprocess.run(INSTALL, capture_output=True, timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"llama.cpp kurulamadı: {type(exc).__name__}"
        if not program():
            return False, f"llama.cpp kurulamadı (winget {got.returncode}). Komut isteminde dene: winget install llama.cpp"
    from core import brains
    before = room.free
    told = [0.0]

    def progress():
        if time.monotonic() - told[0] > 3:
            told[0] = time.monotonic()
            down = max(0.0, before - shutil.disk_usage(Path.home()).free) / 1e9
            say(f"Model indiriliyor ve açılıyor… {down:.1f} GB indi. Bir kez iner; bu sayfayı kapatabilirsin.")
    was = brains.saved("yerel").get("model")
    brains.save("yerel", model=was or MODEL, off=False)
    if not start(wait=6 * 3600, say=progress) or not ready():
        if not was:
            brains.save("yerel", model="")                # not set up: Skydive must not begin to download by itself
        stop()
        return False, f"Açılamadı: {why() or 'model cevap vermedi'}. Günlük: yerel_model.log"
    began = time.monotonic()
    from core import skydive_swift
    ask(skydive_swift.HOW, 'EKRANDAKİLER:\n1 button "Ayarlar"\nSÖZ: ayarları aç')
    took = time.monotonic() - began
    rest()
    return True, f"Hazır. Bir emre {took:.1f} saniyede cevap verdi. Skydive açılınca kendisi açılır, kapanınca belleği geri verir."


def wake() -> None:
    """Skydive opens: load it beside, nobody waits for it."""
    if wanted():
        threading.Thread(target=start, name="local-brain", daemon=True).start()


def rest(after: float = STAY_S) -> None:
    """Skydive was closed: the card and the memory are free again a little later."""
    with _lock:
        if _proc[0] is None:
            return
        if _sleep[0] is not None:
            _sleep[0].cancel()
        _sleep[0] = threading.Timer(after, stop)
        _sleep[0].daemon = True
        _sleep[0].start()


def stop() -> None:
    with _lock:
        _ready[0] = False
        proc, _proc[0] = _proc[0], None
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()


import atexit  # noqa: E402

atexit.register(stop)
