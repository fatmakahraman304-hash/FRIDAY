"""Can a phone on the same network reach this computer? Windows' firewall, read and put right.

Windows writes a BLOCK rule for a program when its "allow access?" question is closed, and a block beats every allow rule there is: the page
is served, and the phone says "refused to connect". Rules are per program, so the shortcut (pythonw.exe) can be blocked while an editor
(python.exe) is not.

The rules are read from the registry, not from `netsh`: netsh answers in the computer's own language ("Kural Adı", "Eylem: Engelle"), so on a
Turkish Windows a reader of its English words finds nothing and says all is well. The registry's words are the same everywhere, need no
administrator and take milliseconds.

Reading never asks for anything. `open_door` changes the rules, asks through Windows' own dialog, and says "open" only after reading them again."""
from __future__ import annotations

import ntpath
import os
import subprocess
import sys
import threading
from typing import NamedTuple

from core.swallowed import note as _swallowed

RULES = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
POLICY = r"SOFTWARE\Policies\Microsoft\WindowsFirewall"          # a company's own rules
PROGRAM_RULE = "FRIDAY Dashboard Python"
PORT_RULE = "FRIDAY Dashboard Port {}"
OPEN, BLOCKED, CLOSED, OFF, UNKNOWN = "open", "blocked", "closed", "off", "unknown"
_HIDE = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
_busy = threading.Lock()
last: State | None = None                                       # what the phone's window shows, without reading anything itself


class Rule(NamedTuple):
    name: str
    block: bool
    program: str                                                # made comparable, "" for any
    written: str                                                # as the rule has it
    ports: frozenset                                            # of numbers, empty for any
    tcp: bool
    where: frozenset                                            # network kinds it is for ("private", "public", "domain"), empty for all


class State(NamedTuple):
    kind: str
    blocks: tuple = ()                                          # (rule name, program) of every rule that shuts this program out
    missing: tuple = ()                                         # ports nobody has opened


# ── reading ──────────────────────────────────────────────────────────────────
def parse(text: str) -> Rule | None:
    """One stored rule ("v2.31|Action=Block|Active=TRUE|Dir=In|Protocol=6|App=C:\\…|Name=…|"), if it is switched on and about coming in."""
    got: dict[str, list[str]] = {}
    for part in str(text).split("|")[1:]:
        key, eq, value = part.partition("=")
        if eq:
            got.setdefault(key.lower(), []).append(value)

    def one(key):
        return (got.get(key) or [""])[0]
    if one("active").upper() != "TRUE" or one("dir").lower() != "in" or one("action").lower() not in ("allow", "block"):
        return None
    if got.keys() & {"svc", "apppkgid", "luown"}:               # for one service or store app only: never about a Python
        return None
    ports = set()
    for value in [v for k, vs in got.items() if k.startswith("lport") for v in vs]:
        low, _, high = value.partition("-")
        if low.isdigit() and (high or low).isdigit() and int(high or low) - int(low) < 65536:
            ports.update(range(int(low), int(high or low) + 1))
        else:
            ports.add(-1)                                       # "RPC", "IPHTTPS"…: some port, not one of ours
    program = one("app")
    return Rule(one("name"), one("action").lower() == "block", _path(program) if program else "", program, frozenset(ports), one("protocol") in ("", "6"),
                frozenset(v.lower() for v in got.get("profile", ())))


def _path(text: str) -> str:
    return ntpath.normcase(ntpath.normpath(os.path.expandvars(str(text)) if "%" in str(text) else str(text)))


def judge(rules, programs, running: str, ports, here=frozenset()) -> State:
    """What these rules mean for a phone that comes to `ports`, answered by the program `running`, on the kinds of network connected now
    (`here`; empty when not known). A computer can be on two at once, home Wi-Fi and a virtual one: a block on either counts, an opening must cover both."""
    ours, here = {_path(p) for p in programs}, frozenset(here)
    blocks = tuple(dict.fromkeys((r.name, r.written) for r in rules if r.block and r.program in ours and (not r.where or not here or r.where & here)))
    allowed = [r for r in rules if not r.block and r.tcp and r.program in ("", _path(running)) and (not r.where or here and here <= r.where)]
    missing = tuple(p for p in ports if not any((not r.ports or p in r.ports) and (r.ports or r.program) for r in allowed))
    if any(_path(program) == _path(running) for _name, program in blocks):
        return State(BLOCKED, blocks, missing)
    return State(CLOSED, blocks, missing) if missing else State(OPEN, blocks)


def _registry(sub: str) -> dict:
    import winreg
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub) as key:
            for n in range(winreg.QueryInfoKey(key)[1]):
                name, value, _kind = winreg.EnumValue(key, n)
                out[name] = value
    except FileNotFoundError:
        return {}
    return out


def _on() -> bool:
    """Is Windows' own firewall on anywhere? With it off (another product guards the door) there is nothing here to put right."""
    known = [_registry(f"{RULES}\\{p}").get("EnableFirewall") for p in ("StandardProfile", "PublicProfile", "DomainProfile")]
    return any(v != 0 for v in known)


def _networks() -> frozenset:
    """The kinds of network connected now, from Windows' own firewall object."""
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            bits = int(win32com.client.Dispatch("HNetCfg.FwPolicy2").CurrentProfileTypes)
        finally:
            pythoncom.CoUninitialize()
        return frozenset(name for bit, name in ((1, "domain"), (2, "private"), (4, "public")) if bits & bit)
    except Exception as exc:
        _swallowed(exc)
        return frozenset()


def running() -> str:
    """The program that really runs: in a virtual environment sys.executable is only a starter, and the firewall looks at the other one."""
    if os.name == "nt":
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf)):
            return buf.value
    return sys.executable


def programs() -> list[str]:
    """Every Python FRIDAY may be started with: with a console window and without."""
    out = []
    for exe in (running(), sys.executable):
        folder, name = ntpath.split(exe) if os.name == "nt" else os.path.split(exe)
        for other in (name, "pythonw.exe" if name.lower() == "python.exe" else "python.exe" if name.lower() == "pythonw.exe" else name):
            path = os.path.join(folder, other)
            if path not in out and (other == name or os.path.isfile(path)):
                out.append(path)
    return out


def look(ports) -> State:
    """The door as it is now. Reads only, needs no administrator, and never raises."""
    if os.name != "nt":
        return State(UNKNOWN)
    try:
        if not _on():
            return State(OFF)
        stored = [*_registry(RULES + r"\FirewallRules").values(), *_registry(POLICY + r"\FirewallRules").values()]
        if not stored:
            return State(UNKNOWN)
        return judge([r for r in map(parse, stored) if r], programs(), running(), ports, _networks())
    except Exception as exc:
        _swallowed(exc)
        return State(UNKNOWN)


# ── putting it right ─────────────────────────────────────────────────────────
def _plain(name: str) -> bool:
    """A rule's name is written by whoever made it; one that could leave its quotes is not put into an administrator's command."""
    return bool(name) and not any(c in '"%!' or ord(c) < 32 for c in name)


def commands(state: State, paths, ports) -> list[str]:
    """netsh lines, blocks first: an allow rule beside a block changes nothing. Only this Python's own blocks go, not another program's."""
    rule = "advfirewall firewall"
    out = [f'{rule} delete rule name="{name}" dir=in program="{program}"' for name, program in state.blocks if _plain(name) and _plain(program)]
    for port in ports:
        name = PORT_RULE.format(int(port))
        out += [f'{rule} delete rule name="{name}" dir=in', f'{rule} add rule name="{name}" dir=in action=allow protocol=TCP localport={int(port)}']
    out.append(f'{rule} delete rule name="{PROGRAM_RULE}" dir=in')          # `add rule` appends: a second copy each time otherwise
    out += [f'{rule} add rule name="{PROGRAM_RULE}" dir=in action=allow program="{p}" enable=yes' for p in paths if _plain(p)]
    return out


def _system(name: str) -> str:
    import ctypes
    buf = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(buf, len(buf)):
        raise OSError("Windows klasörü bulunamadı")
    return os.path.join(buf.value, name)


def _is_administrator() -> bool:
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def _as_administrator(lines, timeout: float = 60.0) -> bool:
    """Run the lines after Windows' own question; False when it was answered no. They go as an argument, not in a file: a file in the temp
    folder could be changed by another program while the question is on the screen, and cmd would read its Turkish letters wrong."""
    import ctypes
    from ctypes import wintypes
    netsh = _system("netsh.exe")
    line = '/d /s /c "' + " & ".join(f'"{netsh}" {x}' for x in lines) + '"'
    if len(line) > 8000:
        raise ValueError("çok fazla engelleme kuralı var")
    if _is_administrator():
        subprocess.run(f'"{_system("cmd.exe")}" {line}', capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout, **_HIDE)
        return True

    class Info(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                    ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]
    info = Info(cbSize=ctypes.sizeof(Info), fMask=0x40 | 0x400, lpVerb="runas", lpFile=_system("cmd.exe"), lpParameters=line, nShow=0)
    shell, kernel = ctypes.WinDLL("shell32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.WaitForSingleObject.argtypes, kernel.CloseHandle.argtypes = [wintypes.HANDLE, wintypes.DWORD], [wintypes.HANDLE]
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        return False                                            # "Hayır"
    if info.hProcess:
        kernel.WaitForSingleObject(info.hProcess, int(timeout * 1000))
        kernel.CloseHandle(info.hProcess)
    return True


def open_door(ports, ask=None) -> State:
    """Put the rules right if they need it, and say how the door is now. Only from the owner opening the phone's window."""
    global last
    if not _busy.acquire(blocking=False):
        return look(ports)
    try:
        state = last = look(ports)
        if state.kind not in (BLOCKED, CLOSED):
            return state
        print(f"[Dashboard] Windows Firewall: {state.kind}; asking Windows for permission to open ports {', '.join(map(str, ports))}.")
        asked = (ask or _as_administrator)(commands(state, programs(), ports))
        state = last = look(ports)
        print(f"[Dashboard] Windows Firewall: {'answered no; ' if not asked else ''}{state.kind}.")
        return state
    except Exception as exc:
        _swallowed(exc)
        return look(ports)
    finally:
        _busy.release()


def words(state: State) -> str:
    """One sentence for the person about to scan the code; empty when nothing stands in the way."""
    names = ", ".join(sorted({n for n, _ in state.blocks if n}))
    if state.kind == BLOCKED:
        return ("Windows bu bilgisayara telefondan gelen bağlantıyı engelliyor. Açılan Windows sorusuna Evet de; çıkmadıysa bu pencereyi kapatıp yeniden aç. "
                + (f"Elle silmek için: Windows Defender Güvenlik Duvarı → Gelen Kuralları → {names}." if names else "")).strip()
    if state.kind == CLOSED:
        return "Telefonun bağlanabilmesi için Windows'un bir kere izin vermesi gerekiyor. Açılan Windows sorusuna Evet de; çıkmadıysa bu pencereyi kapatıp yeniden aç."
    return ""
