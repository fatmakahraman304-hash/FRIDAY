"""The sandboxed side: runs ONE user plugin, in its own operating system process.

FRIDAY starts this file's text with `python -I -S -B -c` inside the platform sandbox, so it reads
nothing from FRIDAY's folder (the plugin's source arrives over the pipe). It uses the standard
library only. It is NOT where security comes from — the operating system sandbox around it is —
but it closes what it can from the inside too (Linux: seccomp), and it gives the plugin the only
door it has to the world: the `friday` object, which asks FRIDAY and gets an answer or a refusal.

Wire: one JSON object per line on the pipes FRIDAY gave this process (fd 0 in, fd 1 out).
"""
import json
import os
import sys

PROTOCOL = 1
MAX_LINE = 1 << 20

# What a plugin may import: loaded here, before the sandbox closes the file system on some
# platforms, so `import json` inside the plugin finds it already in memory.
PRELOAD = ("json", "re", "math", "cmath", "datetime", "time", "random", "string", "textwrap",
           "collections", "itertools", "functools", "operator", "statistics", "decimal", "fractions",
           "html", "urllib.parse", "base64", "hashlib", "hmac", "unicodedata", "dataclasses", "typing",
           "enum", "copy", "pprint", "bisect", "heapq", "calendar", "zoneinfo", "difflib", "csv", "io",
           "uuid", "struct", "array", "numbers", "abc", "contextlib", "warnings", "locale")


class Channel:
    def __init__(self, rfd, wfd):
        self.r = os.fdopen(rfd, "rb", buffering=0)
        self.w = os.fdopen(wfd, "wb", buffering=0)
        self.seq = 0
        self.session = ""

    def send(self, msg):
        self.seq += 1
        msg = dict(msg, v=PROTOCOL, seq=self.seq, session=self.session)
        data = json.dumps(msg, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        self.w.write(data)

    def recv(self):
        buf = bytearray()
        while True:
            ch = self.r.read(1)
            if not ch:
                raise EOFError
            if ch == b"\n":
                break
            buf += ch
            if len(buf) > MAX_LINE:
                raise ValueError("line too long")
        msg = json.loads(buf.decode("utf-8"))
        if not isinstance(msg, dict) or msg.get("v") != PROTOCOL:
            raise ValueError("bad message")
        return msg


def _seccomp_linux():
    """Inside the Linux sandbox: no new programs, no new processes, no tracing, no new sockets.
    Threads stay allowed. Returns a short note of what was applied."""
    import ctypes
    import platform
    import struct
    arch = platform.machine()
    # syscall numbers: execve, execveat, fork, vfork, clone, clone3, ptrace, process_vm_readv,
    # process_vm_writev, socket, socketpair (AF_UNIX pairs are harmless but unneeded), kexec_load
    table = {
        "x86_64": dict(audit=0xC000003E, execve=59, execveat=322, fork=57, vfork=58, clone=56, clone3=435,
                       ptrace=101, process_vm_readv=310, process_vm_writev=311, socket=41, socketpair=53,
                       kexec_load=246, unshare=272, setns=308, mount=165, bpf=321, userfaultfd=323,
                       perf_event_open=298, keyctl=250),
        "aarch64": dict(audit=0xC00000B7, execve=221, execveat=281, fork=None, vfork=None, clone=220, clone3=435,
                        ptrace=117, process_vm_readv=270, process_vm_writev=271, socket=198, socketpair=199,
                        kexec_load=104, unshare=97, setns=268, mount=40, bpf=280, userfaultfd=282,
                        perf_event_open=241, keyctl=219),
    }
    t = table.get(arch)
    if not t:
        return "seccomp: bu işlemci mimarisi için kural yok"
    BPF_LD, BPF_W, BPF_ABS, BPF_JMP, BPF_JEQ, BPF_JSET, BPF_K, BPF_RET = 0x00, 0x00, 0x20, 0x05, 0x10, 0x40, 0x00, 0x06
    RET_ALLOW, RET_ERRNO, RET_KILL = 0x7FFF0000, 0x00050000, 0x80000000
    EPERM, ENOSYS = 1, 38
    CLONE_THREAD = 0x00010000

    def stmt(code, k):
        return (code, 0, 0, k)

    def jump(code, k, jt, jf):
        return (code, jt, jf, k)

    prog = [stmt(BPF_LD | BPF_W | BPF_ABS, 4),                       # arch
            jump(BPF_JMP | BPF_JEQ | BPF_K, t["audit"], 1, 0),
            stmt(BPF_RET | BPF_K, RET_KILL),
            stmt(BPF_LD | BPF_W | BPF_ABS, 0)]                       # syscall nr
    deny = [t[n] for n in ("execve", "execveat", "fork", "vfork", "ptrace", "process_vm_readv",
                           "process_vm_writev", "socket", "socketpair", "kexec_load", "unshare", "setns",
                           "mount", "bpf", "userfaultfd", "perf_event_open", "keyctl") if t[n] is not None]
    for nr in deny:
        prog += [jump(BPF_JMP | BPF_JEQ | BPF_K, nr, 0, 1), stmt(BPF_RET | BPF_K, RET_ERRNO | EPERM)]
    # clone3 cannot be inspected: make libc fall back to clone, whose flags we can read
    prog += [jump(BPF_JMP | BPF_JEQ | BPF_K, t["clone3"], 0, 1), stmt(BPF_RET | BPF_K, RET_ERRNO | ENOSYS)]
    # clone: allowed only for threads (CLONE_THREAD set in the low 32 bits of the first argument)
    prog += [jump(BPF_JMP | BPF_JEQ | BPF_K, t["clone"], 0, 4),
             stmt(BPF_LD | BPF_W | BPF_ABS, 16),                       # args[0], low word (little endian)
             jump(BPF_JMP | BPF_JSET | BPF_K, CLONE_THREAD, 1, 0),
             stmt(BPF_RET | BPF_K, RET_ERRNO | EPERM),
             stmt(BPF_RET | BPF_K, RET_ALLOW)]
    prog += [stmt(BPF_RET | BPF_K, RET_ALLOW)]
    raw = b"".join(struct.pack("HBBI", *ins) for ins in prog)
    buf = ctypes.create_string_buffer(raw)

    class SockFprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    fprog = SockFprog(len(prog), ctypes.cast(buf, ctypes.c_void_p))
    libc = ctypes.CDLL(None, use_errno=True)
    PR_SET_NO_NEW_PRIVS, PR_SET_SECCOMP, SECCOMP_MODE_FILTER = 38, 22, 2
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "no_new_privs")
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(fprog), 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "seccomp")
    return "seccomp: açık"


class Friday:
    """The plugin's only way out. Every method asks FRIDAY, which checks the plugin's
    permissions and answers; a refusal raises PermissionError inside the plugin."""

    def __init__(self, channel):
        self._ch = channel
        self._next = 0

    def _ask(self, op, **args):
        self._next += 1
        call_id = self._next
        self._ch.send({"type": "call", "id": call_id, "op": op, "args": args})
        while True:
            msg = self._ch.recv()
            if msg.get("type") == "reply" and msg.get("id") == call_id:
                if msg.get("ok"):
                    return msg.get("value")
                raise PermissionError(str(msg.get("error") or "FRIDAY izin vermedi"))
            if msg.get("type") == "stop":
                os._exit(0)

    def read_text(self, path):
        return self._ask("read_text", path=str(path))

    def list_dir(self, path):
        return self._ask("list_dir", path=str(path))

    def write_text(self, path, text):
        return self._ask("write_text", path=str(path), text=str(text))

    def http_get(self, url):
        return self._ask("http_get", url=str(url))

    def call_tool(self, name, parameters=None):
        return self._ask("call_tool", name=str(name), parameters=dict(parameters or {}))

    def show(self, title, text):
        return self._ask("show", title=str(title), text=str(text))

    def log(self, text):
        return self._ask("log", text=str(text))


def main():
    # The pipes move to private descriptors; 0, 1 and 2 become the null device, so a
    # print() in the plugin cannot write into the channel by accident.
    rfd, wfd = os.dup(0), os.dup(1)
    try:
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1):
            os.dup2(null, fd)
    except OSError:                  # Windows app container: not even NUL may be opened
        for fd in (0, 1):
            os.close(fd)

    class _Discard:
        def write(self, s):
            return len(s)

        def flush(self):
            pass
    sys.stdout = _Discard()
    sys.stdin = None
    ch = Channel(rfd, wfd)
    init = ch.recv()
    if init.get("type") != "init":
        os._exit(3)
    ch.session = str(init.get("session", ""))
    for name in PRELOAD:
        try:
            __import__(name)
        except Exception:
            pass
    notes = []
    if sys.platform.startswith("linux"):
        try:
            notes.append(_seccomp_linux())
        except Exception as exc:
            ch.send({"type": "fatal", "error": f"seccomp kurulamadı: {exc}"})
            os._exit(4)
    module = {"__name__": "friday_user_plugin", "__builtins__": __builtins__, "friday": Friday(ch)}
    try:
        exec(compile(str(init.get("source", "")), "<eklenti>", "exec"), module)
        run = module.get("run")
        if not callable(run):
            raise ValueError("run() yok")
    except BaseException as exc:
        ch.send({"type": "fatal", "error": f"eklenti yüklenemedi: {type(exc).__name__}: {exc}"[:500]})
        os._exit(5)
    ch.send({"type": "ready", "notes": notes})
    while True:
        try:
            msg = ch.recv()
        except EOFError:
            os._exit(0)
        kind = msg.get("type")
        if kind == "stop":
            os._exit(0)
        if kind != "run":
            continue
        try:
            value = run(msg.get("params") or {})
            ch.send({"type": "result", "id": msg.get("id"), "ok": True, "text": str(value)[:20000]})
        except BaseException as exc:      # a plugin's error is a result, never the end of FRIDAY
            ch.send({"type": "result", "id": msg.get("id"), "ok": False,
                     "text": f"{type(exc).__name__}: {exc}"[:2000]})


main()
