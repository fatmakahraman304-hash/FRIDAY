"""What the rest of FRIDAY sees of the window. main.py makes the one `FridayUI`, and every tool gets it as `player`.

The window lives on the main thread and most of what is asked of it comes from others. So a method here does nothing itself: it sends a signal to the window
(gui/window.py) and Qt carries it over. The ones that say "Thread-safe" may be called from anywhere, and the coding agent shows exactly those to a new tool.
"""
from __future__ import annotations

import os
import sys
import threading
import time

import gui  # noqa: F401 - first: it says what Qt may write to the console, and Qt reads that when it is loaded

from PyQt6.QtCore import QCoreApplication, Qt, QTimer
from PyQt6.QtWidgets import QApplication

from core.swallowed import note as _swallowed
from gui.style import px_font
from gui.window import MainWindow


# ── how large everything is ──────────────────────────────────────────────────
def _screen_scale() -> float:
    """The window was drawn for a screen 900 points high. Windows enlarges nothing by itself on a 1440p monitor, and there all of it came out too small to read.
    Asked in a way that does not touch how Windows treats this program, since Qt sets that later. Elsewhere the system's own scale is right."""
    usual = 1.0
    if sys.platform != "win32":
        return usual
    import ctypes
    try:
        screen = ctypes.windll.user32.GetDC(0)
        try:
            pixels = ctypes.windll.gdi32.GetDeviceCaps(screen, 117)          # DESKTOPVERTRES: the real ones
        finally:
            ctypes.windll.user32.ReleaseDC(0, screen)
        points = pixels * 100 / (ctypes.windll.shcore.GetScaleFactorForDevice(0) or 100)
    except Exception as exc:                     # noqa: BLE001 - then as it was drawn
        _swallowed(exc)
        return usual
    return max(usual, min(2.0, round(points / 45) / 20))


def _set_scale() -> None:
    """Qt takes a scale only before it starts. The user's own (QT_SCALE_FACTOR, or the one on the settings page) comes first."""
    if QApplication.instance() is not None or os.environ.get("QT_SCALE_FACTOR"):
        return
    try:
        from memory.config_manager import get_ui_scale
        chosen = get_ui_scale()
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
        chosen = 0.0
    scale = chosen or _screen_scale()
    if abs(scale - 1.0) > 0.01:
        os.environ["QT_SCALE_FACTOR"] = f"{scale:.2f}"


class _OfTheWindow:
    """An attribute that is really the window's: main.py puts its answers here ("somebody wrote something" → call this), and the window calls them."""

    def __set_name__(self, owner, name):
        self._name = name

    def __get__(self, ui, owner=None):
        return self if ui is None else getattr(ui._win, self._name)

    def __set__(self, ui, value):
        setattr(ui._win, self._name, value)


class FridayUI:
    on_text_command = _OfTheWindow()
    on_interrupt = _OfTheWindow()
    on_voice_change = _OfTheWindow()
    on_audio_device_change = _OfTheWindow()
    on_wake_toggle = _OfTheWindow()
    on_wake_manual = _OfTheWindow()
    on_push_to_talk = _OfTheWindow()
    ptt_hold = _OfTheWindow()
    wake_get_state = _OfTheWindow()
    get_plugins = _OfTheWindow()
    get_plugin_settings = _OfTheWindow()
    skydive_toggle = _OfTheWindow()

    def __init__(self):
        _set_scale()
        if QApplication.instance() is None:
            QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
            QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)      # 125 % is 125 % and not 100: lines stay sharp
        self._app = QApplication.instance() or QApplication(sys.argv)
        self._app.setStyle("Fusion")
        self._app.setFont(px_font(13))
        self._win = MainWindow()
        self._win._application_player = self
        from core import function_tests
        function_tests.set_player(self)          # SİSTEM DENETİMİ opens and closes panels through this object
        self._win.show()
        if receipt := os.environ.pop("FRIDAY_RESTART_RECEIPT", ""):
            QTimer.singleShot(0, lambda: self._sign(receipt))

    def _sign(self, receipt: str) -> None:
        """Tell the updater that waits for it that the new version has really come up."""
        try:
            if self._win.isVisible():
                open(receipt, "xb").close()
        except OSError as exc:
            self.write_log(f"SYS: Yeniden açılış doğrulaması iletilemedi: {exc}")

    def run(self) -> None:
        """The window's own loop; it ends when the window is closed for good."""
        self._app.exec()

    # ── what the window knows ────────────────────────────────────────────────
    @property
    def muted(self) -> bool:
        """Is the microphone off?"""
        return self._win._muted

    @muted.setter
    def muted(self, wanted: bool):
        if wanted != self._win._muted:
            self._win._toggle_mute()

    assistant_name = property(lambda ui: ui._win._assistant_name)

    @property
    def current_file(self) -> str | None:
        """The file or folder that lies on the drop zone."""
        return self._win._drop_zone.current_file()

    @property
    def ready(self) -> bool:
        """Is there a key to work with?"""
        return self._win._ready

    def wait_for_api_key(self):
        """Holds the thread it is called on until there is a key."""
        while not self.ready:
            time.sleep(0.1)

    # ── a question before something is done ──────────────────────────────────
    def show_confirm(self, title: str, detail: str, token: str) -> None:
        """Thread-safe: put a question up (core/confirm.py)."""
        self._win._confirm_sig.emit(str(title), str(detail), token)

    def hide_confirm(self) -> None:
        """Thread-safe: take the question down."""
        self._win._confirm_hide_sig.emit()

    def request_tool_approval(self, report: dict, decided) -> None:
        """Thread-safe: show the approval dialog for a learned tool; decided(True|False) is called
        on the Qt thread with the PERSON's answer. Nothing else can approve a tool."""
        self._win._tool_approval_sig.emit(report, decided)

    # ── her voice and what she is doing ──────────────────────────────────────
    def set_audio_level(self, level: float) -> None:
        """Thread-safe: how loud it is now, 0 to 1."""
        self._win.hud.set_audio_level(level)

    def push_visemes(self, frames, hop: float, at: float, epoch=None) -> None:
        """Thread-safe: how her mouth moves with the sound that will be heard at `at` (gui/hud.py)."""
        self._win.hud.push_visemes(frames, hop, at, epoch=epoch)

    def clear_voice_animation(self, epoch=None) -> None:
        self._win.hud.clear_voice_animation(epoch)

    def glance(self, dx: float, dy: float, hold: float = 1.1) -> None:
        """Let her look somewhere for a moment, each way -1 to 1."""
        self._win.hud.glance(dx, dy, hold)

    def set_state(self, state: str):
        """LISTENING, THINKING, SPEAKING, SLEEPING … for her face and the chip. Any thread."""
        self._win._state_sig.emit(state)

    def set_engine_status(self, phase: str) -> None:
        self._win._engine_status_sig.emit(phase)

    def set_caption(self, text: str) -> None:
        """What FRIDAY is saying, shown beside the core while she says it. Any thread: a plain store, read at the next frame."""
        self._win.hud.caption = str(text or "")

    def set_mode_note(self, note: str) -> None:
        """A standing mode beside the state chip ('SESSİZ MOD', 'TOPLANTI'); '' clears it. Any thread."""
        self._win._mode_note_sig.emit(str(note or ""))

    def set_sleep_hint(self, how: str) -> None:
        """What wakes her this time, shown under the core while she sleeps. Set before the state."""
        self._win.hud.sleep_hint = str(how or "")

    # ── the conversation ─────────────────────────────────────────────────────
    def write_log(self, text: str):
        """Thread-safe: a line in the conversation ("FRIDAY: …", "SYS: …"). Some of them become a card on the screen as well."""
        if str(text).startswith(("GELİŞTİRME:", "[msg]")):
            try:
                from memory.continuity import record
                record("İşlem sonucu", text)
            except Exception as exc:             # noqa: BLE001
                self._win._log_sig.emit(f"SYS: İşlem hafızaya kaydedilemedi: {exc}")
        self._win._log_sig.emit(text)
        try:
            from core.hud_cards import log_cards
            for card in log_cards(text):
                self._win._hud_card_sig.emit(card)
        except Exception as exc:                 # noqa: BLE001 - the line itself is written
            _swallowed(exc)

    def show_hud(self, card: dict) -> None:
        """Thread-safe: put one card on the screen (core/hud_cards.py)."""
        if isinstance(card, dict):
            self._win._hud_card_sig.emit(dict(card))

    def show_content(self, title: str, text: str):
        """Thread-safe: show a longer text on a plate of its own."""
        self._win._content_sig.emit(title[:48], text[:4000])

    def show_quiz(self, topic: str, questions, grade=None) -> None:
        """Thread-safe: put a quiz up and come back at once; the user takes his time and the result comes in as if he had written it.
        `grade(question, given)` marks an answer, and None from it means that FRIDAY is to judge that one."""
        self._win._quiz_sig.emit(str(topic or ""), list(questions or []), grade)

    def hide_quiz(self) -> None:
        """Thread-safe: take the quiz away."""
        self._win._quiz_hide_sig.emit()

    # ── pictures and films in the middle ─────────────────────────────────────
    def show_image(self, path: str, title: str = "") -> None:
        """Thread-safe: a picture where she stands. A picture, a film and the camera share that place, so `stop_video` closes any of them."""
        self._win._image_open_sig.emit(str(path or ""), str(title or ""))

    def show_video(self, source: str, title: str = "", muted: bool = True, audio_source: str = "") -> None:
        """Thread-safe: play a film there, from the disk or from an address. Without its sound unless asked for: it would talk over her.
        `audio_source`: where its sound is, when that comes by itself (YouTube)."""
        self._win._video_open_sig.emit(str(source or ""), str(title or ""), bool(muted), str(audio_source or ""))

    def stop_video(self) -> None:
        """Thread-safe: close the film or picture and let her come back."""
        self._win._video_close_sig.emit()

    def set_video_muted(self, muted: bool) -> None:
        """Thread-safe: the film's sound off or on."""
        self._win._video_mute_sig.emit(bool(muted))

    def video_is_playing(self) -> bool:
        """Does a film or a picture stand in the middle?"""
        return self._win.video_is_playing()

    def video_speed(self, rate: float) -> None:
        """The video on the display plays at this rate (1.0 = as it was made)."""
        self._win._video_speed_sig.emit(float(rate))

    def seek_video(self, seconds: float, relative: bool = True) -> None:
        """Thread-safe: on or back in the film by so many seconds (a minus goes back); with relative=False to that second of it."""
        self._win._video_seek_sig.emit(float(seconds), bool(relative))

    def pause_video(self, paused: bool = True) -> None:
        """Thread-safe: hold the film where it is, or let it go on."""
        self._win._video_pause_sig.emit(bool(paused))

    def video_state(self) -> dict:
        """{"kind": "video" | "image" | "", "position", "duration" (seconds), "paused"}; {} while the window is busy."""
        try:
            return dict(self._win.video_state())
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
            return {}

    def show_drawing(self, plans: list, picture: str = "", title: str = "") -> None:
        """Thread-safe: plan sheets (core/live_plan.py steps) are drawn line by line in a window of their own; the finished picture goes to the
        middle of the HUD when the last line stands."""
        self._win._drawing_sig.emit(list(plans), str(picture or ""), str(title or ""))

    # ── the camera ───────────────────────────────────────────────────────────
    def start_camera_stream(self) -> None:
        """Thread-safe: show what the camera sees."""
        self._win.start_camera_stream()

    def stop_camera_stream(self) -> None:
        """Thread-safe: close it again."""
        self._win.stop_camera_stream()

    def scan_camera(self):
        """Schedule a one-frame scan on the desktop."""
        self._win._scan_request_sig.emit()

    def research_scan(self, subject: str, book: bool):
        self._win._scan_research_sig.emit(subject, book)

    # ── the globe ────────────────────────────────────────────────────────────
    def show_world_map(self, visible: bool) -> None:
        """Thread-safe: show the native world map or close it."""
        self._win._world_map_sig.emit(visible)

    def show_route(self, found: dict) -> None:
        """Thread-safe: draws the way between two places on the globe."""
        self._win._route_result_sig.emit(found)

    def show_world_layer(self, name: str, spot: dict | None = None) -> None:
        """Thread-safe: earthquakes ("quakes"), aircraft ("planes") or "events" on the globe; "clear" takes everything off."""
        self._win._world_layer_sig.emit(name, spot)

    def show_map_places(self, places: list) -> None:
        """Thread-safe delivery of geocoding results to the globe."""
        self._win._map_places_sig.emit(places)

    # ── the other screens ────────────────────────────────────────────────────
    def show_control_center(self, opened: bool = True) -> None:
        """Thread-safe: open (or close) the Control Centre — FRIDAY's network
        of capabilities and the live activity feed."""
        self._win._control_center_sig.emit(bool(opened))

    def show_audit(self, run: bool = True) -> None:
        """Thread-safe: open the SİSTEM DENETİMİ page; run=True starts the full audit."""
        self._win._audit_sig.emit(bool(run))

    def holo_desk_command(self, parameters: dict) -> dict:
        """Thread-safe, bounded acknowledgement; never opens a camera."""
        report=parameters.get("report")          # called later, on the Qt thread, when a thing that was asked for stands on the table
        request={"params":{k:v for k,v in parameters.items() if k!="report"},"event":threading.Event(),"report":report}
        self._win._holo_desk_sig.emit(request)
        if not request["event"].wait(4.0 if parameters.get("mode") not in (None,"open","close","status") else 1.0):
            return {"status":"unverified","reason":"Qt işlem sonucu zamanında alınamadı."}
        return request["result"]

    def step_aside(self, working: bool) -> None:
        """Thread-safe: minimise FRIDAY while the screen agent works (True), restore after (False)."""
        self._win._agent_window_sig.emit(bool(working))

    def agent_overlay(self, command: str, data: dict | None = None, wait: float = 0.0) -> None:
        """Thread-safe: the screen agent's on-screen pill/ring. With `wait` the
        caller blocks (up to that many seconds) until the Qt thread has done it
        — used to be sure the overlay is hidden before a click or a screenshot."""
        payload = dict(data or {})
        done = threading.Event() if wait else None
        if done is not None:
            payload["done"] = done
        self._win._agent_overlay_sig.emit(str(command), payload)
        if done is not None:
            done.wait(wait)

    def skydive_ui(self, command: str, data: dict | None = None, wait: float = 0.0) -> None:
        """Thread-safe: Skydive's panel and marks (gui/skydive.py). With `wait` the caller blocks until the Qt thread has done it."""
        done = threading.Event() if wait else None
        self._win._skydive_sig.emit(str(command), {**(data or {}), "done": done})
        if done is not None:
            done.wait(wait)

    def debate(self, command: str, data: dict | None = None) -> None:
        """Thread-safe: Tartışma Odası — open | say | hear | note | continue | summary | stop | close | voice_on | voice_off."""
        self._win._debate_sig.emit(str(command), dict(data or {}))

    @property
    def debate_open(self) -> bool:
        """Best-effort read from any thread: is the debate room on screen?"""
        try:
            return bool(self._win.debate_is_open())
        except Exception:
            return False

    def youtube(self, command: str = "open") -> None:
        """Thread-safe: the YouTube screen — open | close."""
        self._win._youtube_sig.emit(str(command))

    def code_chat(self, command: str = "open", data: dict | None = None) -> None:
        """Thread-safe: Kod Ajanı — open (data={"session": id} for one conversation) | close."""
        self._win._code_chat_sig.emit(str(command), dict(data or {}))

    # ── the program itself ───────────────────────────────────────────────────
    def close_assistant(self) -> None:
        """Thread-safe: use the same cleanup path as closing the window."""
        self._win._close_assistant_sig.emit()

    def request_app_update(self) -> None:
        """Run the normal updater on the UI thread after a verified merge."""
        self._win._request_update_sig.emit()

    def start_update(self) -> None:
        """Thread-safe: press GÜNCELLE — used when the phone or another device asks."""
        self._win._remote_update_sig.emit()

    def go_back_a_version(self) -> None:
        """Thread-safe: put the version before the last update back and restart."""
        self._win._version_back_sig.emit()

    def prompt_reconfig(self):
        """Thread-safe: ask for the key again, after it was refused."""
        self._win._ready = False
        self._win._reconfig_sig.emit()
