"""What a user plugin may do, as the plugin declares it and the user approves it.

A plugin asks in its PLUGIN dict, under "permissions"; nothing asked for is nothing granted:

    PLUGIN = {..., "permissions": {
        "read":    ["~/Documents/notlar"],      # folders it may read through FRIDAY
        "write":   ["~/Documents/notlar"],      # folders it may write through FRIDAY
        "network": ["api.frankfurter.app"],     # hosts it may fetch over HTTPS through FRIDAY
        "tools":   ["weather_report"],          # FRIDAY tools it may call
        "limits":  {"memory_mb": 256, "cpu_seconds": 20, "timeout_seconds": 30},
    }}

The plugin itself never touches a file, a socket or another process: the operating system
sandbox takes those away (see linux.py, windows.py, macos.py). What it is granted, it asks the
FRIDAY process for, one request at a time, and FRIDAY checks every request here first.

Some things are never granted, whatever the plugin asks and the user clicks:
  * FRIDAY's own secrets and stores (settings with the API keys, memory, browser profiles,
    SSH/GPG keys, the install folder);
  * running commands, the camera, the microphone, the screen, the keyboard and mouse
    (no broker exists for them — a plugin that asks for one is refused at inspection, so it
    cannot look approved while it does nothing);
  * tools that would hand it more power than it was given (installing, updating, writing
    code, controlling the computer, sending messages).
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import ipaddress
import os
import re
from pathlib import Path

KNOWN = {"read", "write", "network", "tools", "limits"}
# asked for, but there is no safe way to give them: refused at inspection, never silently ignored
UNSUPPORTED = {"commands", "subprocess", "camera", "microphone", "screen", "keyboard", "mouse",
               "clipboard", "devices", "shell", "env", "secrets"}

DEFAULT_LIMITS = {"memory_mb": 256, "cpu_seconds": 20, "timeout_seconds": 30,
                  "file_mb": 4, "http_kb": 1024, "calls": 200}
MAX_LIMITS = {"memory_mb": 1024, "cpu_seconds": 300, "timeout_seconds": 300,
              "file_mb": 32, "http_kb": 8192, "calls": 2000}

# tools a plugin can never call: each would give it more than its own permissions
NEVER_TOOLS = {
    "computer_control", "computer_settings", "desktop_control", "file_controller", "code_helper",
    "dev_agent", "github_develop", "learn_new_skill", "install_package", "self_update",
    "plugin_review", "send_message", "browser_control", "web_agent", "screen_agent",
    "windows_power", "pc_extra", "disk_cleanup", "phone_control", "android_device",
    "send_to_device", "file_to_device", "clipboard_bridge", "background_tasks", "routines",
    "job_control", "coding_setup", "apps", "smart_home", "wiz_light", "camera_scan", "holo_desk",
}

_HOST = re.compile(r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_TOOL = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")


class PermissionError_(ValueError):
    """A permission that cannot be given; the message says which and why (Turkish, for the user)."""


def secret_places() -> list[Path]:
    """Folders and files no plugin may reach, even inside a folder the user granted."""
    home = Path.home()
    root = Path(__file__).resolve().parents[2]
    from core import identity
    places = [root, home / ".ssh", home / ".gnupg", home / ".aws", home / ".config" / "gcloud",
              home / ".friday", home / ".friday_profiles", home / identity.LEGACY_HOME_DIR,
              home / identity.LEGACY_PROFILES_DIR, home / ".git-credentials", home / ".netrc"]
    try:
        from core.identity import data_home
        places.append(data_home())
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)
    for var in ("LOCALAPPDATA", "APPDATA"):
        base = os.environ.get(var)
        if base:
            places += [Path(base) / "FridayAssistant", Path(base) / identity.LEGACY_DATA_DIR, Path(base) / "FRIDAY",
                       Path(base) / "Google" / "Chrome", Path(base) / "Microsoft" / "Credentials",
                       Path(base) / "Microsoft" / "Protect"]
    out = []
    for p in places:
        try:
            out.append(Path(os.path.realpath(p)))
        except OSError as _swallowed_exc:
            _swallowed(_swallowed_exc)
    return out


def _folder(value) -> Path:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise PermissionError_("Klasör izni boş ya da geçersiz.")
    p = Path(os.path.expanduser(value.strip()))
    if not p.is_absolute():
        raise PermissionError_(f"Klasör izni tam yol olmalı: {value}")
    real = Path(os.path.realpath(p))
    if real == Path(real.anchor):
        raise PermissionError_("Bir diskin tamamına izin verilemez.")
    if real == Path(os.path.realpath(Path.home())):
        raise PermissionError_("Ev klasörünün tamamına izin verilemez; bir alt klasör seç.")
    for secret in secret_places():
        if _inside(real, secret) or _inside(secret, real):
            raise PermissionError_(f"Bu klasör FRIDAY'in gizli bilgilerini içeriyor ya da onların içinde: {value}")
    return real


def _inside(path: Path, folder: Path) -> bool:
    try:
        path.relative_to(folder)
        return True
    except ValueError:
        return False


def parse(meta: dict) -> dict:
    """The permissions a PLUGIN dict asks for, checked and normalised. Raises PermissionError_
    (with a Turkish reason) for anything that cannot be granted."""
    raw = meta.get("permissions", {}) if isinstance(meta, dict) else {}
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise PermissionError_("PLUGIN['permissions'] bir sözlük olmalı.")
    asked = set(raw)
    bad = asked & UNSUPPORTED
    if bad:
        raise PermissionError_("Bu izinler verilemiyor (FRIDAY'de güvenli yolu yok): " + ", ".join(sorted(bad)))
    unknown = asked - KNOWN
    if unknown:
        raise PermissionError_("Bilinmeyen izin: " + ", ".join(sorted(unknown)))
    out = {"read": [], "write": [], "network": [], "tools": [], "limits": dict(DEFAULT_LIMITS)}
    for key in ("read", "write"):
        items = raw.get(key, [])
        if not isinstance(items, list) or len(items) > 16:
            raise PermissionError_(f"'{key}' en çok 16 klasörlük bir liste olmalı.")
        out[key] = sorted({str(_folder(v)) for v in items})
    hosts = raw.get("network", [])
    if not isinstance(hosts, list) or len(hosts) > 16:
        raise PermissionError_("'network' en çok 16 adreslik bir liste olmalı.")
    for h in hosts:
        h = str(h).strip().lower()
        if not _HOST.fullmatch(h):
            raise PermissionError_(f"Geçersiz ağ adresi (yalnız alan adı, ör. api.ornek.com): {h}")
        try:
            ipaddress.ip_address(h)
            is_ip = True
        except ValueError:
            is_ip = False
        if is_ip or h.replace(".", "").isdigit():
            raise PermissionError_(f"IP adresine izin verilmez, alan adı gerekli: {h}")
        if h == "localhost" or h.endswith((".local", ".localhost", ".internal", ".lan", ".home")):
            raise PermissionError_(f"Yerel ağ adresine izin verilmez: {h}")
        out["network"].append(h)
    out["network"] = sorted(set(out["network"]))
    tools = raw.get("tools", [])
    if not isinstance(tools, list) or len(tools) > 16:
        raise PermissionError_("'tools' en çok 16 araçlık bir liste olmalı.")
    for t in tools:
        if not isinstance(t, str) or not _TOOL.fullmatch(t):
            raise PermissionError_(f"Geçersiz araç adı: {t}")
        if t in NEVER_TOOLS:
            raise PermissionError_(f"'{t}' aracı eklentiye verilemez: eklentiye kendi izinlerinden fazlasını verir.")
    out["tools"] = sorted(set(tools))
    limits = raw.get("limits", {})
    if not isinstance(limits, dict):
        raise PermissionError_("'limits' bir sözlük olmalı.")
    for k, v in limits.items():
        if k not in DEFAULT_LIMITS:
            raise PermissionError_(f"Bilinmeyen sınır: {k}")
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
            raise PermissionError_(f"Sınır pozitif bir sayı olmalı: {k}")
        out["limits"][k] = min(type(DEFAULT_LIMITS[k])(v), MAX_LIMITS[k])
    return out


def describe(perms: dict) -> list[str]:
    """One Turkish line per thing the plugin will be able to do, for the approval dialog."""
    lines = []
    for p in perms["read"]:
        lines.append(f"Okuyabilir: {p}")
    for p in perms["write"]:
        lines.append(f"Yazabilir: {p}")
    for h in perms["network"]:
        lines.append(f"İnternetten okuyabilir (yalnız HTTPS): {h}")
    for t in perms["tools"]:
        lines.append(f"FRIDAY aracını çağırabilir: {t}")
    lim = perms["limits"]
    lines.append(f"Sınırlar: {lim['memory_mb']} MB bellek, {lim['cpu_seconds']} sn işlemci, "
                 f"{lim['timeout_seconds']} sn süre")
    if not (perms["read"] or perms["write"] or perms["network"] or perms["tools"]):
        lines.insert(0, "Dosyalara, internete ve FRIDAY araçlarına erişimi yok (yalnız hesap yapar).")
    return lines


def may_read(perms: dict, path: str) -> Path:
    return _check_path(perms, path, ("read", "write"))


def may_write(perms: dict, path: str) -> Path:
    return _check_path(perms, path, ("write",))


def _check_path(perms: dict, path: str, keys) -> Path:
    if not isinstance(path, str) or not path or "\x00" in path or len(path) > 1024:
        raise PermissionError_("geçersiz yol")
    real = Path(os.path.realpath(os.path.expanduser(path)))
    for secret in secret_places():
        if _inside(real, secret):
            raise PermissionError_("gizli bilgilere erişim yasak")
    for key in keys:
        for folder in perms.get(key, []):
            if _inside(real, Path(folder)):
                return real
    raise PermissionError_("bu yol için izin yok")


def may_fetch(perms: dict, url: str) -> str:
    from urllib.parse import urlsplit
    if not isinstance(url, str) or len(url) > 2048:
        raise PermissionError_("geçersiz adres")
    u = urlsplit(url)
    if u.scheme != "https" or u.username or u.password or not u.hostname:
        raise PermissionError_("yalnız kullanıcı adı/parola taşımayan HTTPS adreslerine izin var")
    host = u.hostname.lower()
    if host not in perms.get("network", []):
        raise PermissionError_(f"'{host}' için ağ izni yok")
    if u.port not in (None, 443):
        raise PermissionError_("yalnız 443 numaralı bağlantı noktası")
    return host


def may_call(perms: dict, tool: str) -> str:
    if tool in NEVER_TOOLS or tool not in perms.get("tools", []):
        raise PermissionError_(f"'{tool}' aracı için izin yok")
    return tool
