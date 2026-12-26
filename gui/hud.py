"""gui/hud.py — The centre of the HUD: the avatar or the reactor core, the state line and the waveform.

Split out of ui.py; behaviour unchanged."""
from __future__ import annotations
from core.swallowed import note as _swallowed

import json
import math
import os
import platform
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

from PyQt6.QtCore import (
    QEasingCurve, QLineF, QMimeData, QObject, QParallelAnimationGroup, QPointF,
    QPoint, QPropertyAnimation, QRect, QRectF, QSize, QSizeF, Qt, QTimer,
    QUrl, pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush, QColor, QConicalGradient, QDragEnterEvent, QDropEvent, QFont,
    QFontDatabase, QKeySequence, QLinearGradient, QPainter, QPainterPath,
    QPen, QPixmap, QRadialGradient, QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QPushButton, QScrollArea, QSizePolicy, QSplitter,
    QGraphicsScene, QGraphicsView, QGraphicsPixmapItem,
    QStackedWidget, QTextEdit, QVBoxLayout, QWidget, QProgressBar, QSlider,
)

from gui.theme import (
    C,
    HoloAvatar,
    qcol,
)

from gui.style import blend, chamfer, px_font, with_alpha

from gui.reactor import ArcReactor


class HudCanvas(QWidget):
    def __init__(self, face_path: str, assistant_name: str = "FRIDAY", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.muted    = False
        self.speaking = False
        self.state    = "INITIALISING"
        self.sleep_hint = ""
        self._assistant_name = assistant_name

        # The holographic head that fills the HUD. If it could not be imported
        # we fall back to the old glowing core so the panel is never empty.
        self._avatar = None
        if HoloAvatar is not None:
            try:
                self._avatar = HoloAvatar()
            except Exception:
                self._avatar = None

        self._reactor = ArcReactor()          # the core: an arc reactor of cyan light (gui/reactor.py)
        self._load_t = 0.0                    # last processor / memory sample for its arcs
        self._streams = None                  # the data columns at the edges (built on first paint)

        # Which centrepiece to draw. Read once here and changed live by the
        # settings toggle; the avatar object is kept either way so switching
        # back is instant and costs no reload.
        try:
            from memory.config_manager import get_hud_style
            self.hud_style = get_hud_style()
        except Exception:
            self.hud_style = "core"
        self._core_phase = 0.0

        self._tick       = 0
        self._step_t     = time.time()
        self._blink      = True
        self._blink_tick = 0

        # Rescaled-face cache: the smooth rescale is expensive, so we keep the
        # last result and only rebuild it when the (quantised) size changes.

        # Static grid-dot layer, pre-rendered once per size/theme into a pixmap
        # so paintEvent blits it in one call instead of thousands of drawPoint()s.
        self._grid_cache: QPixmap | None = None
        self._grid_key = None
        # Repaint throttle counter (idle frames drop to ~20 Hz — see _step()).
        self._paint_tick = 0

        # Live audio reactivity: _live_amp is written from the audio threads
        # (0.0–1.0), _amp_disp is the smoothed value the paint code reads.
        self._live_amp  = 0.0
        self._amp_disp  = 0.0
        # (frames, start_time, hop) posted by the playback thread — see
        # push_visemes(). None means "no schedule; use the plain level".
        self._viseme_lock = threading.Lock()
        self._viseme_epoch = 0
        self._visemes = None
        self._vis_i = None        # first schedule frame not yet handed to the mouth

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(250)  # no 60 Hz animation work before the canvas is visible

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "_tmr"):
            self._step_t = time.time()
            self._tmr.setInterval(16)

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "_tmr"):
            self._tmr.setInterval(250)

    def glance(self, dx: float, dy: float, hold: float = 1.1) -> None:
        """Ask the avatar to look somewhere for a moment (see HoloAvatar.glance)."""
        try:
            if self._avatar is not None:
                self._avatar.glance(dx, dy, hold)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    def clear_voice_animation(self, epoch=None):
        """Drop interrupted audio schedules without touching Qt from a worker."""
        with self._viseme_lock:
            if epoch is not None:
                self._viseme_epoch = max(self._viseme_epoch, epoch)
            self._visemes = self._vis_i = None
            self._live_amp = self._amp_disp = 0.0

    def push_visemes(self, frames, hop: float, at: float, epoch=None) -> None:
        """Thread-safe: hand over a schedule of (level, openness, width) frames.

        The playback thread writes up to 200 ms of audio in one go, so a single
        averaged level would only move the mouth five times a second — enough to
        flap, nowhere near enough to articulate. It instead posts the whole
        slice's worth of 20 ms frames here and `_step()` plays them out against
        the wall clock, in step with the audio going to the speakers.

        `at` is the wall-clock time this batch will *begin to sound*, which the
        caller tracks as a playback cursor. It is not the time of the call, and
        the difference is the whole point: `stream.write` returns once the buffer
        accepts the samples, so consecutive batches are handed over far faster
        than they play. Anchoring each one to "now" made every batch start while
        its predecessor was still sounding, so each schedule replaced the last
        after a couple of frames and the mouth only ever played the opening
        instant of every 200 ms — the reason it did not match the words.

        Successive batches are therefore *appended* into one continuous
        timeline, not swapped in. A paragraph is one schedule; the mouth stops
        falling into a gap at every chunk boundary and having to climb back out.
        """
        try:
            if not frames:
                return
            hop = max(1e-3, float(hop))
            at = float(at)
            new = list(frames)
            if not math.isfinite(hop) or not math.isfinite(at):
                return
            with self._viseme_lock:
                if epoch is not None and epoch < self._viseme_epoch:
                    return
                if epoch is not None and epoch > self._viseme_epoch:
                    self._viseme_epoch = epoch
                    self._visemes = self._vis_i = None
                cur = self._visemes
                if cur is not None:
                    old, t0, ohop = cur
                    if abs(ohop - hop) < 1e-6:
                        # Where in the existing timeline does this batch land?
                        i = int(round((at - t0) / hop))
                        if 0 <= i <= len(old) + 1:
                            # Continues (or slightly overlaps) what is already
                            # queued: extend rather than restart. Drop whatever has
                            # already been played so the list cannot grow without
                            # bound over a long reply.
                            merged = old[:i] + ([(0.0, 0.0, 0.0)] if i > len(old) else []) + new
                            played = int((time.time() - t0) / hop) - 2
                            if played > 60:
                                merged = merged[played:]
                                t0 += played * hop
                                if self._vis_i is not None:
                                    self._vis_i = max(0, self._vis_i - played)
                            self._visemes = (merged, t0, hop)
                            return
                self._visemes = (new, at, hop)
                self._vis_i = None
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    def set_audio_level(self, level: float) -> None:
        """Thread-safe entry point for the audio threads. Stores the louder of
        the incoming level and the current value so brief gaps between chunks
        don't make the waveform stutter; _step() decays it back down."""
        try:
            lv = float(level)
        except (TypeError, ValueError):
            return
        if lv < 0.0:
            lv = 0.0
        elif lv > 1.0:
            lv = 1.0
        if lv > self._live_amp:
            self._live_amp = lv

    def _make_grid(self, W: int, H: int) -> QPixmap:
        """Pre-render the static backdrop once per size and theme, so paintEvent
        blits one pixmap instead of redrawing a scene every frame.

        Deep space blue, a cyan glow behind the core, a hexagon mesh that fades
        out from it, a faint grid, corner brackets and a soft vignette. Quiet
        on purpose: the core is the only bright thing on the screen. Painted at the device pixel ratio, so a 4K screen
        gets a 4K backdrop."""
        W, H = max(1, W), max(1, H)
        dpr = self.devicePixelRatioF()
        pm = QPixmap(round(W * dpr), round(H * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(qcol(C.BG))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = W / 2, H * 0.44

        # ARC MAVİ backdrop (the "petek ve veri akışı" design): deep space
        # blue, a cyan glow behind the core, a hexagon mesh that is brightest
        # round the core and fades out, a faint square grid and corner
        # brackets. The live data columns at the edges are drawn per frame
        # (_paint_streams); everything here is static and cached.
        p.fillRect(QRectF(0, 0, W, H), qcol(C.BG))
        for x, y, rad, col, k in ((cx, cy, max(W, H) * 0.42, C.PRI, 0.16),
                                  (cx, cy, max(W, H) * 0.20, C.PRI_DIM, 0.08)):
            g = QRadialGradient(x, y, rad)
            g.setColorAt(0.0, with_alpha(col, k))
            g.setColorAt(1.0, with_alpha(col, 0.0))
            p.fillRect(QRectF(0, 0, W, H), QBrush(g))
        p.setPen(QPen(with_alpha(C.PRI, 0.045), 1.0))
        step = 48
        for gx in range(0, int(W) + 1, step):
            p.drawLine(QPointF(gx, 0), QPointF(gx, H))
        for gy in range(0, int(H) + 1, step):
            p.drawLine(QPointF(0, gy), QPointF(W, gy))
        # hexagon mesh, alpha falling off with distance from the core
        hr = 26.0
        hw, hh = math.sqrt(3) * hr, 1.5 * hr
        reach = max(W, H) * 0.55
        row = 0
        y = -hr
        while y < H + hr:
            off = (hw / 2) if row % 2 else 0.0
            x = -hw + off
            while x < W + hw:
                d = math.hypot(x - cx, y - cy) / reach
                a = 0.22 * max(0.0, 1.0 - d) ** 1.6
                if a > 0.01:
                    path = QPainterPath()
                    for i in range(7):
                        th = math.radians(60 * i - 30)
                        pt = QPointF(x + hr * math.cos(th), y + hr * math.sin(th))
                        path.moveTo(pt) if i == 0 else path.lineTo(pt)
                    p.setPen(QPen(with_alpha(C.PRI, a), 1.0))
                    p.drawPath(path)
                x += hw
            y += hh
            row += 1
        # corner brackets
        p.setPen(QPen(with_alpha(C.PRI, 0.55), 1.6))
        L, m = 26.0, 14.0
        for bx, by, sx, sy in ((m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)):
            p.drawLine(QPointF(bx, by), QPointF(bx + sx * L, by))
            p.drawLine(QPointF(bx, by), QPointF(bx, by + sy * L))

        # vignette, and every edge melts into the window's own ground (no visible frame)
        v = QRadialGradient(cx, H / 2, max(W, H) * 0.75)
        v.setColorAt(0.50, with_alpha(C.BG, 0.0))
        v.setColorAt(1.0, with_alpha(C.BG, 1.0))
        p.fillRect(QRectF(0, 0, W, H), QBrush(v))
        fade = min(90.0, W * 0.08, H * 0.12)
        for x0, y0, x1, y1, rect in ((0, 0, fade, 0, QRectF(0, 0, fade, H)), (W, 0, W - fade, 0, QRectF(W - fade, 0, fade, H)),
                                     (0, 0, 0, fade, QRectF(0, 0, W, fade)), (0, H, 0, H - fade, QRectF(0, H - fade, W, fade))):
            e = QLinearGradient(x0, y0, x1, y1)
            e.setColorAt(0.0, qcol(C.BG))
            e.setColorAt(1.0, with_alpha(C.BG, 0.0))
            p.fillRect(rect, QBrush(e))
        p.end()
        return pm

    # Full 60 Hz only while FRIDAY is speaking, listening or thinking; a resting head
    # breathes just as smoothly at 30, and after two quiet minutes at 15. On battery
    # it never goes above 30. Motion is time-based (dt), so only smoothness changes —
    # this is where an always-on 60 Hz painter was costing a laptop its CPU.
    ACTIVE_STATES = frozenset({"SPEAKING", "LISTENING", "THINKING", "PROCESSING", "WORKING"})

    def _frame_interval(self) -> int:
        now = time.time()
        busy = (self.speaking or self._visemes is not None or self._live_amp > 0.02
                or str(self.state).upper() in self.ACTIVE_STATES)
        if busy:
            self._busy_at = now
        quiet = now - getattr(self, "_busy_at", now)
        ms = 16 if quiet < 3 else 33 if quiet < 120 else 66
        if ms == 16 and self._on_battery():
            ms = 33
        return ms

    def _on_battery(self) -> bool:
        now = time.time()
        if now - getattr(self, "_bat_t", 0.0) > 60:
            self._bat_t = now
            try:
                import psutil
                b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
                self._bat = bool(b is not None and not b.power_plugged)
            except Exception:
                self._bat = False
        return getattr(self, "_bat", False)

    def _step(self):
        if not self._on_screen():
            # Keep a cheap visibility probe for window-manager minimise/restore
            # events; skip avatar/viseme computation while there is no canvas.
            self._tmr.setInterval(250)
            self._step_t = time.time()
            self._live_amp = self._amp_disp = 0.0
            return
        want = self._frame_interval()
        if self._tmr.interval() != want:
            self._tmr.setInterval(want)
            if want == 16:
                self._step_t = time.time()
        self._tick += 1
        now = time.time()

        # ── Live audio reactivity ────────────────────────────────────────────
        # A viseme schedule, if one is playing, gives both the level and the
        # mouth shape for this exact instant; otherwise fall back to the peak
        # level the audio threads pushed in.
        v_open = v_wide = v_level = None
        v_seq = None
        with self._viseme_lock:
            sched = self._visemes
            if sched is not None:
                frames, t0, hop = sched
                i = math.floor((now - t0) / hop)
                if 0 <= i < len(frames):
                    # Hand over recent frames since the last tick, not just the one
                    # under the cursor. This timer runs at 60 Hz but the paint is
                    # throttled and the machine may be busy, so a tick can span two
                    # or three 20 ms frames — and a consonant closure is only two
                    # frames long. Sampling one and discarding the rest is how the
                    # closures between words went missing.
                    j = self._vis_i if self._vis_i is not None else i
                    # Never replay a long backlog after minimization or a stall.
                    v_seq = frames[max(0, j, i - 4):i + 1]
                    self._vis_i = max(j, i + 1)
                    v_level, v_open, v_wide = frames[i]
                    if v_seq:
                        peak = max(f[0] for f in v_seq)
                        if peak > self._live_amp:
                            self._live_amp = peak
                elif i < 0:
                    # A queued schedule is not yet audible; do not open the mouth early.
                    v_open = v_wide = v_level = 0.0
                elif i >= len(frames):
                    self._visemes = None        # schedule spent
                    self._vis_i = None

        # Audio threads push peaks into _live_amp; decay it toward silence so
        # gaps between chunks fade out instead of freezing, then smooth it.
        if self.state == "TEXT_READY" and not self.speaking:
            self._live_amp = self._amp_disp = 0.0
        else:
            self._live_amp *= 0.86
            self._amp_disp += (self._live_amp - self._amp_disp) * 0.45
        amp = self._amp_disp

        # The avatar animates off the very same smoothed level the waveform
        # uses — one audio source, so the mouth can never drift out of sync.
        dt = now - self._step_t
        self._step_t = now
        # Integrated, not derived from absolute time: multiplying wall-clock by
        # a rate that changes with state jumps the rings the instant FRIDAY
        # starts talking. Same lesson the head's sway taught.
        self._core_phase += min(0.10, max(0.0, dt))

        if self._face_shown():
            self._avatar.step(dt, amp, speaking=self.speaking,
                              muted=self.muted, state=self.state,
                              v_open=v_open, v_wide=v_wide or 0.0,
                              v_level=v_level, v_seq=v_seq,
                              v_hop=(sched[2] if sched is not None else 0.02))
        else:
            if now - self._load_t > 1.0:
                self._load_t = now
                try:
                    import psutil
                    self._reactor.set_load(psutil.cpu_percent(None), psutil.virtual_memory().percent)
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            self._reactor.step(dt, self.speaking,
                               self.state in ("THINKING", "PROCESSING"), self.muted,
                               state=self.state, amp=amp)

        self._blink_tick += 1
        if self._blink_tick >= 38:
            self._blink = not self._blink
            self._blink_tick = 0
            _blinked = True
        else:
            _blinked = False

        # Repaint throttling — advancing the animation state above is cheap at
        # 60 Hz, but the paint is heavy. Active (speaking, audio, thinking) runs
        # at ~30 Hz, which is the frame rate animation has used for talking
        # characters forever and is indistinguishable here; idle drops to ~20 Hz
        # so a sleeping HUD stops pinning a CPU core. The visuals stay smooth
        # either way because the animation state keeps stepping at 60 Hz.
        self._paint_tick = (self._paint_tick + 1) % 6
        active = (self.speaking or amp > 0.02
                  or self.state in ("THINKING", "PROCESSING"))
        if _blinked or (self._paint_tick % 2 == 0 if active
                        else self._paint_tick % 3 == 0):
            # Nothing is on screen when the window is hidden or minimised, so
            # rendering the avatar into it is pure waste — and this app is meant
            # to sit running all day. The entry guard pauses hidden animation;
            # current wall-clock visemes are consumed when the canvas resumes.
            if self._on_screen():
                self.update()

    def _on_screen(self) -> bool:
        """True only when this canvas can actually be seen by the user."""
        try:
            if not self.isVisible():
                return False
            win = self.window()
            return not (win.isMinimized() or win.isHidden())
        except Exception:
            return True      # never let a visibility check stop the HUD drawing

    def _face_shown(self) -> bool:
        """FRIDAY's face, unless the core is chosen or the artwork cannot be read."""
        return (self._avatar is not None and self.hud_style == "face"
                and getattr(self._avatar, "broken", False) is not True)

    # ── reactor core ─────────────────────────────────────────────────────────
    # The centrepiece for anyone who did not want a face looking back at them.
    # Built from the same budget as the head — software QPainter, no GPU — and
    # from the same principle: everything on it means something. The rings turn
    # at a rate the state sets, the spectrum ring is the real audio level, and
    # the core brightens with the voice. Nothing here is decoration that moves
    # for its own sake, which is what made the old glowing orb feel dead.

    def _core_colours(self):
        if self.muted:
            return qcol(C.MUTED_C), qcol(C.MUTED_C)
        if self.speaking:
            return qcol(C.PRI), qcol(C.ACC)
        if self.state in ("THINKING", "PROCESSING"):
            return qcol(C.PRI), qcol(C.ACC2)
        if self.state == "LISTENING":
            return qcol(C.PRI), qcol(C.GREEN)
        return qcol(C.PRI), qcol(C.PRI_DIM)

    def _paint_core(self, p: QPainter, cx: float, cy: float, r: float,
                    W: float = 0.0, H: float = 0.0):
        """Draw the reactor core centred on (cx, cy) with core radius r.

        The 3-D model when it was built, the flat ring stack otherwise. Going
        back to the flat one for good is this method calling
        _paint_core_classic, which is kept whole for exactly that."""
        main, acc = self._core_colours()
        amp = 0.0 if self.state in ("SLEEPING", "TEXT_READY") else self._amp_disp
        live = (self.speaking or amp > 0.04) and not self.muted
        self._reactor.labels = W >= cx + r * 1.7 and cx - r * 1.7 >= 0
        self._reactor.paint(p, cx, cy, r, main, acc, qcol(C.WHITE), amp, live,
                            "", muted=self.muted, amber=qcol(C.ACC))   # no caption: the core speaks for itself

    def _paint_authority(self, p: QPainter, W: float) -> None:
        """A red TAM YETKİ mark while FRIDAY acts without asking (core/full_authority.py)."""
        now = time.time()
        if now - getattr(self, "_fa_t", 0.0) > 1.0:
            self._fa_t = now
            try:
                from core import full_authority
                self._fa_on = full_authority.enabled()
            except Exception:
                self._fa_on = False
        if not getattr(self, "_fa_on", False):
            return
        p.save()
        p.setFont(px_font(12, QFont.Weight.DemiBold, spacing=1.6))
        rect = QRectF(W - 150, 14, 132, 26)
        p.setPen(QPen(qcol(C.RED), 1.4))
        p.setBrush(QBrush(with_alpha(C.RED, 0.14)))
        p.drawRoundedRect(rect, 6, 6)
        p.setPen(QPen(qcol(C.RED)))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "TAM YETKİ")
        p.restore()

    # ── data streams at the edges ──────────────────────────────────────────
    # Real numbers, not decoration: processor, memory, network and disk
    # readings rise slowly up two columns at the left and right edges.
    def _stream_lines(self) -> list[str]:
        r = self._reactor
        lines = [f"İŞL {round(r.cpu * 100):>3}%", f"BEL {round(r.ram * 100):>3}%"]
        try:
            import psutil
            n = psutil.net_io_counters()
            lines.append(f"AĞ ↑{n.bytes_sent // 1048576}M ↓{n.bytes_recv // 1048576}M")
            d = psutil.disk_usage(str(Path.home()))
            lines.append(f"DİSK {d.percent:.0f}%")
            lines.append(f"SÜREÇ {len(psutil.pids())}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        lines.append(time.strftime("%H:%M:%S"))
        lines.append(f"0x{random.getrandbits(24):06X}")
        return lines

    def _paint_streams(self, p: QPainter, W: float, H: float) -> None:
        if W < 640 or H < 360:
            return
        now = time.time()
        st = self._streams
        if st is None or now - st["at"] > 1.0:
            lines = self._stream_lines()
            rows = (st or {}).get("rows") or []
            rows = (rows + [lines[(len(rows) + i) % len(lines)] for i in range(2)])[-40:]
            st = self._streams = {"at": now, "rows": rows, "t0": (st or {}).get("t0", now)}
        p.save()
        p.setFont(px_font(11, spacing=0.8))
        lh = 26.0
        shift = ((now - st["t0"]) * 12.0) % lh
        rows = st["rows"]
        for side, x in ((0, 26.0), (1, W - 170.0)):
            col = rows[side::2] or rows
            n = int(H // lh) + 2
            for i in range(n):
                y = H - 60 - i * lh - shift
                if y < 70:
                    break
                txt = col[-1 - (i % len(col))] if col else ""
                fade = min(1.0, (y - 70) / 160.0) * min(1.0, (H - 40 - y) / 80.0)
                p.setPen(QPen(with_alpha(C.PRI if i % 4 else C.ACC, 0.05 + 0.24 * max(0.0, fade))))
                p.drawText(QRectF(x, y, 150, lh), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                           if side == 0 else Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)
        p.restore()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():      # device not ready (e.g. 0-size during layout) — skip cleanly
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        W, H = self.width(), self.height()

        # The backdrop is one cached pixmap, rebuilt only when the size or the
        # theme changes — so live re-theming still repaints it.
        key = (W, H, self.devicePixelRatioF(), C.PRI, C.BG, C.WHITE)
        if self._grid_cache is None or self._grid_key != key:
            self._grid_cache = self._make_grid(W, H)
            self._grid_key = key
        p.drawPixmap(0, 0, self._grid_cache)
        self._paint_streams(p, W, H)
        self._paint_authority(p, W)

        dashboard=getattr(self,"rose_dashboard",False)
        cx, cy = (W*.79 if dashboard else W/2), H/2
        fw = min(W*.40 if dashboard else W,H)
        # The state line and the waveform take the bottom of the canvas; the
        # centrepiece gets the band above them, at any window size.
        sy = min(cy + fw * 0.38, H - 74.0)
        band_t = 30.0
        band_h = max(60.0, sy - 14.0 - band_t)

        if self._face_shown():
            r_head = min(fw * 0.355, band_h / (self._avatar.SPAN + 0.08))
            head_cy = band_t + (band_h - self._avatar.SPAN * r_head) / 2.0 + r_head
            if self.muted:
                main = acc = qcol(C.MUTED_C)
            else:
                main = qcol(C.PRI)
                if self.speaking:
                    acc = qcol(C.ACC)
                elif self.state in ("THINKING", "PROCESSING"):
                    acc = qcol(C.ACC2)
                elif self.state == "LISTENING":
                    acc = qcol(C.GREEN)
                else:
                    acc = qcol(C.PRI)
            self._avatar.paint(p, cx, head_cy, r_head, main, acc, qcol(C.BG))
        else:
            ext = ArcReactor.TOP + ArcReactor.BOTTOM
            r = min(W * (.13 if dashboard else .22), band_h / ext)
            core_cy = band_t + (band_h - ext * r) / 2.0 + ArcReactor.TOP * r
            self._paint_core(p, cx, core_cy, r, W, band_h)

        # state line: a quiet caption under the core, in the state's colour
        tr = {"MUTED": "Sessiz", "SPEAKING": "Konuşuyor", "THINKING": "Düşünüyor",
              "PROCESSING": "İşliyor", "LISTENING": "Dinliyorum, patron",
              "TEXT_READY": "Yazılı komut", "PTT_READY": "Bas-konuş",
              "SLEEPING": "Uykuda", "INITIALISING": "Sistemler açılıyor", "IDLE": "Çevrimiçi", "ONLINE": "Çevrimiçi"}
        if self.muted:
            key, col = "MUTED", qcol(C.MUTED_C)
        elif self.speaking:
            key, col = "SPEAKING", qcol(C.ACC)
        elif self.state in ("THINKING", "PROCESSING"):
            key, col = self.state, qcol(C.ACC2)
        elif self.state == "LISTENING":
            key, col = "LISTENING", qcol(C.GREEN)
        else:
            key, col = str(self.state), qcol(C.PRI)
        txt = tr.get(key, key)
        if key == "SLEEPING" and self.sleep_hint:
            txt = f"{txt} · {self.sleep_hint}"
        p.setFont(px_font(15, QFont.Weight.Medium, spacing=0.6))
        p.setPen(QPen(with_alpha(C.TEXT, 0.88)))
        p.drawText(QRectF(W*.60 if dashboard else 0, sy, W*.38 if dashboard else W, 22), Qt.AlignmentFlag.AlignCenter, txt)

        # voice line: a smooth glowing curve, still while idle, alive with the
        # real audio level (the mic while listening, the voice while speaking)
        wy = sy + 50
        span = min(W * (.30 if dashboard else .55), 560.0)
        amp = self._amp_disp
        x0 = cx - span / 2
        n = 96
        base_col = qcol(C.MUTED_C) if self.muted else (col if amp > 0.05 else qcol(C.PRI))
        path = QPainterPath()
        for i in range(n + 1):
            u = i / n
            env = math.sin(math.pi * u) ** 1.5
            if self.muted or amp < 0.01 or self.state == "TEXT_READY":
                yv = 0.0
            else:
                wave = (math.sin(u * 22.0 + self._tick * 0.21) * 0.6
                        + math.sin(u * 37.0 - self._tick * 0.13) * 0.4)
                yv = env * amp * 27.2 * wave
            pt = QPointF(x0 + span * u, wy + yv)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        line_g = QLinearGradient(x0, 0, x0 + span, 0)
        line_g.setColorAt(0.0, with_alpha(base_col, 0.0))
        line_g.setColorAt(0.5, with_alpha(base_col, 0.95))
        line_g.setColorAt(1.0, with_alpha(base_col, 0.0))
        glow_g = QLinearGradient(x0, 0, x0 + span, 0)
        glow_g.setColorAt(0.0, with_alpha(base_col, 0.0))
        glow_g.setColorAt(0.5, with_alpha(base_col, 0.18 + 0.25 * amp))
        glow_g.setColorAt(1.0, with_alpha(base_col, 0.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QBrush(glow_g), 7.0))
        p.drawPath(path)
        p.setPen(QPen(QBrush(line_g), 1.6))
        p.drawPath(path)

        p.end()   # end deterministically so the backing store never flushes an active painter
