"""The drawing process: FRIDAY's core, her face and the debate room's sheet of light, drawn beside her and not inside her.

    python -m gui.draw_page          one JSON object a line on stdin, one on stdout for each; the pictures go through shared memory

Drawing one picture asks for Python's interpreter a hundred times. Inside FRIDAY each time had to wait for whoever else was at work
(an answer being read, a voice being made): one busy thread and the core moved at five pictures a second (28.12.2026). Here nobody
else is at work. The other side is gui/drawn_apart.py."""
from __future__ import annotations

import json
import os
import sys
import time


def _memory(name: str):
    from multiprocessing import shared_memory
    try:
        return shared_memory.SharedMemory(name=name, track=False)          # FRIDAY's, not ours to clean up
    except TypeError:                                                       # before Python 3.13
        return shared_memory.SharedMemory(name=name)


def main() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS"):
        os.environ.pop(name, None)
    say, sys.stdout = sys.stdout.buffer, sys.stderr                        # a library's own words must not look like ours
    import numpy as np
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QGuiApplication, QImage, QPainter

    from gui.reactor import ArcReactor
    from gui.silk import Silk
    app = QGuiApplication(["friday-draw"])
    try:                                                                    # the voice and the window come first
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 5)
    except Exception as exc:
        print(f"[Çizim] öncelik düşürülemedi: {exc}", file=sys.stderr)
    memories: dict = {}
    cores: dict = {}
    silks: dict = {}
    outs: dict = {}
    face = None

    def core(sheet, w, said, looks):
        nonlocal face
        one = cores.setdefault(sheet, ArcReactor())
        one.limit = .018                                                    # nobody waits for it, but it is work for the computer all the same
        most = one.most
        for name, value in said.items():
            setattr(one, name, value)
        one.most = most
        draw = None
        if looks is not None:
            if face is None:
                from core import friday_face
                face = friday_face.Face()

            def draw(c, _level):
                face.paint(c._p, c._cx, c._cx, 2 * c._cx, kind=c.kind, **{**looks, "gaze": tuple(looks["gaze"])})
        return one.picture(w, draw)

    for line in sys.stdin.buffer:
        began = time.perf_counter()
        ask = json.loads(line)
        sheet, w, h = ask["sheet"], ask["w"], ask["h"]
        if "gone" in ask:
            cores.pop(sheet, None)
            silks.pop(sheet, None)
            outs.pop(sheet, None)
            old = memories.pop(sheet, None)
            if old is not None:
                old.close()
            continue
        shared = memories.get(sheet)
        if shared is None or shared.name != ask["memory"]:
            if shared is not None:
                shared.close()
            shared = memories[sheet] = _memory(ask["memory"])
        form = QImage.Format.Format_RGB32 if "silk" in ask else QImage.Format.Format_ARGB32_Premultiplied
        out = outs.get(sheet)
        if out is None or (out.width(), out.height(), out.format()) != (w, h, form):
            out = outs[sheet] = QImage(w, h, form)
        if "silk" in ask:
            silk = silks.setdefault(sheet, Silk())
            silk.take(ask["silk"])
            silk.onto(out)
        else:
            picture = core(sheet, w, ask["core"], ask.get("face"))
            p = QPainter(out)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillRect(out.rect(), Qt.GlobalColor.transparent)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(out.rect()), picture)
            p.end()
        # Qt would paint into a copy of memory that is not its own, and never say so: the picture is carried over
        bits = out.constBits()
        bits.setsize(w * h * 4)
        np.frombuffer(shared.buf, np.uint8, w * h * 4, ask["at"])[:] = np.frombuffer(bits, np.uint8)
        say.write(json.dumps({"sheet": sheet, "n": ask["n"], "cost": round(time.perf_counter() - began, 5)}).encode("ascii") + b"\n")
        say.flush()
    del app
    return 0                                                                # FRIDAY closed, or ended


if __name__ == "__main__":
    code = main()
    sys.stderr.flush()
    os._exit(code)
