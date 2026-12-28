"""FRIDAY's side of the drawing process (gui/draw_page.py): what moves on her screen is drawn there and only laid down here.

A widget owns a `Sheet`. At every beat of its clock it calls `ask(...)`: when the last picture has come the next one is ordered,
otherwise nothing happens, so nobody ever waits. When a picture arrives `arrived` is emitted on the window's thread and `image()` is it.
Where there is no drawing process (it does not start, or ended three times) `ask` returns False and the widget draws by itself, as
it did before.

Everything here is for the window's thread, except the reader."""
from __future__ import annotations

import collections
import itertools
import json
import os
import subprocess
import threading
import time
import weakref
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QImage

from core.swallowed import note as _swallowed

ROOT = Path(__file__).resolve().parent.parent
SILENT = 4.0                 # seconds without the picture that was ordered: it hangs
FIRST = 25.0                 # the first one: it starts, on a slow disk too
LIVES = 3
_ids = itertools.count(1)


class Painter(QObject):
    """The process. One for all sheets (`painter()`)."""
    _said = pyqtSignal(object, object)

    def __init__(self):
        super().__init__()
        self.lives, self.proc, self.off = LIVES, None, os.environ.get("FRIDAY_DRAW_INSIDE") == "1"
        self.heard, self._asked_at = False, 0.0
        self.sheets: weakref.WeakValueDictionary = weakref.WeakValueDictionary()
        self.errors: collections.deque = collections.deque(maxlen=8)
        self._said.connect(self._hear)

    def begin(self) -> bool:
        """Starts it if need be. → whether there is one."""
        if self.proc is not None:
            if self.heard or time.monotonic() - self._asked_at < FIRST:
                return True
            self._died(self.proc, "başlamadı")
        if self.off or self.lives <= 0:
            return False
        from core.self_tests import _HIDE, console_python
        self.lives -= 1
        self.heard, self._asked_at = False, time.monotonic()
        try:
            self.proc = subprocess.Popen([console_python(), "-X", "utf8", "-m", "gui.draw_page"], cwd=str(ROOT), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, **_HIDE)
        except OSError as exc:
            _swallowed(exc)
            self.lives = 0
            return False
        for run in (self._read, self._mutter):
            threading.Thread(target=run, args=(self.proc,), daemon=True, name="friday-draw" + run.__name__).start()
        return True

    def send(self, said: dict) -> bool:
        try:
            self.proc.stdin.write(json.dumps(said).encode("ascii") + b"\n")
            return True
        except (OSError, ValueError, AttributeError):
            self._died(self.proc, "kapandı")
            return False

    def _read(self, proc) -> None:
        with proc.stdout as from_it:
            pending = b""
            while True:
                try:
                    got = from_it.read(65536)
                except (OSError, ValueError):
                    got = b""
                if not got:
                    break
                *lines, pending = (pending + got).split(b"\n")
                for line in lines:
                    self._tell(proc, line)
        self._tell(proc, None)

    def _tell(self, proc, line) -> None:
        try:
            self._said.emit(proc, line)
        except RuntimeError:                        # the window is gone already
            return

    def _mutter(self, proc) -> None:
        with proc.stderr as from_it:
            for line in iter(from_it.readline, b""):
                self.errors.append(line.decode("utf-8", "replace").strip()[:200])

    def _hear(self, proc, line) -> None:
        if proc is not self.proc:
            return
        if line is None:
            self._died(proc, "kapandı")
            return
        try:
            said = json.loads(line)
            sheet = self.sheets.get(said["sheet"])
        except (ValueError, KeyError, TypeError):
            return
        self.heard = True
        if sheet is not None:
            sheet._came(said)

    def _died(self, proc, why: str) -> None:
        if proc is None or proc is not self.proc:
            return
        self.proc = None
        code = proc.poll()
        print(f"[Çizim] yardımcı süreç {why} (kod {code}); " + (" | ".join(list(self.errors)[-2:]) or "söz yok"))
        try:
            proc.kill()
            proc.stdin.close()
            proc.wait(1)
        except (OSError, subprocess.TimeoutExpired) as exc:
            _swallowed(exc)
        for sheet in list(self.sheets.values()):
            sheet.waits = 0.0
            sheet._front = None

    def end(self) -> None:
        proc, self.proc, self.off = self.proc, None, True
        if proc is not None:
            try:
                proc.stdin.close()                  # it ends by itself then
            except OSError as exc:
                _swallowed(exc)


_painter: Painter | None = None


def painter() -> Painter:
    global _painter
    if _painter is None or sip.isdeleted(_painter):
        _painter = Painter()
    return _painter


class Sheet(QObject):
    """One place on the screen: two pictures in shared memory, one shown while the other is drawn."""
    arrived = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.id = next(_ids)
        self.cost = 0.0                              # seconds a picture takes there, lately
        self.waits = 0.0                             # since when a picture is awaited
        self.came = 0.0                              # when the last one came
        self._memory = None
        self._room = 0
        self._sizes: list = [None, None]
        self._front: int | None = None
        self._n = 0
        self._clear = True
        painter().sheets[self.id] = self

    def ask(self, w: int, h: int, **what) -> bool:
        """Orders the next picture, w × h real pixels. → False: there is nobody to draw it (yet), the widget draws it itself."""
        him = painter()
        if self.waits:
            if time.monotonic() - self.waits < (SILENT if him.heard else FIRST):
                return self._front is not None or him.heard
            him._died(him.proc, "cevap vermedi")
        if not him.begin():
            return False
        w, h = max(8, int(w)), max(8, int(h))
        if self._room < w * h * 4 and not self._take_room(w * h * 4):
            return False
        back = 1 if self._front == 0 else 0
        self._sizes[back] = (w, h)
        self._n += 1
        self._clear = "silk" not in what
        self.waits = time.monotonic()
        return him.heard & him.send({"sheet": self.id, "n": self._n, "memory": self._memory.name, "at": back * self._room, "w": w, "h": h, **what})

    def _take_room(self, size: int) -> bool:
        from multiprocessing import shared_memory
        size = (int(size * 1.15) // 4096 + 1) * 4096
        try:
            fresh = shared_memory.SharedMemory(create=True, size=2 * size)
        except (OSError, ValueError) as exc:
            _swallowed(exc)
            painter().lives = 0
            return False
        self._drop()
        self._memory, self._room, self._front = fresh, size, None
        return True

    def _drop(self) -> None:
        old, self._memory, self._front, self._room = self._memory, None, None, 0
        if old is not None:
            for act in (old.close, old.unlink):
                try:
                    act()
                except (OSError, BufferError) as exc:
                    _swallowed(exc)

    def _came(self, said: dict) -> None:
        if said.get("n") != self._n or not self.waits:
            return
        self.waits, self.came = 0.0, time.monotonic()
        self.cost += (float(said.get("cost") or 0) - self.cost) * (.1 if self.cost else 1)
        self._front = 1 if self._front == 0 else 0
        self.arrived.emit()

    def image(self) -> QImage | None:
        """The newest picture. Looks into the shared memory: use it now, do not keep it."""
        if self._front is None or self._memory is None:
            return None
        w, h = self._sizes[self._front]
        at = self._front * self._room
        kind = QImage.Format.Format_ARGB32_Premultiplied if self._clear else QImage.Format.Format_RGB32
        return QImage(sip.voidptr(self._memory.buf[at:at + w * h * 4]), w, h, w * 4, kind)

    def close(self) -> None:
        him = painter()
        him.sheets.pop(self.id, None)
        self.waits = 0.0
        if him.proc is not None:
            him.send({"sheet": self.id, "w": 0, "h": 0, "gone": 1})
        self._drop()
