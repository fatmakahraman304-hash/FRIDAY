"""Wi-Fi and Bluetooth, switched on and off, and read back.

On Windows this used to be `Disable-NetAdapter`: it needs an administrator, FRIDAY does not run as one, the refusal went to a stream nobody
read, and the user was told it was done. This is the switch behind Windows' own quick settings (Windows.Devices.Radios): no administrator,
and it can be asked how it stands now."""
from __future__ import annotations

import os
import re
import subprocess
import sys

_HIDE = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if sys.platform == "win32" else {}
WIFI, BLUETOOTH = "wifi", "bluetooth"
NAMES = {WIFI: "Wi-Fi", BLUETOOTH: "Bluetooth"}
_KIND = {WIFI: "WiFi", BLUETOOTH: "Bluetooth"}

# PowerShell 5 (the one in Windows) can hold these objects; an answer that is still on its way is turned into a task it can wait for.
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$as = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-For($op, $type) { $t = $as.MakeGenericMethod($type).Invoke($null, @($op)); if (-not $t.Wait(8000)) { throw 'timeout' }; $t.Result }
[void][Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime]
[void][Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType = WindowsRuntime]
[void](Wait-For ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]))
$all = Wait-For ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$mine = @($all | Where-Object { $_.Kind -eq '%KIND%' })
if (-not $mine.Count) { 'STATE none'; exit }
if ('%SET%') { foreach ($r in $mine) { [void](Wait-For ($r.SetStateAsync('%SET%')) ([Windows.Devices.Radios.RadioAccessStatus])) }; Start-Sleep -Milliseconds 400 }
'STATE ' + $(if (@($mine | Where-Object { $_.State -eq 'On' }).Count) { 'On' } else { 'Off' })
"""


class NoRadio(RuntimeError):
    """This computer has none, or does not say."""


def _windows(kind: str, on: bool | None) -> bool:
    from core.redact import clean_env
    script = _SCRIPT.replace("%KIND%", _KIND[kind]).replace("%SET%", "" if on is None else "On" if on else "Off")
    exe = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "WindowsPowerShell", "v1.0", "powershell.exe")      # version 5: 7 cannot hold these
    r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script], stdin=subprocess.DEVNULL, env=clean_env(),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, **_HIDE)
    said = re.search(r"STATE (On|Off|none)", r.stdout)
    if said is None:
        raise NoRadio(f"{NAMES[kind]} durumu okunamadı: {(r.stderr or r.stdout).strip()[:160] or 'cevap yok'}")
    if said[1] == "none":
        raise NoRadio(f"bu bilgisayarda {NAMES[kind]} yok ya da sürücüsü kurulu değil")
    return said[1] == "On"


def _ask(*cmd: str) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise NoRadio(f"{cmd[0]} çalışmadı: {exc}") from None
    if r.returncode:
        raise NoRadio((r.stderr or r.stdout).strip()[:160] or f"{cmd[0]} {r.returncode}")
    return r.stdout


def _mac_port() -> str:
    got = re.search(r"Hardware Port: Wi-Fi\s+Device: (\S+)", _ask("networksetup", "-listallhardwareports"))
    if not got:
        raise NoRadio("bu bilgisayarda Wi-Fi yok")
    return got[1]


def _other(kind: str, on: bool | None) -> bool:
    word = "" if on is None else "on" if on else "off"
    if sys.platform == "darwin":
        if kind != WIFI:
            raise NoRadio("Mac'te Bluetooth'u buradan açıp kapatamıyorum")
        port = _mac_port()
        if word:
            _ask("networksetup", "-setairportpower", port, word)
        return _ask("networksetup", "-getairportpower", port).strip().endswith("On")
    if kind == WIFI:
        if word:
            _ask("nmcli", "radio", "wifi", word)
        return _ask("nmcli", "radio", "wifi").strip() == "enabled"
    if word:
        _ask("bluetoothctl", "power", word)
    return "Powered: yes" in _ask("bluetoothctl", "show")


def get(kind: str) -> bool:
    """Is it on? Raises NoRadio when there is none or the computer does not say."""
    return (_windows if sys.platform == "win32" else _other)(kind, None)


def put(kind: str, on: bool) -> bool:
    """Switch it, and say how it stands afterwards (not how it was asked to stand)."""
    return (_windows if sys.platform == "win32" else _other)(kind, bool(on))
