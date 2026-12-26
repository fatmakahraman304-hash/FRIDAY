"""Opt-in multi-provider pool for background text and the built-in code agent.

Only fixed, documented endpoints and model IDs are used automatically. A
provider's free account/credit settings still determine actual billing.
Credentials stay in config_manager; no prompts or secrets are kept in metrics.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

from datetime import datetime, timezone
import threading
import re

PREFIX = "prov:free:"
BASES = {
    "groq": "https://api.groq.com/openai/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "aether": "https://api.aetherapi.dev/v1",
    "ollama": "http://127.0.0.1:11434/v1",
    # FreeLLMAPI (github.com/tashfeenahmed/freellmapi) running on this computer:
    # one address in front of ~87 providers' free tiers; its router picks the
    # best model that still has quota ("auto") and moves on when one is full.
    "freellmapi": "http://127.0.0.1:31415/v1",     # the desktop app; Docker uses :3001
}
FREELLMAPI_PORTS = (31415, 3001)


_started = [0.0]


def remember_running_freellmapi() -> str:
    """While FreeLLMAPI runs, note which program it is (the one listening on its port, or a
    process named FreeLLMAPI), so FRIDAY can open that same program the next time it is closed."""
    try:
        import psutil
        ports = {31415, 3001}
        exe = ""
        try:
            for c in psutil.net_connections(kind="tcp"):
                if c.laddr and c.laddr.port in ports and c.status == psutil.CONN_LISTEN and c.pid:
                    exe = psutil.Process(c.pid).exe()
                    break
        except Exception as e:
            _swallowed(e)                              # some systems need rights for the port list
        if not exe:
            for pr in psutil.process_iter(["name", "exe"]):
                n = str(pr.info.get("name") or "").lower().replace(" ", "").replace("-", "")
                if "freellm" in n and pr.info.get("exe"):
                    exe = pr.info["exe"]
                    break
        if exe and not exe.lower().endswith(("python.exe", "pythonw.exe", "docker.exe", "com.docker.backend.exe")):
            from memory.config_manager import get_plugin_setting, save_plugin_config
            if get_plugin_setting("freellmapi", "exe", "") != exe:
                save_plugin_config("freellmapi", {"exe": exe})
            return exe
    except Exception as e:
        _swallowed(e)
    return ""


def _freellmapi_launcher() -> str:
    """The FreeLLMAPI desktop app's shortcut or program on this computer ('' when not found)."""
    import os
    from pathlib import Path
    try:
        from memory.config_manager import get_plugin_setting
        seen = str(get_plugin_setting("freellmapi", "exe", "") or "")
        if seen and Path(seen).is_file():
            return seen                                # the program FRIDAY saw running last time
    except Exception as e:
        _swallowed(e)
    if os.name != "nt":
        return ""
    env = os.environ.get
    roots = [Path(env("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
             Path(env("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
             Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop", Path.home() / "Masaüstü",
             Path(env("PUBLIC", "C:/Users/Public")) / "Desktop", Path(env("LOCALAPPDATA", "")) / "Programs"]
    for root in roots:
        if not str(root) or not root.is_dir():
            continue
        try:
            for f in root.rglob("*"):
                n = f.name.lower().replace(" ", "").replace("-", "")
                if "freellm" in n and f.suffix.lower() in (".lnk", ".exe") and "uninstall" not in n:
                    return str(f)
        except Exception as e:
            _swallowed(e)
    # installed programs and downloads: two levels deep only (these folders are large)
    for root in (Path(env("PROGRAMFILES", "")), Path(env("PROGRAMFILES(X86)", "")), Path.home() / "Downloads",
                 Path(env("LOCALAPPDATA", ""))):
        if not str(root) or not root.is_dir():
            continue
        for pattern in ("*freellm*/*.exe", "*FreeLLM*/*.exe", "*freellm*.exe", "*/*freellm*.exe"):
            try:
                for f in root.glob(pattern):
                    n = f.name.lower()
                    if "uninstall" not in n and "update" not in n:
                        return str(f)
            except Exception as e:
                _swallowed(e)
    return ""


def _store_app_id(exe: str) -> str:
    """'Family!App' of a Microsoft Store program from the path of its exe, read from its own manifest; '' when unknown.
    …\\WindowsApps\\Name_1.2.0.0_x64__hash\\app\\Name.exe → Name_hash!App"""
    import xml.etree.ElementTree as ET
    from pathlib import Path, PureWindowsPath
    parts = PureWindowsPath(exe).parts
    at = next((i for i, p in enumerate(parts) if p.lower() == "windowsapps"), -1)
    if at < 0 or at + 2 >= len(parts):
        return ""
    folder = parts[at + 1]
    m = re.fullmatch(r"([A-Za-z0-9.-]+)_[\d.]+_[^_]*_[^_]*_([a-z0-9]{13})", folder)
    if not m:
        return ""
    app = "App"                                            # what packagers call it when they do not choose a name
    try:
        root = Path(exe[:exe.lower().index(folder.lower()) + len(folder)])
        tree = ET.parse(root / "AppxManifest.xml")
        for node in tree.iter():
            if node.tag.rsplit("}", 1)[-1] == "Application" and node.get("Id"):
                app = node.get("Id")
                if PureWindowsPath(node.get("Executable") or "").name.lower() == PureWindowsPath(exe).name.lower():
                    break
    except (OSError, ValueError, ET.ParseError) as e:
        _swallowed(e)
    return f"{m.group(1)}_{m.group(2)}!{app}"


def running_freellmapi(base: str = "") -> bool:
    import urllib.request
    import urllib.error
    try:
        urllib.request.urlopen((base or freellmapi_base("")) + "/models", timeout=4).close()
        return True
    except urllib.error.HTTPError:
        return True                                   # it answered (asks for the key)
    except Exception:
        return False


def start_freellmapi(wait: float = 0.0) -> str:
    """Open the FreeLLMAPI desktop app when it is not running (at most every 10 minutes).
    Returns what happened, for the log or the audit."""
    import os
    import time
    if running_freellmapi():
        remember_running_freellmapi()
        return "çalışıyor"
    if time.monotonic() - _started[0] < 600 and _started[0]:
        return "az önce başlatıldı, bekleniyor"
    app = _freellmapi_launcher()
    if not app:
        return "bu bilgisayarda bulunamadı"
    try:
        # A Microsoft Store program may not be started from its folder ("Erişim engellendi"): Windows
        # opens it by its app id, the way the Start menu does.
        packaged = _store_app_id(app) if "windowsapps" in app.lower() else ""
        os.startfile("shell:AppsFolder\\" + packaged if packaged else app)      # type: ignore[attr-defined]  (Windows only)
        _started[0] = time.monotonic()
    except Exception as e:
        return f"açılamadı ({str(e)[:60]})"
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if running_freellmapi():
            return "başlatıldı ve çalışıyor"
        time.sleep(1)
    return "başlatıldı"


def freellmapi_base(value) -> str:
    """FreeLLMAPI runs on THIS computer only: accept 127.0.0.1/localhost on any port.
    An empty value means: find it (desktop app 31415, Docker 3001)."""
    value = str(value or "").strip().rstrip("/")
    m = re.fullmatch(r"https?://(127\.0\.0\.1|localhost)(:\d{2,5})?(/v1)?", value)
    if m:
        return f"http://127.0.0.1{m.group(2) or ''}/v1"
    if value:
        return ""
    import socket
    for port in FREELLMAPI_PORTS:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return f"http://127.0.0.1:{port}/v1"
        except OSError:
            continue
    return BASES["freellmapi"]
FAST = (
    ("freellmapi", "auto"),
    ("groq", "openai/gpt-oss-20b"),
    ("cloudflare", "@cf/openai/gpt-oss-20b"),
    ("groq", "qwen/qwen3.8-27b"),
    ("groq", "openai/gpt-oss-120b"),
    ("aether", "qwen3.8-35b-a3b-free"),
    ("openrouter", "openrouter/free"),
)
SMART = (
    ("freellmapi", "auto"),
    ("groq", "openai/gpt-oss-120b"),
    ("cloudflare", "@cf/openai/gpt-oss-120b"),
    ("groq", "qwen/qwen3.8-27b"),
    ("aether", "qwen3.8-27b-free"),
    ("groq", "openai/gpt-oss-20b"),
    ("openrouter", "openrouter/free"),
)
CODING = (
    ("freellmapi", "auto"),
    ("cloudflare", "@cf/openai/gpt-oss-120b"),      # before Groq: the same model, and Groq's free 8,000 tokens a minute are over after two or three steps of code
    ("groq", "openai/gpt-oss-120b"),
    ("groq", "qwen/qwen3.8-27b"),
    ("aether", "minimax-m3-free"),
    ("openrouter", "openrouter/free"),
)
GEMINI_TEXT = ("gemini-4-hydrogen", "gemini-3.8-flash",
               "gemini-3.5-flash-lite", "gemini-3.5-flash",
               "gemini-3.1-flash-lite", "gemini-2.5-flash",
               "gemini-2.5-flash-lite")


def cloudflare_base(value):
    """Accept only the official account-specific API base (or account ID)."""
    value = str(value or "").strip().rstrip("/")
    if re.fullmatch(r"[0-9a-fA-F]{32}", value):
        value = "https://api.cloudflare.com/client/v4/accounts/" + value + "/ai/v1"
    if re.fullmatch(r"https://api\.cloudflare\.com/client/v4/accounts/[0-9a-fA-F]{32}/ai/v1", value):
        return value
    return ""


def settings():
    from memory.config_manager import get_providers
    return get_providers()


def enabled(block=None):
    if block is None:
        block = settings()
    return block.get("free_multi") is True


def specs(role="smart", block=None):
    """(provider, model, endpoint, key) in role order; never discover paid IDs."""
    if block is None:
        block = settings()
    if not enabled(block):
        return []
    creds = block.get("creds") or {}
    out = []
    for provider, model in {"fast": FAST, "coding": CODING}.get(role, SMART):
        cfg = creds.get("openai_compat@" + provider) or {}
        key = str(cfg.get("api_key") or "").strip()
        if provider == "cloudflare":
            base = cloudflare_base(cfg.get("base_url"))
        elif provider == "freellmapi":
            saved = str(cfg.get("base_url") or "").strip().rstrip("/")
            # the two well-known addresses mean "wherever it runs": look for it
            base = freellmapi_base("" if saved in ("http://127.0.0.1:3001/v1", "http://127.0.0.1:31415/v1")
                                   else saved)
        else:
            base = str(cfg.get("base_url") or BASES[provider]).rstrip("/")
            if base != BASES[provider]:
                base = ""
        if key and base:
            out.append((provider, model, base, key))
    cfg = creds.get("openai_compat@ollama") or {}
    base = str(cfg.get("base_url") or BASES["ollama"]).rstrip("/")
    model = str(cfg.get("model") or "").strip()
    if model and base == BASES["ollama"]:
        out.append(("ollama", model, base, ""))
    return out


def rung(spec):
    return PREFIX + spec[0] + ":" + spec[1]


def text_only(contents):
    # Conservative: do not route binary, image, or SDK content objects to
    # text-only models. Existing Gemini path retains its media capabilities.
    return isinstance(contents, str) or (
        isinstance(contents, (list, tuple)) and
        all(isinstance(item, str) for item in contents))


_lock = threading.Lock()
_day = ""
_usage = {}


def record_usage(base, model, usage):
    if not isinstance(usage, dict):
        return
    provider = ("cloudflare" if cloudflare_base(base) else
                next((p for p, url in BASES.items() if url == base), None))
    if provider is None:
        return
    def count(key):
        try:
            return max(0, int(usage.get(key) or 0))
        except (TypeError, ValueError, OverflowError):
            return 0
    total = count("total_tokens") or count("prompt_tokens") + count("completion_tokens")
    with _lock:
        _roll_day()
        row = _usage.setdefault(provider + ":" + model, {"requests": 0, "tokens": 0})
        row["requests"] += 1
        row["tokens"] += total


def _roll_day():
    global _day
    today = datetime.now(timezone.utc).date().isoformat()
    if _day != today:
        _usage.clear()
        _day = today


def usage_report():
    """Provider-reported tokens in this process since UTC midnight."""
    with _lock:
        _roll_day()
        return {key: dict(value) for key, value in _usage.items()}
