"""gui/hud.py — The centre of the HUD: the avatar or the reactor core, the state line and the waveform.

Split out of ui.py; behaviour unchanged."""
from __future__ import annotations
from core.swallowed import note as _swallowed

import math
import random
import threading
import time

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QSizePolicy, QWidget

from gui.theme import (
    C,
    HoloAvatar,
    core_kind,
    qcol,
)

from gui.style import chamfer, px_font, with_alpha

from gui.drawn_apart import Sheet
from gui.reactor import FRAME, ArcReactor

OPENING = 6.6              # seconds the opening takes; a click or a key ends it at once
OPENING_LINES = ("Sesini dinlemeye hazırlanıyorum", "Hafızamı açıyorum", "Uygulamalarına bağlanıyorum",
                 "Cihazlarını arıyorum", "Çizim araçlarını hazırlıyorum", "Geldim")


class Backdrop(QWidget):
    """What lies behind everything: deep space in the core's colour, a floor of light going away to the
    horizon and, while a page is open, the plate the page stands on. One cached picture per size and look."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._key = self._pm = None
        self.plate = QRectF()                 # the open page's plate; empty on the home screen
        self.core_x = .5                      # where the core stands, as a share of the width

    def show_plate(self, rect: QRectF, core_x: float) -> None:
        if rect != self.plate or core_x != self.core_x:
            self.plate, self.core_x = rect, core_x
            self.update()

    def _make(self, W: int, H: int) -> QPixmap:
        dpr = self.devicePixelRatioF()
        pm = QPixmap(max(1, round(W * dpr)), max(1, round(H * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(qcol(C.DARK))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(QRectF(0, 0, W, H), qcol(C.BG))
        g = QRadialGradient(W * self.core_x, H * .42, max(W, H) * .52)
        g.setColorAt(0.0, with_alpha(C.PRI_GHO, .55))
        g.setColorAt(.5, with_alpha(C.PRI_GHO, .14))
        g.setColorAt(1.0, with_alpha(C.PRI_GHO, 0.0))
        p.fillRect(QRectF(0, 0, W, H), QBrush(g))
        top = H * .74
        fade = QLinearGradient(0, top, 0, H)
        fade.setColorAt(0.0, with_alpha(C.ACC, 0.0))
        fade.setColorAt(1.0, with_alpha(C.ACC, .26))
        p.setPen(QPen(QBrush(fade), 1.0))
        for i in range(-16, 17):
            p.drawLine(QPointF(W / 2 + i * W * .018, top), QPointF(W / 2 + i * W * .13, H))
        for i in range(1, 10):
            y = top + (H - top) * (i / 9.5) ** 2
            p.drawLine(QPointF(0, y), QPointF(W, y))
        rng = random.Random(4)
        p.setPen(Qt.PenStyle.NoPen)
        for _ in range(int(W * H / 13000)):
            p.setBrush(QBrush(with_alpha(C.PRI, rng.uniform(.10, .42))))
            r = rng.uniform(.6, 1.3)
            p.drawEllipse(QPointF(rng.uniform(0, W), rng.uniform(0, H)), r, r)
        p.end()
        return pm

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        W, H = self.width(), self.height()
        key = (W, H, self.devicePixelRatioF(), C.BG, self.core_x)
        if key != self._key:
            self._pm, self._key = self._make(W, H), key
        p.drawPixmap(0, 0, self._pm)
        if not self.plate.isEmpty():
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            edge = QLinearGradient(self.plate.topLeft(), self.plate.bottomRight())
            for at, c in ((0.0, C.PRI), (.22, C.BORDER), (.72, C.BORDER), (1.0, C.ACC)):
                edge.setColorAt(at, qcol(c))
            p.setBrush(QBrush(with_alpha(C.PANEL, .97)))
            p.setPen(QPen(QBrush(edge), 1.3))
            p.drawPolygon(chamfer(self.plate, 24))
        p.end()


class HudCanvas(QWidget):
    _opening = None                        # when the opening began; None once she is there
    _say_until = 0.0
    _seen, _seen_at = True, 0.0
    covered = staticmethod(lambda: False)  # does a screen lie over the whole window? The window says (gui/window.py). Every picture
    #                                        of the core painted all of the YouTube studio and of Kod Ajanı again, thirty times a second

    def __init__(self, face_path: str, assistant_name: str = "FRIDAY", parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.muted    = False
        self.speaking = False
        self.state    = "INITIALISING"
        self.sleep_hint = ""
        self._assistant_name = assistant_name

        # Her hologram. If it cannot be imported or its artwork is unreadable the core stands in,
        # so the middle of the screen is never empty.
        self._avatar = None
        if HoloAvatar is not None:
            try:
                self._avatar = HoloAvatar()
            except Exception:
                self._avatar = None

        self._reactor = ArcReactor(core_kind())   # the chosen core (gui/reactor.py)
        self._load_t = 0.0                    # last processor / memory sample for its arcs
        self.caption = ""                     # what she is saying, written beside her while she says it
        self._caption_a = 0.0
        self.show_caption = True
        self._say_until = 0.0
        self._opening = None                  # when the opening began, None once she is there
        self.opened = None                    # callable: () -> None — the opening is over

        # Which centrepiece to draw. Read once here and changed live by the
        # settings toggle; the avatar object is kept either way so switching
        # back is instant and costs no reload.
        try:
            from memory.config_manager import get_hud_style
            self.hud_style = get_hud_style()
        except Exception:
            self.hud_style = "core"
        self._core_phase = 0.0

        self._sheet = Sheet(self)
        self._sheet.arrived.connect(self._arrived)
        self._seen, self._looked, self._seen_at, self._whole = True, 0.0, time.monotonic(), 0.0

        self._tick       = 0
        self._step_t     = time.time()
        # Which of two steps is painted (see _step()).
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
        self._tmr.setTimerType(Qt.TimerType.PreciseTimer)      # the coarse one comes at uneven moments: that is seen as a stutter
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

    # ── the opening ──────────────────────────────────────────────────────────
    def start_opening(self) -> None:
        """"FRIDAY açılıyor": a spark, the light gathering round it, the rings taking their places one by one."""
        self._opening = time.time()
        self._reactor.born, self._reactor.dying, self._reactor.birth = 0.0, False, OPENING
        self._reactor.progress = 0.0
        self.update()

    def say(self, text: str, seconds: float) -> None:
        """Words of hers that are written but not spoken: a greeting beside the core, gone after a while."""
        self.caption, self._say_until = str(text), time.time() + seconds

    def opening(self) -> bool:
        return self._opening is not None

    def end_opening(self) -> None:
        if self._opening is None:
            return
        self._opening = None
        self._reactor.progress, self._reactor.birth = None, 1.6
        self._reactor.born = 1.0
        if self.opened is not None:
            self.opened()
        self.update()

    def mousePressEvent(self, event):         # noqa: N802 - Qt naming
        if self.opening():
            self.end_opening()
        super().mousePressEvent(event)

    def set_core(self, kind: str) -> None:
        self._reactor.set_kind(kind)
        self.update()

    # Her motion is computed 60 times a second while FRIDAY speaks, listens or thinks (every second time it is
    # painted: 30 pictures), else 30 times, and 15 after two quiet minutes. On battery never above 30. While the
    # user works in another program she only needs 15: the rest of the computer's time is that program's.
    # Every picture that is not computed at 60 is painted: once two brakes stood one after the other here, and on
    # battery a listening FRIDAY showed ten pictures a second.
    ACTIVE_STATES = frozenset({"SPEAKING", "LISTENING", "THINKING", "PROCESSING", "WORKING"})

    still = False                             # something heavy goes on beside it: one picture a second is enough

    def _frame_interval(self) -> int:
        if self.still:
            return 1000
        if not self._seen and time.monotonic() - self._seen_at > 1.5:
            return 200                        # a page lies over her: looked at now and then, whether it is gone
        now = time.time()
        busy = (self.speaking or self._visemes is not None or self._live_amp > 0.02
                or str(self.state).upper() in self.ACTIVE_STATES)
        if busy:
            self._busy_at = now
        quiet = now - getattr(self, "_busy_at", now)
        ms = 16 if quiet < 3 or self.opening() else 33 if quiet < 120 else 66
        if ms == 16 and self._on_battery():
            ms = 33
        if ms < 66 and not self.opening() and not self.speaking and self._visemes is None and not self._in_front():
            ms = 66
        return max(ms, min(66, round(self._reactor.cost * 2000))) if ms != 16 else ms

    @staticmethod
    def _in_front() -> bool:
        """Is the user in FRIDAY, or in another program beside or over it?"""
        app = QGuiApplication.instance()
        return app is None or app.applicationState() == Qt.ApplicationState.ApplicationActive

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
        # The core's own clock runs in both views: the ring round her face is the core's.
        if now - self._load_t > 1.0:
            self._load_t = now
            try:
                import psutil
                self._reactor.set_load(psutil.cpu_percent(None), psutil.virtual_memory().percent)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        self._reactor.step(dt, self.speaking,
                           self.state in ("THINKING", "PROCESSING"), self.muted and not self.opening(),
                           state=self.state, amp=amp)
        talking = bool(self.caption) and (self.speaking and self.show_caption or now < self._say_until)
        self._caption_a += ((1.0 if talking else 0.0) - self._caption_a) * min(1.0, dt * (6 if talking else 1.6))
        if self.opening():
            self._reactor.progress = min(1.0, (now - self._opening) / OPENING)
            if self._reactor.progress >= 1.0:
                self.end_opening()

        # Evenly: every second step at 60 Hz, else every step. The timer has slowed down already (_frame_interval).
        self._paint_tick = (self._paint_tick + 1) % 2
        if want != 16 or self._paint_tick == 0:
            # Nothing is on screen when the window is hidden or minimised, so
            # rendering the avatar into it is pure waste — and this app is meant
            # to sit running all day. The entry guard pauses hidden animation;
            # current wall-clock visemes are consumed when the canvas resumes.
            if self._on_screen():
                self._next_picture()

    def _next_picture(self) -> None:
        """Orders the next picture (gui/drawn_apart.py), or draws it here when nobody else does. A page lying over the canvas
        keeps paintEvent from being called: then only a look now and then, whether it is gone."""
        now = time.monotonic()
        if not self._seen and now - self._looked < .4:
            return
        self._looked, W, H = now, self.width(), self.height()
        if not self._seen or self._reactor.grown() <= .01 or min(W, H) < 40:
            self.update()
            return
        side = 2 * self._core_place(W, H)[2] * FRAME * self.devicePixelRatioF()
        if not self._sheet.ask(side, side, core=self._reactor.said(), face=self._avatar.looks() if self._face_shown() else None):
            self.update()

    def _arrived(self) -> None:
        self._seen = False                                       # until paintEvent comes
        now, W, H = time.monotonic(), self.width(), self.height()
        half = self._core_place(W, H)[2] * FRAME * 1.24 + 26     # the core and the scales beside it: nothing else moves
        if self._caption_a > .01 or self.opening() or now - self._whole > 1 or half * 2 >= W:
            self._whole = now
            self.update()
        else:
            self.update(QRectF(W / 2 - half, 0, 2 * half, H).toAlignedRect())

    def _on_screen(self) -> bool:
        """True only when this canvas can actually be seen by the user."""
        try:
            if not self.isVisible():
                return False
            win = self.window()
            return not (win.isMinimized() or win.isHidden() or self.covered())
        except Exception:
            return True      # never let a visibility check stop the HUD drawing

    def _face_shown(self) -> bool:
        """FRIDAY's face, unless the core is chosen or the artwork cannot be read."""
        return (self._avatar is not None and self.hud_style == "face"
                and getattr(self._avatar, "broken", False) is not True and not self.opening())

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

    def _core_place(self, W: float, H: float) -> tuple[float, float, float]:
        """Centre and radius of the core: as large as the room above the state line allows."""
        room = H - (118 if self.opening() else 46)
        half = max(20.0, min(W * .5, room * .5))
        return W / 2, max(half, room / 2), half / FRAME

    def _paint_gauges(self, p: QPainter, W: float, cx: float, cy: float, half: float) -> None:
        """Two long scales either side of the core, each with a light sliding along it."""
        if W < half * 2 + 420 or self.opening():
            return
        t, r = self._reactor.t, half * 1.24
        for side in (-1, 1):
            if side < 0 and self._caption_a > .05:
                continue
            mid = 0.0 if side > 0 else math.pi
            path = QPainterPath()
            for i in range(41):
                a, n = mid + 1.04 * (i / 40 - .5), 15 if i % 10 == 0 else 9 if i % 5 == 0 else 4
                path.moveTo(cx + math.cos(a) * (r + 6), cy + math.sin(a) * (r + 6))
                path.lineTo(cx + math.cos(a) * (r + 6 + n), cy + math.sin(a) * (r + 6 + n))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(with_alpha(C.PRI, .34), 1))
            p.drawPath(path)
            box = QRectF(cx - r, cy - r, 2 * r, 2 * r)
            p.setPen(QPen(with_alpha(C.PRI, .45), 1.2))
            p.drawArc(box, round((-math.degrees(mid) - 29.8) * 16), round(59.6 * 16))
            at = mid + .42 * math.sin(t * .5 * side + side)
            p.setPen(QPen(with_alpha(C.ACC2, .95), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(box, round((-math.degrees(at) - 2.9) * 16), round(5.8 * 16))

    def _paint_caption(self, p: QPainter, W: float, H: float, half: float) -> None:
        """What she is saying, to the left of her."""
        room = (W - 2 * half) / 2 - 56
        if self._caption_a < .02 or room < 150 or not self.caption:
            return
        text = " ".join(self.caption.split())
        size = max(17.0, min(28.0, room / 11))
        p.setFont(px_font(size, QFont.Weight.Light))
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap
        while text and p.fontMetrics().boundingRect(QRect(0, 0, int(room), 9999), int(flags), text).height() > H * .52:
            head, dot, rest = text.partition(". ")          # a long answer: the newest sentences stay
            text = rest if dot else "…" + text[max(2, len(text) // 5):].partition(" ")[2]
        p.setPen(QPen(with_alpha(C.TEXT, self._caption_a)))
        p.drawText(QRectF(30, H * .1, room, H * .72), int(flags), text)

    def _paint_opening(self, p: QPainter, W: float, H: float) -> None:
        k = self._reactor.progress or 0.0
        p.setFont(px_font(max(26.0, min(50.0, W * .034)), QFont.Weight.Light))
        p.setPen(QPen(with_alpha(C.TEXT, min(1.0, k * 6))))
        p.drawText(QRectF(0, H - 112, W, 62), Qt.AlignmentFlag.AlignCenter, f"{self._assistant_name} açılıyor")
        p.setFont(px_font(16))
        p.setPen(QPen(with_alpha(C.PRI_DIM, min(1.0, k * 6))))
        p.drawText(QRectF(0, H - 48, W, 26), Qt.AlignmentFlag.AlignCenter,
                   OPENING_LINES[min(len(OPENING_LINES) - 1, int(k * len(OPENING_LINES)))])

    _STATES = {"MUTED": "Sessiz", "SPEAKING": "Konuşuyor", "THINKING": "Düşünüyor",
               "PROCESSING": "İşliyor", "LISTENING": "Dinliyorum, patron",
               "TEXT_READY": "Yazılı komut", "PTT_READY": "Bas-konuş",
               "SLEEPING": "Uykuda", "INITIALISING": "Sistemler açılıyor", "IDLE": "Çevrimiçi", "ONLINE": "Çevrimiçi"}

    def _state_line(self) -> str:
        key = "MUTED" if self.muted else "SPEAKING" if self.speaking else str(self.state)
        text = self._STATES.get(key, key)
        return f"{text} · {self.sleep_hint}" if key == "SLEEPING" and self.sleep_hint else text

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():      # device not ready (e.g. 0-size during layout) — skip cleanly
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        W, H = self.width(), self.height()
        self._seen, self._seen_at = True, time.monotonic()
        cx, cy, r = self._core_place(W, H)
        half = r * FRAME
        self._paint_gauges(p, W, cx, cy, half)
        draw = None
        if self._face_shown():
            def draw(core, _level):
                self._avatar.paint(core._p, core._cx, core._cx, core._cx, kind=core.kind)
        self._reactor.paint(p, cx, cy, r, muted=self.muted and not self.opening(), draw=draw, ready=self._sheet.image())
        self._paint_authority(p, W)
        if self.opening():
            self._paint_opening(p, W, H)
            return
        self._paint_caption(p, W, H, half)
        # state line: a quiet caption under the core
        p.setFont(px_font(15 if W > 460 else 13, QFont.Weight.Medium, spacing=0.4))
        p.setPen(QPen(with_alpha(C.MUTED_C if self.muted else C.TEXT, 0.88)))
        p.drawText(QRectF(4, min(H - 28.0, cy + half + 8), W - 8, 22), Qt.AlignmentFlag.AlignCenter, self._state_line())


class SideCore(HudCanvas):
    """The core at the left while a page is open: the same core and the same face as in the middle, only elsewhere."""

    def __init__(self, main: HudCanvas, parent=None):
        super().__init__("", main._assistant_name, parent)
        self._main = main
        self._reactor, self._avatar = main._reactor, main._avatar
        self.setMinimumSize(120, 120)
        self.show_caption = False

    def _step(self):
        m = self._main
        self.muted, self.speaking, self.state = m.muted, m.speaking, m.state
        self.sleep_hint, self.hud_style = m.sleep_hint, m.hud_style
        self._live_amp, m._live_amp = max(self._live_amp, m._live_amp), 0.0
        with m._viseme_lock:
            self._visemes = m._visemes
        super()._step()

    def _paint_authority(self, p, W):
        pass
