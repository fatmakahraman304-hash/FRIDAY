"""Windows: how the sandboxed worker is started.

  * AppContainer — the process gets a low-box token of its own: it cannot open the user's
    files, FRIDAY's folder, the registry hives that hold secrets, other processes, or the network
    (it is given no capabilities, not even internetClient). It can read only what is explicitly
    granted to app containers: here a private copy of Python's standard library ("runtime").
  * Job Object — memory cap, CPU rate cap and a CPU-time cap, at most ONE process (so it cannot
    start another), no UI access (clipboard, desktop, global atoms), killed when FRIDAY lets go.
  * Child-process policy — the kernel refuses any child process even before the job would.

The runtime copy lives in %LOCALAPPDATA%\\FridaySandbox (outside FRIDAY's own folders) and only
"ALL APPLICATION PACKAGES" gets read access to it; nothing of the user's is re-permissioned.
If any step fails, start() raises and the plugin does not run — there is no unsandboxed fallback.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import ctypes
import hashlib
import os
import shutil
import subprocess
import sys
from ctypes import wintypes as wt
from pathlib import Path

ALL_APP_PACKAGES = "S-1-15-2-1"
_SKIP_LIB = {"site-packages", "test", "tests", "tkinter", "idlelib", "ensurepip", "turtledemo",
             "lib2to3", "__pycache__", "venv", "pydoc_data", "unittest"}


_K32 = None


def _k32():
    """kernel32 with every signature spelled out: handles are 64-bit, and an undeclared
    argument would be passed as a 32-bit int."""
    global _K32
    if _K32 is not None:
        return _K32
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    H, D, B, P = wt.HANDLE, wt.DWORD, wt.BOOL, ctypes.c_void_p
    sig = {
        "CreatePipe": (B, [ctypes.POINTER(H), ctypes.POINTER(H), P, D]),
        "SetHandleInformation": (B, [H, D, D]),
        "InitializeProcThreadAttributeList": (B, [P, D, D, ctypes.POINTER(ctypes.c_size_t)]),
        "UpdateProcThreadAttribute": (B, [P, D, ctypes.c_size_t, P, ctypes.c_size_t, P, P]),
        "DeleteProcThreadAttributeList": (None, [P]),
        "CreateProcessW": (B, [wt.LPCWSTR, wt.LPWSTR, P, P, B, D, P, wt.LPCWSTR, P, P]),
        "CreateJobObjectW": (H, [P, wt.LPCWSTR]),
        "SetInformationJobObject": (B, [H, ctypes.c_int, P, D]),
        "AssignProcessToJobObject": (B, [H, H]),
        "TerminateJobObject": (B, [H, ctypes.c_uint]),
        "TerminateProcess": (B, [H, ctypes.c_uint]),
        "ResumeThread": (D, [H]),
        "CloseHandle": (B, [H]),
        "WaitForSingleObject": (D, [H, D]),
        "GetExitCodeProcess": (B, [H, ctypes.POINTER(D)]),
    }
    for name, (res, args) in sig.items():
        fn = getattr(k, name)
        fn.restype, fn.argtypes = res, args
    _K32 = k
    return k


def runtime_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    exe = os.path.realpath(getattr(sys, "_base_executable", "") or sys.executable)
    tag = hashlib.sha256(f"{exe}|{sys.version}".encode()).hexdigest()[:10]
    return base / "FridaySandbox" / f"runtime-{sys.version_info.major}{sys.version_info.minor}-{tag}"


def ensure_runtime() -> Path:
    """A private, read-only-to-sandboxes copy of the interpreter and its standard library."""
    dest = runtime_dir()
    done = dest / ".ready"
    if done.exists():
        return dest
    src = Path(sys.base_prefix)
    tmp = dest.with_name(dest.name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for f in src.iterdir():
        if f.is_file() and f.suffix.lower() in (".exe", ".dll") and f.name.lower() != "pythonw.exe":
            shutil.copy2(f, tmp / f.name)
    if (src / "DLLs").is_dir():
        shutil.copytree(src / "DLLs", tmp / "DLLs", ignore=shutil.ignore_patterns("tcl*", "tk*", "_tkinter*"))

    def ignore(folder, names):
        return [n for n in names if n in _SKIP_LIB or n.endswith((".pyc",))]
    shutil.copytree(src / "Lib", tmp / "Lib", ignore=ignore)
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)
    r = subprocess.run(["icacls", str(dest), "/grant", f"*{ALL_APP_PACKAGES}:(OI)(CI)(RX)", "/T", "/Q"],
                       capture_output=True, text=True, errors="replace", timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise OSError("sandbox runtime permissions: " + (r.stderr or r.stdout)[:200])
    done.write_text("1", encoding="utf-8")
    return dest


# ── Win32 structures ─────────────────────────────────────────────────────────────────────
class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wt.DWORD), ("lpSecurityDescriptor", wt.LPVOID), ("bInheritHandle", wt.BOOL)]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR), ("lpTitle", wt.LPWSTR),
                ("dwX", wt.DWORD), ("dwY", wt.DWORD), ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD),
                ("dwXCountChars", wt.DWORD), ("dwYCountChars", wt.DWORD), ("dwFillAttribute", wt.DWORD),
                ("dwFlags", wt.DWORD), ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", wt.HANDLE), ("hStdOutput", wt.HANDLE),
                ("hStdError", wt.HANDLE)]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wt.HANDLE), ("hThread", wt.HANDLE), ("dwProcessId", wt.DWORD), ("dwThreadId", wt.DWORD)]


class SECURITY_CAPABILITIES(ctypes.Structure):
    _fields_ = [("AppContainerSid", ctypes.c_void_p), ("Capabilities", ctypes.c_void_p),
                ("CapabilityCount", wt.DWORD), ("Reserved", wt.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                    "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD)]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION), ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(ctypes.Structure):
    _fields_ = [("ControlFlags", wt.DWORD), ("CpuRate", wt.DWORD)]


class JOBOBJECT_BASIC_UI_RESTRICTIONS(ctypes.Structure):
    _fields_ = [("UIRestrictionsClass", wt.DWORD)]


EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008      # no console at all: no conhost.exe child for the policy to refuse
CREATE_UNICODE_ENVIRONMENT = 0x00000400
STARTF_USESTDHANDLES = 0x00000100
HANDLE_FLAG_INHERIT = 0x1
ATTR_HANDLE_LIST = 0x00020002
ATTR_SECURITY_CAPABILITIES = 0x00020009
ATTR_CHILD_PROCESS_POLICY = 0x0002000E
CHILD_PROCESS_RESTRICTED = 0x01
JOB_LIMIT_PROCESS_TIME = 0x00000002
JOB_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
JOB_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JobObjectBasicUIRestrictions = 4
JobObjectExtendedLimitInformation = 9
JobObjectCpuRateControlInformation = 15
CPU_RATE_ENABLE, CPU_RATE_HARD_CAP = 0x1, 0x4
HRESULT_ALREADY_EXISTS = 0x800700B7 - (1 << 32)
UI_LIMITS = 0x02 | 0x04 | 0x08 | 0x10 | 0x20 | 0x80


def _check(ok, what):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error(), what)


def container_sid(name: str):
    """The AppContainer SID for one plugin (the profile is made once, then reused)."""
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    sid = ctypes.c_void_p()
    hr = userenv.CreateAppContainerProfile(ctypes.c_wchar_p(name), ctypes.c_wchar_p(name),
                                           ctypes.c_wchar_p("FRIDAY eklenti yalıtımı"), None, 0, ctypes.byref(sid))
    if hr == HRESULT_ALREADY_EXISTS:
        hr = userenv.DeriveAppContainerSidFromAppContainerName(ctypes.c_wchar_p(name), ctypes.byref(sid))
    if hr != 0:
        raise OSError(f"AppContainer kurulamadı (HRESULT {hr & 0xFFFFFFFF:#x})")
    return sid


def delete_container(name: str) -> None:
    try:
        ctypes.WinDLL("userenv").DeleteAppContainerProfile(ctypes.c_wchar_p(name))
    except Exception as _swallowed_exc:
        _swallowed(_swallowed_exc)


def available() -> tuple[bool, str]:
    try:
        sid = container_sid("FRIDAY.Plugin.probe")
        ctypes.WinDLL("advapi32").FreeSid(sid)
        return True, "AppContainer + Job Object + alt süreç politikası"
    except Exception as exc:
        return False, f"AppContainer kullanılamıyor: {exc}"


class Process:
    """A started sandboxed worker: file objects for its pipes, a kill switch, its exit code."""

    def __init__(self, hproc, hjob, pid, stdin, stdout, stderr):
        self._h, self._job, self.pid = hproc, hjob, pid
        self.stdin, self.stdout, self.stderr = stdin, stdout, stderr
        self.returncode = None

    def poll(self):
        if self.returncode is None:
            k = _k32()
            code = wt.DWORD()
            if k.GetExitCodeProcess(self._h, ctypes.byref(code)) and code.value != 259:   # STILL_ACTIVE
                self.returncode = code.value
        return self.returncode

    def wait(self, timeout=None):
        _k32().WaitForSingleObject(self._h, 0xFFFFFFFF if timeout is None else int(timeout * 1000))
        return self.poll()

    def kill(self):
        k = _k32()
        k.TerminateJobObject(self._job, 1)
        k.TerminateProcess(self._h, 1)

    def close(self):
        k = _k32()
        for h in (self._h, self._job):
            if h:
                k.CloseHandle(h)
        self._h = self._job = None


def start(name: str, worker_source: str, limits: dict, _entries=None, _caps=True, _ui=None,
          _job=True, _policy=True) -> Process:
    k = _k32()
    runtime = ensure_runtime()
    py = runtime / "python.exe"
    sid = container_sid("FRIDAY.Plugin." + name)

    sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), None, True)
    pipes = []
    for _ in range(3):
        r, w = wt.HANDLE(), wt.HANDLE()
        _check(k.CreatePipe(ctypes.byref(r), ctypes.byref(w), ctypes.addressof(sa), 1 << 16), "CreatePipe")
        pipes.append((r, w))
    (in_r, in_w), (out_r, out_w), (err_r, err_w) = pipes
    for parent_end in (in_w, out_r, err_r):                 # FRIDAY's ends are never inherited
        _check(k.SetHandleInformation(parent_end, HANDLE_FLAG_INHERIT, 0), "SetHandleInformation")

    size = ctypes.c_size_t()
    k.InitializeProcThreadAttributeList(None, 3, 0, ctypes.byref(size))
    attrs = ctypes.create_string_buffer(size.value)
    _check(k.InitializeProcThreadAttributeList(ctypes.cast(attrs, ctypes.c_void_p), 3, 0, ctypes.byref(size)), "InitializeProcThreadAttributeList")
    caps = SECURITY_CAPABILITIES(sid, None, 0, 0)
    if _caps:
        _check(k.UpdateProcThreadAttribute(ctypes.cast(attrs, ctypes.c_void_p), 0, ATTR_SECURITY_CAPABILITIES, ctypes.addressof(caps),
                                           ctypes.sizeof(caps), None, None), "SECURITY_CAPABILITIES")
    handles = (wt.HANDLE * 3)(in_r, out_w, err_w)            # and only these three are
    _check(k.UpdateProcThreadAttribute(ctypes.cast(attrs, ctypes.c_void_p), 0, ATTR_HANDLE_LIST, ctypes.cast(handles, ctypes.c_void_p), ctypes.sizeof(handles), None, None),
           "HANDLE_LIST")
    child_policy = wt.DWORD(CHILD_PROCESS_RESTRICTED)
    _check(not _policy or k.UpdateProcThreadAttribute(ctypes.cast(attrs, ctypes.c_void_p), 0, ATTR_CHILD_PROCESS_POLICY, ctypes.addressof(child_policy),
                                       ctypes.sizeof(child_policy), None, None), "CHILD_PROCESS_POLICY")

    si = STARTUPINFOEXW()
    si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
    si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
    si.StartupInfo.hStdInput, si.StartupInfo.hStdOutput, si.StartupInfo.hStdError = in_r, out_w, err_w
    si.lpAttributeList = ctypes.cast(attrs, ctypes.c_void_p)
    # a minimal environment: no key, token or path of the user's reaches the plugin
    # Windows sets up an app container's own folders from these (paths only, no secrets);
    # without them CreateProcess refuses with ERROR_ENVVAR_NOT_FOUND
    entries = _entries if _entries is not None else (
        ["PYTHONDONTWRITEBYTECODE=1", "PYTHONIOENCODING=utf-8"]
        + [f"{k}={os.environ[k]}" for k in ("SystemRoot", "USERPROFILE", "LOCALAPPDATA", "TEMP", "TMP") if os.environ.get(k)])
    env = ("\0".join(sorted(entries, key=str.upper)) + "\0\0") if entries else ""
    cmdline = subprocess.list2cmdline([str(py), "-I", "-S", "-B", "-c", worker_source])
    pi = PROCESS_INFORMATION()
    flags = EXTENDED_STARTUPINFO_PRESENT | CREATE_SUSPENDED | DETACHED_PROCESS | CREATE_UNICODE_ENVIRONMENT
    cmd_buf = ctypes.create_unicode_buffer(cmdline)
    env_buf = ctypes.create_unicode_buffer(env, len(env) + 1)
    _check(k.CreateProcessW(str(py), cmd_buf, None, None, True, flags, ctypes.cast(env_buf, ctypes.c_void_p) if env else None,
                            str(runtime), ctypes.addressof(si),
                            ctypes.addressof(pi)), "CreateProcessW")
    k.DeleteProcThreadAttributeList(ctypes.cast(attrs, ctypes.c_void_p))
    ctypes.WinDLL("advapi32").FreeSid(sid)

    job = k.CreateJobObjectW(None, None)
    try:
        _check(job, "CreateJobObjectW")
        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        b = info.BasicLimitInformation
        b.LimitFlags = (JOB_LIMIT_PROCESS_MEMORY | JOB_LIMIT_ACTIVE_PROCESS | JOB_LIMIT_KILL_ON_JOB_CLOSE |
                        JOB_LIMIT_DIE_ON_UNHANDLED_EXCEPTION | JOB_LIMIT_PROCESS_TIME)
        b.ActiveProcessLimit = 1
        b.PerProcessUserTimeLimit = int(limits["cpu_seconds"]) * 10_000_000
        info.ProcessMemoryLimit = int(limits["memory_mb"]) << 20
        _check(k.SetInformationJobObject(job, JobObjectExtendedLimitInformation, ctypes.addressof(info),
                                         ctypes.sizeof(info)), "job limits")
        rate = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(CPU_RATE_ENABLE | CPU_RATE_HARD_CAP, 50 * 100)
        k.SetInformationJobObject(job, JobObjectCpuRateControlInformation, ctypes.addressof(rate), ctypes.sizeof(rate))
        # clipboard, system settings, display settings, global atoms, logoff — not desktop/handles,
        # which make user32 fail to initialise (STATUS_DLL_INIT_FAILED)
        ui = JOBOBJECT_BASIC_UI_RESTRICTIONS(UI_LIMITS if _ui is None else _ui)
        _check(k.SetInformationJobObject(job, JobObjectBasicUIRestrictions, ctypes.addressof(ui), ctypes.sizeof(ui)),
               "job UI limits")
        if _job:
            _check(k.AssignProcessToJobObject(job, pi.hProcess), "AssignProcessToJobObject")
    except Exception:
        k.TerminateProcess(pi.hProcess, 1)
        raise
    finally:
        for h in (in_r, out_w, err_w):
            k.CloseHandle(h)
    _check(k.ResumeThread(pi.hThread) != 0xFFFFFFFF, "ResumeThread")
    k.CloseHandle(pi.hThread)
    import msvcrt

    def fobj(handle, mode):
        fd = msvcrt.open_osfhandle(handle.value, os.O_RDONLY if "r" in mode else os.O_WRONLY)
        return os.fdopen(fd, mode, buffering=0)
    return Process(pi.hProcess, job, pi.dwProcessId, fobj(in_w, "wb"), fobj(out_r, "rb"), fobj(err_r, "rb"))
