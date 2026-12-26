"""FreeLLMAPI (github.com/tashfeenahmed/freellmapi) on this computer: one address in front of many providers' free tiers.
Its router picks the best model that still has quota ("auto") and moves on when one is full. FRIDAY finds the port it
listens on, remembers which program it is, and opens it when it is closed."""
from __future__ import annotations

import re

from core.swallowed import note as _swallowed

PORTS = (31415, 3001)                     # the desktop app; Docker


_started = [0.0]


def remember() -> str:
    """While FreeLLMAPI runs, note which program it is (the one listening on its port, or a
    process named FreeLLMAPI), so FRIDAY can open that same program the next time it is closed."""
    try:
        import psutil
        ports = set(PORTS)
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


def _launcher() -> str:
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


def running(base: str = "") -> bool:
    import urllib.request
    import urllib.error
    try:
        urllib.request.urlopen((base or base_url("")) + "/models", timeout=4).close()
        return True
    except urllib.error.HTTPError:
        return True                                   # it answered (asks for the key)
    except Exception:
        return False


def start(wait: float = 0.0) -> str:
    """Open the FreeLLMAPI desktop app when it is not running (at most every 10 minutes).
    Returns what happened, for the log or the audit."""
    import os
    import time
    if running():
        remember()
        return "çalışıyor"
    if time.monotonic() - _started[0] < 600 and _started[0]:
        return "az önce başlatıldı, bekleniyor"
    app = _launcher()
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
        if running():
            return "başlatıldı ve çalışıyor"
        time.sleep(1)
    return "başlatıldı"


def base_url(value) -> str:
    """FreeLLMAPI runs on THIS computer only: accept 127.0.0.1/localhost on any port.
    An empty value means: find it (desktop app 31415, Docker 3001)."""
    value = str(value or "").strip().rstrip("/")
    m = re.fullmatch(r"https?://(127\.0\.0\.1|localhost)(:\d{2,5})?(/v1)?", value)
    if m:
        return f"http://127.0.0.1{m.group(2) or ''}/v1"
    if value:
        return ""
    import socket
    for port in PORTS:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return f"http://127.0.0.1:{port}/v1"
        except OSError:
            continue
    return f"http://127.0.0.1:{PORTS[0]}/v1"
