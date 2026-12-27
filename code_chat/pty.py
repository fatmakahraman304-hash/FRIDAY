"""Real terminals: a shell on a pseudo console, as Windows Terminal and every Unix terminal do it. No Qt, no extra package.

    t = Term(folder, argv, on_data=fn(text), on_end=fn(exit code))     both called on the terminal's own thread
    t.write("dir\\r")   t.resize(cols, rows)   t.stop()

The user types here, so nothing is asked or held back; the agent does not use these (its commands go through engine.Session._tool).
FRIDAY's own keys are not in the shell's environment.
"""
from __future__ import annotations

import codecs
import os
import shutil
import signal
import subprocess
import threading
from pathlib import Path

from core.swallowed import note as _swallowed


def shells() -> list[tuple[str, list[str]]]:
    """[(name, argv)] of what this computer has, the usual one first."""
    out = []
    if os.name == "nt":
        for name, exe, more in (("PowerShell", "pwsh.exe", ["-NoLogo"]), ("PowerShell", "powershell.exe", ["-NoLogo"]), ("Komut İstemi", "cmd.exe", [])):
            found = shutil.which(exe)
            if found and name not in [n for n, _a in out]:
                out.append((name, [found, *more]))
        for root in filter(None, (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA") and os.environ["LOCALAPPDATA"] + r"\Programs")):
            bash = Path(root) / "Git" / "bin" / "bash.exe"                  # not system32's bash: that one is another computer (WSL)
            if bash.is_file():
                out.append(("Git Bash", [str(bash), "-i", "-l"]))
                break
    else:
        seen = set()
        for exe in (os.environ.get("SHELL"), "bash", "zsh", "sh"):
            found = shutil.which(exe or "")
            if found and Path(found).name not in seen:
                seen.add(Path(found).name)
                out.append((Path(found).name, [found]))
    return out


class _Base:
    def __init__(self, folder, argv, on_data, on_end, cols, rows, env):
        self.on_data, self.on_end, self.code = on_data, on_end, None
        self._text = codecs.getincrementaldecoder("utf-8")("replace")
        self._start(str(folder), list(argv), cols, rows, env)
        threading.Thread(target=self._read_all, daemon=True, name="kod-terminal").start()

    def _read_all(self):
        while True:
            data = self._read()
            if not data:
                break
            text = self._text.decode(data)
            if text:
                self.on_data(text)
        self.code = self._ended()
        self.on_end(self.code)

    @property
    def running(self) -> bool:
        return self.code is None


class _Unix(_Base):
    def _start(self, folder, argv, cols, rows, env):
        import pty
        self._fd, child = pty.openpty()
        self._size(self._fd, cols, rows)

        def own():                                                         # the shell gets this terminal as its own, so Ctrl+C reaches it
            import fcntl
            import termios
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        try:
            self.proc = subprocess.Popen(argv, cwd=folder, env={**env, "TERM": "xterm-256color"}, stdin=child, stdout=child, stderr=child, start_new_session=True, preexec_fn=own)
        except OSError:
            os.close(self._fd)
            raise
        finally:
            os.close(child)

    @staticmethod
    def _size(fd, cols, rows):
        import fcntl
        import struct
        import termios
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def _read(self) -> bytes:
        try:
            return os.read(self._fd, 65536)
        except OSError:                                                    # the shell is gone
            return b""

    def _ended(self) -> int:
        code = self.proc.wait()
        fd, self._fd = self._fd, -1
        os.close(fd)
        return code

    def write(self, text: str) -> None:
        data = text.encode("utf-8")
        while data and self._fd >= 0:
            data = data[os.write(self._fd, data):]

    def resize(self, cols: int, rows: int) -> None:
        if self._fd >= 0:
            self._size(self._fd, cols, rows)

    def stop(self) -> None:
        for sign in (signal.SIGHUP, signal.SIGKILL):
            try:
                os.killpg(self.proc.pid, sign)
                self.proc.wait(1)
                return
            except subprocess.TimeoutExpired:
                continue
            except ProcessLookupError:                                     # it had ended by itself
                return
            except OSError as exc:
                _swallowed(exc)
                return


class _Windows(_Base):
    def _start(self, folder, argv, cols, rows, env):
        import ctypes
        from ctypes import wintypes as w
        k = self._k = ctypes.WinDLL("kernel32", use_last_error=True)

        class Coord(ctypes.Structure):
            _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

        class Startup(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), ("x", w.DWORD), ("y", w.DWORD), ("xs", w.DWORD), ("ys", w.DWORD), ("xc", w.DWORD),
                        ("yc", w.DWORD), ("fill", w.DWORD), ("flags", w.DWORD), ("show", w.WORD), ("r2", w.WORD), ("r3", ctypes.c_void_p), ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE),
                        ("attributes", ctypes.c_void_p)]

        class Info(ctypes.Structure):
            _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]
        P, size = ctypes.POINTER, ctypes.c_size_t
        for name, given, back in (
                ("CreatePipe", [P(w.HANDLE), P(w.HANDLE), ctypes.c_void_p, w.DWORD], w.BOOL), ("CreatePseudoConsole", [Coord, w.HANDLE, w.HANDLE, w.DWORD, P(ctypes.c_void_p)], ctypes.c_long),
                ("ResizePseudoConsole", [ctypes.c_void_p, Coord], ctypes.c_long), ("ClosePseudoConsole", [ctypes.c_void_p], None), ("CloseHandle", [w.HANDLE], w.BOOL),
                ("InitializeProcThreadAttributeList", [ctypes.c_void_p, w.DWORD, w.DWORD, P(size)], w.BOOL), ("DeleteProcThreadAttributeList", [ctypes.c_void_p], None),
                ("UpdateProcThreadAttribute", [ctypes.c_void_p, w.DWORD, size, ctypes.c_void_p, size, ctypes.c_void_p, ctypes.c_void_p], w.BOOL),
                ("CreateProcessW", [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD, ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, P(Info)], w.BOOL),
                ("ReadFile", [w.HANDLE, ctypes.c_void_p, w.DWORD, P(w.DWORD), ctypes.c_void_p], w.BOOL), ("WriteFile", [w.HANDLE, ctypes.c_char_p, w.DWORD, P(w.DWORD), ctypes.c_void_p], w.BOOL),
                ("WaitForSingleObject", [w.HANDLE, w.DWORD], w.DWORD), ("GetExitCodeProcess", [w.HANDLE, P(w.DWORD)], w.BOOL), ("TerminateProcess", [w.HANDLE, w.UINT], w.BOOL)):
            fn = getattr(k, name)
            fn.argtypes, fn.restype = given, back
        self._ct, self._w, self._coord, self._lock = ctypes, w, Coord, threading.Lock()

        def must(ok):
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())
        theirs_in, self._in, self._out, theirs_out = (w.HANDLE() for _ in range(4))
        must(k.CreatePipe(ctypes.byref(theirs_in), ctypes.byref(self._in), None, 0))
        must(k.CreatePipe(ctypes.byref(self._out), ctypes.byref(theirs_out), None, 0))
        self._console = ctypes.c_void_p()
        bad = k.CreatePseudoConsole(Coord(cols, rows), theirs_in, theirs_out, 0, ctypes.byref(self._console))
        k.CloseHandle(theirs_in)
        k.CloseHandle(theirs_out)
        if bad:
            raise OSError(f"Windows bir terminal açamadı (0x{bad & 0xffffffff:08x})")
        need = size()
        k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(need))
        room = ctypes.create_string_buffer(need.value)
        must(k.InitializeProcThreadAttributeList(room, 1, 0, ctypes.byref(need)))
        must(k.UpdateProcThreadAttribute(room, 0, 0x00020016, self._console, ctypes.sizeof(ctypes.c_void_p), None, None))
        start, self._info = Startup(), Info()
        start.cb, start.flags, start.attributes = ctypes.sizeof(Startup), 0x100, ctypes.addressof(room)      # 0x100 with no handles: not FRIDAY's own output
        block = ctypes.create_unicode_buffer("".join(f"{a}={b}\0" for a, b in sorted(env.items(), key=lambda x: x[0].upper())) + "\0")
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        done = k.CreateProcessW(None, line, None, None, False, 0x00080000 | 0x00000400, block, folder, ctypes.byref(start), ctypes.byref(self._info))
        why = ctypes.get_last_error()
        k.DeleteProcThreadAttributeList(room)
        if not done:
            k.ClosePseudoConsole(self._console)
            k.CloseHandle(self._in)
            k.CloseHandle(self._out)
            raise ctypes.WinError(why)
        k.CloseHandle(self._info.thread)
        self._closed = False
        threading.Thread(target=self._watch, daemon=True, name="kod-terminal-son").start()

    def _watch(self):
        """The output pipe stays open after the shell has gone, until the console is closed."""
        self._k.WaitForSingleObject(self._info.process, 0xFFFFFFFF)
        with self._lock:
            self._closed = True
            self._k.CloseHandle(self._in)
        self._k.ClosePseudoConsole(self._console)

    def _read(self) -> bytes:
        room, n = self._ct.create_string_buffer(65536), self._w.DWORD()
        return room.raw[:n.value] if self._k.ReadFile(self._out, room, 65536, self._ct.byref(n), None) else b""

    def _ended(self) -> int:
        code = self._w.DWORD()
        self._k.WaitForSingleObject(self._info.process, 5000)
        self._k.GetExitCodeProcess(self._info.process, self._ct.byref(code))
        self._k.CloseHandle(self._out)
        with self._lock:
            self._k.CloseHandle(self._info.process)
            self._info.process = None
        return code.value

    def write(self, text: str) -> None:
        data = text.encode("utf-8")
        with self._lock:
            if not self._closed:
                self._k.WriteFile(self._in, data, len(data), self._ct.byref(self._w.DWORD()), None)

    def resize(self, cols: int, rows: int) -> None:
        with self._lock:
            if not self._closed:
                self._k.ResizePseudoConsole(self._console, self._coord(cols, rows))

    def stop(self) -> None:
        if not self.running:
            return
        try:                                                               # what the shell started goes with it
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self._info.pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as exc:
            _swallowed(exc)
            with self._lock:
                if self._info.process:
                    self._k.TerminateProcess(self._info.process, 1)


def Term(folder, argv, on_data, on_end, cols: int = 100, rows: int = 28):                    # noqa: N802 - it makes one
    from core.friday_agent import Workspace
    env = Workspace.child_env()
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    return (_Windows if os.name == "nt" else _Unix)(folder, argv, on_data, on_end, max(20, cols), max(5, rows), env)
