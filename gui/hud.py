"""The middle of the window: FRIDAY's core or her face, the line that says what she is doing, and the words she says beside her."""
from __future__ import annotations

import math
import random
import threading
import time

import psutil
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QSizePolicy, QWidget

from core.swallowed import note as _swallowed
from gui.drawn_apart import Sheet
from gui.reactor import FRAME, ArcReactor
from gui.style import chamfer, px_font, with_alpha
from gui.theme import C, HoloAvatar, core_kind, qcol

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

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        # what the window tells it
        self.muted, self.speaking, self.state, self.sleep_hint = False, False, "INITIALISING", ""
        self.caption, self.show_caption = "", True        # what she is saying, written beside her while she says it
        self.hud_style = self._chosen_style()             # "core" or "face"
        self.opened = None                                # called when the opening is over
        # what is drawn
        self._reactor, self._avatar = ArcReactor(core_kind()), self._face()
        self._caption_a = 0.0
        self._sheet = Sheet(self)
        self._sheet.arrived.connect(self._arrived)
        self._looked, self._seen_at, self._whole, self._even = 0.0, time.monotonic(), 0.0, False
        # what she is heard to say, put here by the thread that plays it
        self._live_amp = self._amp_disp = 0.0             # the loudest of late, and the same made smooth
        self._viseme_lock, self._viseme_epoch = threading.Lock(), 0
        self._visemes = None                              # the mouth's schedule: ([(loud, open, wide)], when it begins to sound, seconds each)
        self._vis_i = None                                # the first of them the mouth has not had yet
        self._step_t, self._load_t = time.time(), 0.0
        self._tmr = QTimer(self)
        self._tmr.setTimerType(Qt.TimerType.PreciseTimer)      # the coarse one comes at uneven moments: that is seen as a stutter
        self._tmr.timeout.connect(self._step)
        self._tmr.start(self.ASLEEP)

    ASLEEP, FULL = 250, 16                                # milliseconds between two steps: while nobody sees it, and at its best

    @staticmethod
    def _chosen_style() -> str:
        try:
            from memory.config_manager import get_hud_style
            return get_hud_style()
        except Exception as exc:                          # noqa: BLE001
            _swallowed(exc)
            return "core"

    @staticmethod
    def _face():
        """Her face, None when it cannot be made: the core stands in its place then."""
        try:
            return HoloAvatar() if HoloAvatar is not None else None
        except Exception as exc:                          # noqa: BLE001
            _swallowed(exc)
            return None

    def showEvent(self, event):
        super().showEvent(event)
        self._step_t = time.time()
        self._tmr.setInterval(self.FULL)

    def hideEvent(self, event):
        super().hideEvent(event)
        self._tmr.setInterval(self.ASLEEP)

    def glance(self, dx: float, dy: float, hold: float = 1.1) -> None:
        """Let her look that way for a moment: at what has just come up."""
        if self._avatar is not None:
            self._avatar.glance(dx, dy, hold)

    # ── her voice, told by the threads that play it ──────────────────────────
    def set_audio_level(self, level: float) -> None:
        """How loud it is now. Only what is louder than before counts here; `_step` lets it fall again."""
        try:
            self._live_amp = max(self._live_amp, min(1.0, float(level)))
        except (TypeError, ValueError) as exc:
            _swallowed(exc)

    def clear_voice_animation(self, epoch=None):
        """She was cut short: whatever was still to be seen of that sentence is dropped."""
        with self._viseme_lock:
            self._viseme_epoch = max(self._viseme_epoch, epoch or 0)
            self._visemes = self._vis_i = None
            self._live_amp = self._amp_disp = 0.0

    def push_visemes(self, frames, hop: float, at: float, epoch=None) -> None:
        """The mouth's shapes for a piece of sound that begins to be HEARD at `at`, one for every `hop` seconds. Pieces are handed over much faster than they sound,
        so each is put behind the ones before it, and a whole answer is one schedule. `epoch`: which answer it belongs to; one that is over is not taken up again."""
        frames, hop, at = list(frames or ()), max(0.001, float(hop)), float(at)
        if not frames or not math.isfinite(hop + at):
            return
        with self._viseme_lock:
            if epoch is not None and epoch < self._viseme_epoch:
                return
            if epoch is not None and epoch > self._viseme_epoch:
                self._viseme_epoch, self._visemes, self._vis_i = epoch, None, None
            if self._visemes is not None and abs(self._visemes[2] - hop) < 1e-6:
                before, began, _hop = self._visemes
                place = round((at - began) / hop)
                if 0 <= place <= len(before) + 1:         # it goes on where the last one ended, or one silent moment later
                    gone = max(0, int((time.time() - began) / hop) - 2)
                    gone = gone if gone > 60 else 0       # what was seen long ago is let go, or the schedule of a long answer would grow for ever
                    whole = (before[:place] + [(0.0, 0.0, 0.0)] * (place - len(before)) + frames)[gone:]
                    self._visemes = whole, began + gone * hop, hop
                    self._vis_i = None if self._vis_i is None else max(0, self._vis_i - gone)
                    return
            self._visemes, self._vis_i = (frames, at, hop), None

    def _heard_now(self, now: float) -> dict:
        """What her mouth has to do at this moment (the `v_…` of HoloAvatar.step); without a schedule it goes by the loudness."""
        nothing = {"v_open": None, "v_level": None, "v_seq": None}
        with self._viseme_lock:
            if self._visemes is None:
                return nothing
            frames, began, hop = self._visemes
            at = math.floor((now - began) / hop)
            if at < 0:                                    # it is waiting to be heard
                return {**nothing, "v_open": 0.0, "v_level": 0.0}
            if at >= len(frames):
                self._visemes = self._vis_i = None
                return nothing
            # All of them since the last step and not only the last: lips that close do so for one or two. After a long gap only the newest few.
            since = at if self._vis_i is None else self._vis_i
            recent, self._vis_i = frames[max(0, since, at - 4):at + 1], max(since, at + 1)
        level, opened, wide = frames[at]
        self._live_amp = max(self._live_amp, *(frame[0] for frame in recent), 0.0)
        return {"v_open": opened, "v_wide": wide, "v_level": level, "v_seq": recent, "v_hop": hop}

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
        """Asked of the computer once a minute."""
        now = time.time()
        if now - getattr(self, "_asked_battery", 0.0) > 60:
            self._asked_battery, self._unplugged = now, False
            try:
                power = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
                self._unplugged = power is not None and not power.power_plugged
            except Exception as exc:                      # noqa: BLE001
                _swallowed(exc)
        return self._unplugged

    def _step(self):
        now = time.time()
        if not self._on_screen():
            self._tmr.setInterval(self.ASLEEP)            # only a look now and then, whether the window is back
            self._step_t, self._live_amp, self._amp_disp = now, 0.0, 0.0
            return
        want = self._frame_interval()
        if self._tmr.interval() != want:
            self._tmr.setInterval(want)
            self._step_t = now if want == self.FULL else self._step_t
        mouth, dt = self._heard_now(now), now - self._step_t
        self._step_t = now
        if self.state == "TEXT_READY" and not self.speaking:
            self._live_amp = self._amp_disp = 0.0
        else:                                             # it falls away between two sounds instead of standing still
            self._live_amp *= 0.86
            self._amp_disp += (self._live_amp - self._amp_disp) * 0.45
        if self._face_shown():
            self._avatar.step(dt, self._amp_disp, speaking=self.speaking, muted=self.muted, state=self.state, **mouth)
        if now - self._load_t > 1.0:
            self._load_t = now
            self._reactor.set_load(psutil.cpu_percent(None), psutil.virtual_memory().percent)
        self._reactor.step(dt, self.speaking, self.state in ("THINKING", "PROCESSING"), self.muted and not self.opening(), state=self.state, amp=self._amp_disp)
        talking = bool(self.caption) and (self.speaking and self.show_caption or now < self._say_until)
        self._caption_a += (talking - self._caption_a) * min(1.0, dt * (6 if talking else 1.6))
        if self.opening():
            self._reactor.progress = min(1.0, (now - self._opening) / OPENING)
            if self._reactor.progress >= 1.0:
                self.end_opening()
        self._even = not self._even                       # at full pace every second step is painted, else every one: the timer has slowed down already
        if (want != self.FULL or self._even) and self._on_screen():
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
        """Can the user see it at all?"""
        window = self.window()
        return self.isVisible() and not (window.isMinimized() or window.isHidden() or self.covered())

    def _face_shown(self) -> bool:
        """FRIDAY's face, unless the core is chosen or the artwork cannot be read."""
        return (self._avatar is not None and self.hud_style == "face"
                and getattr(self._avatar, "broken", False) is not True and not self.opening())

    def _paint_authority(self, p: QPainter, W: float) -> None:
        """A red TAM YETKİ mark while FRIDAY acts without asking (core/full_authority.py)."""
        now = time.time()
        if now - getattr(self, "_fa_t", 0.0) > 1.0:
            self._fa_t = now
            from core import full_authority
            self._fa_on = full_authority.enabled()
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
        p.drawText(QRectF(0, H - 112, W, 62), Qt.AlignmentFlag.AlignCenter, "FRIDAY açılıyor")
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
        super().__init__(parent)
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
