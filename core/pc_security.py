"""
A look at how safe this computer is, without changing anything: is the virus guard on, is the firewall on, what starts with Windows,
which programs listen to the network. And two things for passwords: has this one leaked, and a new strong one.

A password never goes to the model, the log or the screen: it is read from the clipboard, and of its SHA-1 only the first five signs
leave the computer (the k-anonymity of haveibeenpwned.com), which some eight hundred other passwords share.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import string
import subprocess
import sys
import threading
from pathlib import Path

from core.swallowed import note as _swallowed

WIN = os.name == "nt"
_QUERY = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$d = Get-MpComputerStatus
$guard = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | ForEach-Object { @{ name = "$($_.displayName)"; state = [int64]$_.productState } })
$fire = @(Get-NetFirewallProfile | ForEach-Object { @{ name = "$($_.Name)"; on = ("$($_.Enabled)" -eq 'True') } })
$start = @(Get-CimInstance Win32_StartupCommand | ForEach-Object { @{ name = "$($_.Name)"; command = "$($_.Command)" } })
$uac = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System').EnableLUA
$rdp = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server').fDenyTSConnections
@{ defender = $(if ($d) { @{ on = [bool]$d.RealTimeProtectionEnabled; age = [int64]$d.AntivirusSignatureAge } } else { $null }); guard = $guard; firewall = $fire; startup = $start; uac = $uac; rdp = $rdp } | ConvertTo-Json -Depth 4 -Compress
"""
# Not where a program that starts by itself is usually kept, or not how it is usually started: worth a look, no proof of anything.
_ODD = re.compile(r"\\temp\\|\\downloads\\|\\indirilenler\\|\\users\\public\\|\b(wscript|cscript|mshta|regsvr32)(\.exe)?\b|powershell.*-e(nc|ncodedcommand)?\s", re.I)


def windows_state(timeout: float = 40) -> dict:
    from core.redact import clean_env
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    out = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", _QUERY], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                         env=clean_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    line = next((x for x in reversed(out.stdout.decode("utf-8", "replace").splitlines()) if x.lstrip("\ufeff ").startswith("{")), "")
    if not line:
        raise RuntimeError("Windows güvenlik bilgisi alınamadı")
    return json.loads(line.lstrip("\ufeff "))


def _rows(value) -> list[dict]:
    """ConvertTo-Json of Windows PowerShell gives a list of one as the one."""
    return [r for r in (value if isinstance(value, list) else [value]) if isinstance(r, dict)]


def judge(state: dict) -> tuple[list[str], list[str]]:
    """(what needs a hand, what is fine). What Windows did not say is said to be unknown, never fine."""
    bad, good = [], []
    others = [g["name"] for g in _rows(state.get("guard")) if g.get("name") and "defender" not in g["name"].lower() and (int(g.get("state") or 0) >> 12) & 0xF == 1]
    d = state.get("defender")
    if isinstance(d, dict) and d.get("on"):
        age = int(d.get("age") or 0)
        (bad if age > 7 else good).append(f"Defender açık ama virüs tanımları {age} günlük; güncellenmeli" if age > 7 else "Virüs koruması açık ve güncel (Defender)")
    elif others:
        good.append(f"Virüs koruması: {', '.join(others)}")
    elif isinstance(d, dict):
        bad.append("Virüs koruması kapalı: Windows Güvenliği → Virüs ve tehdit koruması")
    else:
        bad.append("Virüs korumasının durumu okunamadı; Windows Güvenliği'nden bir bak")
    fire = _rows(state.get("firewall"))
    off = [{"Domain": "etki alanı", "Private": "özel", "Public": "ortak"}.get(f.get("name"), str(f.get("name"))) for f in fire if not f.get("on")]
    if off:
        bad.append(f"Güvenlik duvarı kapalı ({', '.join(off)} ağ)")
    elif fire:
        good.append("Güvenlik duvarı açık")
    else:
        bad.append("Güvenlik duvarının durumu okunamadı")
    if state.get("uac") == 0:
        bad.append("Yönetici izni sorusu (UAC) kapalı: her program sormadan her şeyi değiştirebilir")
    elif state.get("uac") is not None:
        good.append("Yönetici izni sorusu açık")
    if state.get("rdp") == 0:
        bad.append("Uzak Masaüstü açık; kullanmıyorsan kapat (Ayarlar → Sistem → Uzak Masaüstü)")
    return bad, good


def startup(state: dict) -> list[tuple[str, bool]]:
    """[(name, worth a look)], those first."""
    rows = {}
    for r in _rows(state.get("startup")):
        name = " ".join(str(r.get("name") or "").split())[:60]
        if name:
            rows[name] = rows.get(name, False) or bool(_ODD.search(str(r.get("command") or "")))
    return sorted(rows.items(), key=lambda x: (not x[1], x[0].casefold()))


def listening() -> list[tuple[str, list[int], bool]]:
    """[(program, ports, is it FRIDAY)] that other devices on the network could reach; what only this computer hears is left out."""
    import psutil
    me = psutil.Process()
    mine = {me.pid, *(c.pid for c in me.children(recursive=True))}
    found: dict[str, tuple[set, bool]] = {}
    for c in psutil.net_connections(kind="inet"):
        if c.status != psutil.CONN_LISTEN or not c.laddr or str(c.laddr.ip).startswith("127.") or c.laddr.ip == "::1":
            continue
        try:
            name = "FRIDAY" if c.pid in mine else psutil.Process(c.pid).name() if c.pid else "Windows"
        except psutil.Error:
            name = "bilinmeyen program"
        ports, ours = found.get(name, (set(), False))
        found[name] = (ports | {c.laddr.port}, ours or c.pid in mine)
    return sorted(((n, sorted(p), o) for n, (p, o) in found.items()), key=lambda x: x[0].casefold())


def _seen_path() -> Path:
    from core.identity import data_home
    return Path(data_home()) / "guvenlik_son.json"


def since_last(starts: list[str], net: list[str]) -> list[str]:
    """What is new since the last look, and the present kept for the next one. An empty list was not read: it neither counts nor is kept."""
    from core.statefile import read, write
    path = _seen_path()
    seen = read(path, {})
    seen = seen if isinstance(seen, dict) else {}
    out, now = [], dict(seen)
    for kind, names, word in (("starts", starts, "Açılışa eklenmiş"), ("net", net, "Ağdan ulaşılabilir olmuş")):
        if not names:
            continue
        old = seen.get(kind)
        if isinstance(old, list):
            fresh = [n for n in names if n not in old]
            if fresh:
                out.append(f"{word}: {', '.join(fresh[:8])}. Sen kurmadıysan söyle, birlikte bakalım")
        now[kind] = sorted({*(old if isinstance(old, list) else []), *names})[:400]      # a program that comes and goes is told once
    if now != seen:
        write(path, now)
    return out


# ── passwords ─────────────────────────────────────────────────────────────────
def _range(prefix: str) -> str:
    import urllib.request

    from core import tls
    req = urllib.request.Request("https://api.pwnedpasswords.com/range/" + prefix, headers={"User-Agent": "FRIDAY/1.0", "Add-Padding": "true"})
    with urllib.request.urlopen(req, timeout=12, context=tls.context()) as r:
        return r.read().decode("ascii", "replace")


def leaked(password: str) -> int:
    """How many times it stands in known leaks; 0 when in none."""
    mark = hashlib.sha1(password.encode("utf-8", "surrogatepass"), usedforsecurity=False).hexdigest().upper()
    for line in _range(mark[:5]).splitlines():
        rest, _, n = line.strip().partition(":")
        if rest == mark[5:] and n.isdigit():
            return int(n)
    return 0


def new_password(length: int = 20) -> str:
    """Letters that cannot be mistaken for each other, all four kinds in it."""
    kinds = ["abcdefghjkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!#%+-=?@_"]
    while True:
        out = "".join(secrets.choice("".join(kinds)) for _ in range(length))
        if all(any(c in k for c in out) for k in kinds) and out[0] in string.ascii_letters:
            return out


def clipboard_read() -> str:
    import pyperclip
    return str(pyperclip.paste() or "")


def clipboard_write_secret(text: str) -> None:
    """On Windows it is kept out of the clipboard history (Win+V) and is not sent to other devices."""
    if not WIN:
        import pyperclip
        pyperclip.copy(text)
        return
    import win32clipboard as cb
    cb.OpenClipboard()
    try:
        cb.EmptyClipboard()
        cb.SetClipboardText(text, cb.CF_UNICODETEXT)
        for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
            cb.SetClipboardData(cb.RegisterClipboardFormat(name), b"\x00\x00\x00\x00")
    finally:
        cb.CloseClipboard()


def forget_later(text: str, seconds: float = 90) -> threading.Timer:
    """The clipboard is emptied after a while, unless the user has copied something else since."""
    def go():
        try:
            if clipboard_read() == text:
                clipboard_write_secret(" ")
        except Exception as exc:
            _swallowed(exc)
    t = threading.Timer(seconds, go)
    t.daemon = True
    t.start()
    return t


def platform_ok() -> bool:
    return sys.platform == "win32"
