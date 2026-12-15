"""The coding hologram: what FRIDAY's coding agent is doing, drawn live over the HUD.

While a coding job runs, a translucent panel floats over the reactor:

    MODÜL: YALAN-HABER · KURULUYOR %59      ▰▰▰▰▰▰▱▱▱▱
    ▾ yalan-haber/          damga.ts  YAZILIYOR
      ✓ iddiaCikar.ts         1  import type { Etiket } from './dogrula';
      ✓ kaynaklar.ts          2  const RENK: Record<Etiket, string> = {
      ▸ damga.ts              3    'VERİYLE ÇELİŞİYOR': '#ff3344',
    $ friday modül kur yalan-haber --test
    · damga.ts yazılıyor

Fed by core.friday_agent's event stream through a Qt signal (the agent runs on
a worker thread). Code is revealed character by character, so a file the agent
wrote in one go is still seen being typed. Click the panel to tuck it away;
it comes back with the next job.
"""
from __future__ import annotations

import re
import time

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from gui.style import px_font
from gui.theme import C

TYPE_CPS = 900            # characters revealed per second
VISIBLE_LINES = 16
LINGER_DONE_S = 7.0
LINGER_FAIL_S = 10.0

_KEYWORDS = frozenset((
    "import from export default function const let var return if else elif for while in of "
    "class def async await try except catch finally raise throw new with as type interface "
    "pass break continue yield lambda None True False null true false self this public private "
    "static void int str bool float string number enum struct fn pub use mod impl match"
).split())
_TOKEN = re.compile(r"(#.*$|//.*$|/\*.*?\*/|\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*'|`[^`]*`|\b\d+(?:\.\d+)?\b|\b\w+\b|\s+|.)")


def _colour(token: str) -> str:
    if token.startswith(("#", "//", "/*")):
        return C.TEXT_DIM
    if token[:1] in "\"'`":
        return C.GREEN
    if token[:1].isdigit():
        return C.ACC
    if token in _KEYWORDS:
        return C.ACC
    if token[:1].isupper() and token.isidentifier():
        return C.PRI_DIM
    return C.TEXT


def tokens(line: str) -> list[tuple[str, str]]:
    """(text, colour) pieces of one code line — a cheap highlighter that is
    right for the languages the agent writes most and harmless for the rest."""
    return [(m.group(0), _colour(m.group(0))) for m in _TOKEN.finditer(line)]


def progress(state: dict) -> int:
    """0–100. From the plan when there is one, else from the work so far."""
    if state.get("phase") == "done":
        return 100
    steps = state.get("plan") or []
    if steps:
        done = sum(1 for s in steps if str(s).lstrip().startswith(("[x]", "[X]", "✓")))
        if done:
            return max(5, min(97, round(100 * done / len(steps))))
    work = len(state.get("files") or []) * 3 + int(state.get("step") or 0)
    return max(3, min(95, round(95 * work / (work + 14))))


class CodeHolo(QWidget):
    """Overlay child of the HUD. Positions itself over its parent."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Kodlama hologramı — gizlemek için tıkla")
        self.state: dict = {}
        self._dismissed = False
        self._typed = 0.0            # characters of the current file shown so far
        self._last_tick = time.monotonic()
        self._scan = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)
        parent.installEventFilter(self)
        self.hide()

    # ── data ──────────────────────────────────────────────────────────────
    def on_event(self, event: dict) -> None:
        kind = event.get("type")
        st = self.state
        if kind == "start":
            self._dismissed = False
            self.state = st = {"module": str(event.get("module") or "proje"), "files": [], "done": set(),
                               "current": "", "content": "", "line": 1, "term": [], "plan": [],
                               "step": 0, "phase": "running", "started": time.monotonic()}
            self._typed = 0.0
            self._hide_timer.stop()
            st["term"].append(f"$ friday modül kur {st['module']} --test")
        if not st:
            return
        if kind == "write":
            path = str(event.get("path") or "")
            if st["current"] and st["current"] != path:
                st["done"].add(st["current"])
            if path not in st["files"]:
                st["files"].append(path)
            same = path == st["current"]
            st["current"], st["content"] = path, str(event.get("content") or "")
            st["line"] = int(event.get("line") or 1)
            # An edit of the file on screen continues from the changed line;
            # a new file is typed from the top.
            self._typed = float(self._offset_of_line(st["content"], st["line"])) if (same or event.get("edit")) else 0.0
            self._term(f"· {path} {'düzenleniyor' if event.get('edit') else 'yazılıyor'}")
        elif kind == "read":
            self._term(f"· {event.get('path')} okunuyor")
        elif kind == "run":
            self._term(f"$ {event.get('command')}")
        elif kind == "run_result":
            ok = event.get("code") == 0
            self._term(("✓ geçti" if ok else f"✕ çıkış kodu {event.get('code')}") + f" · {event.get('command')}"[:90])
        elif kind == "plan":
            st["plan"] = list(event.get("steps") or [])
        elif kind == "step":
            st["step"] = int(event.get("step") or 0)
        elif kind == "review":
            self._term(f"· ikinci görüş: {event.get('reviewer')}")
        elif kind == "finish":
            st["phase"] = "done"
            if st["current"]:
                st["done"].add(st["current"])
            self._term("✓ modül hazır")
            self._typed = float(len(st["content"]))
            self._hide_timer.start(int(LINGER_DONE_S * 1000))
        elif kind == "fail":
            st["phase"] = "fail"
            self._term("✕ " + str(event.get("error") or "durdu")[:80])
            self._hide_timer.start(int(LINGER_FAIL_S * 1000))
        if not self._dismissed:
            self._place()
            self.show()
            self.raise_()
            if not self._timer.isActive():
                self._last_tick = time.monotonic()
                self._timer.start()
        self.update()

    def _term(self, line: str) -> None:
        term = self.state.setdefault("term", [])
        term.append(line)
        del term[:-4]

    @staticmethod
    def _offset_of_line(text: str, line: int) -> int:
        pos = 0
        for _ in range(max(0, line - 1)):
            nxt = text.find("\n", pos)
            if nxt < 0:
                return len(text)
            pos = nxt + 1
        return pos

    # ── behaviour ─────────────────────────────────────────────────────────
    def mousePressEvent(self, event):
        self._dismissed = True
        self.hide()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        if obj is self.parent() and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False

    def _place(self) -> None:
        p = self.parentWidget()
        if p is None:
            return
        w = min(p.width() - 24, max(420, int(p.width() * 0.86)))
        h = min(p.height() - 24, max(260, int(p.height() * 0.78)))
        self.setGeometry((p.width() - w) // 2, (p.height() - h) // 2, max(0, w), max(0, h))

    def _tick(self) -> None:
        now = time.monotonic()
        dt, self._last_tick = now - self._last_tick, now
        self._scan = (self._scan + dt * 0.35) % 1.0
        target = len(self.state.get("content") or "")
        if self._typed < target:
            self._typed = min(target, self._typed + TYPE_CPS * dt)
        self.update()

    # ── drawing ───────────────────────────────────────────────────────────
    def paintEvent(self, _):
        st = self.state
        if not st:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        phase = st.get("phase")
        accent = QColor(C.GREEN if phase == "done" else C.RED if phase == "fail" else C.PRI)

        # chamfered glass panel
        cut = 16.0
        frame = QPainterPath()
        frame.moveTo(r.left() + cut, r.top())
        frame.lineTo(r.right(), r.top())
        frame.lineTo(r.right(), r.bottom() - cut)
        frame.lineTo(r.right() - cut, r.bottom())
        frame.lineTo(r.left(), r.bottom())
        frame.lineTo(r.left(), r.top() + cut)
        frame.closeSubpath()
        bg = QLinearGradient(r.topLeft(), r.bottomLeft())
        top, bottom = QColor(C.PANEL2), QColor(C.BG)
        top.setAlpha(225)
        bottom.setAlpha(235)
        bg.setColorAt(0, top)
        bg.setColorAt(1, bottom)
        p.fillPath(frame, bg)
        glow = QColor(accent)
        glow.setAlpha(70)
        p.setPen(QPen(glow, 5))
        p.drawPath(frame)
        p.setPen(QPen(accent, 1.4))
        p.drawPath(frame)

        # moving scan line
        y = r.top() + r.height() * self._scan
        scan = QLinearGradient(QPointF(0, y - 18), QPointF(0, y + 2))
        c0, c1 = QColor(accent), QColor(accent)
        c0.setAlpha(0)
        c1.setAlpha(28)
        scan.setColorAt(0, c0)
        scan.setColorAt(1, c1)
        p.fillRect(QRectF(r.left() + 2, y - 18, r.width() - 4, 20), scan)

        pad = 14.0
        size = max(11, min(14, int(r.height() / 34)))
        mono = px_font(size, mono=True)
        head = px_font(size, QFont.Weight.Bold, mono=True, spacing=1.0)
        fm = QFontMetricsF(mono)
        lh = fm.height() * 1.12

        # header + progress
        pct = progress(st)
        state_word = {"done": "HAZIR", "fail": "DURDU"}.get(phase, "KURULUYOR")
        p.setFont(head)
        p.setPen(accent)
        title = f"MODÜL: {st.get('module', '').upper()} · {state_word} %{pct}"
        p.drawText(QRectF(r.left() + pad, r.top() + 8, r.width() - 2 * pad - 30, lh), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        p.setPen(QColor(C.TEXT_DIM))
        p.drawText(QRectF(r.right() - pad - 24, r.top() + 8, 24, lh), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "×")
        bar = QRectF(r.left() + pad, r.top() + 10 + lh, r.width() - 2 * pad, 5)
        track = QColor(C.PRI_GHO)
        p.fillRect(bar, track)
        fill = QLinearGradient(bar.topLeft(), bar.topRight())
        fill.setColorAt(0, QColor(C.ACC if phase == "running" else accent))
        fill.setColorAt(1, QColor(C.ACC2 if phase == "running" else accent))
        p.fillRect(QRectF(bar.left(), bar.top(), bar.width() * pct / 100.0, bar.height()), fill)

        body_top = bar.bottom() + 12
        term_h = lh * 2.4 + 10
        body = QRectF(r.left() + pad, body_top, r.width() - 2 * pad, r.bottom() - pad - term_h - body_top)
        tree_w = min(230.0, body.width() * 0.28)
        divider = QColor(C.BORDER_A)
        p.setPen(QPen(divider, 1))
        p.drawLine(QPointF(body.left() + tree_w, body.top()), QPointF(body.left() + tree_w, body.bottom()))
        p.drawLine(QPointF(body.left(), body.bottom() + 6), QPointF(body.right(), body.bottom() + 6))

        # file tree
        p.setFont(mono)
        p.setPen(QColor(C.ACC))
        p.drawText(QRectF(body.left(), body.top(), tree_w - 8, lh), Qt.AlignmentFlag.AlignVCenter, f"▾ {st.get('module')}/")
        yy = body.top() + lh
        for path in (st.get("files") or [])[-int(max(1, body.height() / lh - 1)):]:
            current = path == st.get("current") and phase == "running"
            mark = "▸" if current else ("✓" if path in st.get("done", ()) or phase == "done" else "•")
            colour = QColor(C.ACC2 if current else C.GREEN if mark == "✓" else C.TEXT_MED)
            if current:
                hl = QColor(C.ACC)
                hl.setAlpha(40)
                p.fillRect(QRectF(body.left(), yy + 1, tree_w - 8, lh - 2), hl)
            p.setPen(colour)
            name = fm.elidedText(f"  {mark} {path}", Qt.TextElideMode.ElideLeft, tree_w - 10)
            p.drawText(QRectF(body.left(), yy, tree_w - 8, lh), Qt.AlignmentFlag.AlignVCenter, name)
            yy += lh

        # code view
        cx = body.left() + tree_w + 12
        cw = body.right() - cx
        current = st.get("current") or ""
        if current:
            p.setFont(head)
            p.setPen(QColor(C.PRI_DIM))
            word = "TAMAM" if phase == "done" else "YAZILIYOR"
            p.drawText(QRectF(cx, body.top(), cw, lh), Qt.AlignmentFlag.AlignVCenter, f"{current}   {word}")
        shown = (st.get("content") or "")[: int(self._typed)]
        lines = shown.split("\n")
        rows = max(1, int((body.height() - lh) / lh))
        first = max(0, len(lines) - rows)
        p.setFont(mono)
        gutter = fm.horizontalAdvance("9999 ")
        yy = body.top() + lh + 2
        for n, text in enumerate(lines[first:], start=first + 1):
            p.setPen(QColor(C.TEXT_DIM))
            p.drawText(QRectF(cx, yy, gutter - 6, lh), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(n))
            x = cx + gutter
            for piece, colour in tokens(text.replace("\t", "    ")):
                adv = fm.horizontalAdvance(piece)
                if x + adv > cx + cw:
                    break
                p.setPen(QColor(colour))
                p.drawText(QPointF(x, yy + fm.ascent() + (lh - fm.height()) / 2), piece)
                x += adv
            yy += lh
        if phase == "running" and int(time.monotonic() * 2) % 2 == 0 and lines:
            last = lines[-1].replace("\t", "    ")
            caret_x = min(cx + cw - 3, cx + gutter + fm.horizontalAdvance(last))
            p.fillRect(QRectF(caret_x, yy - lh + 3, 2, lh - 6), QColor(C.ACC))

        # terminal
        p.setFont(mono)
        ty = body.bottom() + 12
        for line in (st.get("term") or [])[-2:]:
            p.setPen(QColor(C.ACC if line.startswith("$") else C.GREEN if line.startswith("✓")
                            else C.RED if line.startswith("✕") else C.TEXT_MED))
            p.drawText(QRectF(r.left() + pad, ty, r.width() - 2 * pad, lh), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(line, Qt.TextElideMode.ElideRight, r.width() - 2 * pad))
            ty += lh
        p.end()
