"""FRIDAY begins here: what has to be done before anything else, the conversation with Gemini Live (`FridayLive`), and the window it belongs to (`main`)."""
from __future__ import annotations

import subprocess
import sys

if sys.platform == "win32":
    class _NoBlackWindow(subprocess.Popen):
        """A program started in the background opens no console, unless it is asked for by its flags."""

        def __init__(self, *args, **kw):
            flags = kw.get("creationflags", 0)
            wanted = flags & (subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED_PROCESS)
            kw["creationflags"] = flags & ~subprocess.CREATE_NO_WINDOW if wanted else flags | subprocess.CREATE_NO_WINDOW
            super().__init__(*args, **kw)

    subprocess.Popen = _NoBlackWindow


def _swallowed(exc=None):
    """core.swallowed.note, imported only when an error is actually swallowed: this module is
    loaded by the stdlib-only startup preflight, before FRIDAY's other modules may load."""
    try:
        from core.swallowed import note
        note(exc, _depth=2)
    except Exception:   # noqa: S110 — logging an error must never become one
        return


for _console in (sys.stdout, sys.stderr):        # a Turkish console knows no emoji, and one printed there would end the conversation. None under pythonw
    if hasattr(_console, "reconfigure"):
        try:
            _console.reconfigure(encoding="utf-8", errors="replace")
        except Exception as _exc:                # noqa: BLE001 - a pipe, or whatever stands in for a console there
            _swallowed(_exc)

# Do not load Qt, audio, settings or memory from a partially applied version.
if __name__ == "__main__":
    from pathlib import Path as _StartupPath
    from core.startup_guard import preflight as _startup_preflight
    _startup_preflight(_StartupPath(__file__).resolve().parent)
    from core import one_home as _one_home
    _one_home.gather()                           # her folders in one place, before any of them is open
    from core import one_friday as _one_friday
    if not _one_friday.enter(_StartupPath(__file__).resolve().parent):
        raise SystemExit(0)                      # FRIDAY is open already and has come forward
    if _one_home.settle(_StartupPath(__file__).resolve().parent):
        raise SystemExit(0)                      # her program's folder is moved now; she opens again from there

try:                                             # Windows may never have fetched the root of a site's certificate: certifi's are taken too (core/tls.py)
    from core import tls as _tls
    _tls.install()
except Exception as _exc:                        # noqa: BLE001
    print(f"[tls] {type(_exc).__name__}: {_exc}")

import asyncio
import contextlib
import base64
import re
import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

try:
    import sounddevice as sd
except OSError as exc:
    if sys.platform.startswith("linux") and "PortAudio library not found" in str(exc):
        raise SystemExit(
            "FRIDAY ses kütüphanesi PortAudio bulunamadı. Linux paket yöneticisinden "
            "PortAudio’yu kurup yeniden başlat. Debian/Ubuntu paketi: libportaudio2."
        ) from exc
    raise
import numpy as np

from actions.background_monitor import add_monitor, check_all as monitor_check_all, list_monitors, remove_monitor
from actions.proactive import ProactiveEngine
from actions.screen_processor import _capture_camera, _capture_screen
from actions.system_monitor import SystemMonitor, get_system_status
from actions.web_search import _news as _fetch_news_sync
from core import audio_devices, confirm as confirm_gate, dictation, echo as core_echo, gemini as _gemini, hold, live_prompt, live_tools, mic_tone, my_words
from core import outcome, pace as core_pace, provenance, skydive, undo as undo_stack, viseme
from core.action_loader import discover_actions
from core.echo import EchoGuard
from core.last_words import LastWords
from core.lazyimport import LazyModule
from core.live_transcript import combined_text, merge_input_chunk
from core.plugin_loader import discover_plugins
from core.snap_wake import SnapDetector, is_sleep_command
from core.viseme import VisemeStream
from core.voice_commands import is_close_command, other_message_command, whatsapp_call_command, whatsapp_command
from core.wake_word import WakeWordDetector, is_ready as wake_is_ready
from core.write_down import DICTATION, TALK, Writer
from memory.config_manager import get_brief_enabled, get_input_device, get_output_device, get_push_to_talk_enabled, get_quick_reply_enabled, get_wake_word_enabled, save_wake_word_enabled
from memory.memory_manager import MEMORY_CATEGORIES, asked_to_keep, load_memory, search_memory, set_trim_notifier, update_memory
from ui import FridayUI

genai = LazyModule("google.genai")               # with the first conversation: the window opens without it
types = LazyModule("google.genai.types")

LIVE_MODEL = _gemini.LIVE_MODELS[0]              # the one she speaks with now, chosen anew for every line; plugins that speak with a model of their own look here
CHANNELS, CHUNK_SIZE = 1, 1024                   # one ear, one mouth; how much sound is taken or given at a time
SEND_SAMPLE_RATE, RECEIVE_SAMPLE_RATE = 16000, 24000

WAKE_SLEEP_TIMEOUT = 120.0                       # seconds nobody speaks until she waits for her name again
_TAIL_MARGIN = 0.25                              # what a room goes on sounding when the speaker is done
_STALL_LIMIT = 30.0                              # an answer comes within a second or two, and a slow tool is heard of in between: after this the line is dead
_MOUTH_SLACK = 0.15                              # how far the mouth's clock may be off before it is set again
_LOOK_AGAIN = 4.0                                # seconds until another picture may be taken: in the echo of her own words she asked for one again
_REPEAT_MIN = 12                                 # letters: anything shorter may well be said twice ("evet, evet")
_WORLD_NEWS = "top world news today"
_WHY = {"new voice": "yeni ses", "audio device": "ses aygıtı değişti", "listening model": "dinleme modeli değişti", "new skill": "yeni yetenek", "go_away": "sunucu bağlantıyı tazeliyor",
        "no response": "cevap gelmedi"}


def _call_in_the_room() -> bool:
    """Safe inside the audio callback, for the same reasons as _debate_speaking."""
    check = getattr(sys.modules.get("core.whatsapp_call"), "room_is_loud", None)
    try:
        return bool(check and check())
    except Exception:
        return False


def _debate_speaking() -> bool:
    """Is the debate room (core/debate.py) talking out loud? Never imports it:
    if the room was never opened the module is not loaded and nothing speaks."""
    # The module can be in sys.modules while the Qt thread is still importing it
    # (half-initialised), and this runs inside the audio callback, where an
    # exception becomes a CFFI error dialog. So: look the function up safely
    # and never raise.
    air = getattr(sys.modules.get("core.youtube_sound"), "on_air", None)       # a film plays with its sound on the YouTube screen
    if air is not None and air.is_set():
        return True
    room = sys.modules.get("core.debate")
    check = getattr(room, "is_speaking", None) if room is not None else None
    if check is None:
        return False
    try:
        return bool(check())
    except Exception:
        return False


def _debate_room():
    """core/debate.py while its room is on screen, otherwise None. Never imports it, for the same reasons."""
    room = sys.modules.get("core.debate")
    try:
        return room if room is not None and room.is_open() else None
    except Exception:
        return None


def _has_key() -> bool:
    from memory.config_manager import load_api_keys
    try:
        return bool(str(load_api_keys().get("gemini_api_key") or "").strip())
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
        return False


def _clean_transcript(text: str) -> str:
    """What was written down, without the signs that are no letters. The spaces around it stay: they say where a word ends. "" when nothing is left."""
    text = re.sub(r"(?i)<ctrl\d+>|[\x00-\x08\x0b-\x1f]", "", text)
    return text if text.strip() else ""


def _is_repeat_chunk(text: str, said: list) -> bool:
    """The server sends the end of an answer again when a tool worked in the middle of it."""
    text = text.strip()
    return text in (combined_text(said) if len(text) >= _REPEAT_MIN else [one.strip() for one in said[-1:]])


def _cut_speaker(stream) -> None:
    """Throw away what the sound device still holds and open it again for the next sentence."""
    stream.abort()
    stream.start()


def _told_together(notes: list[str]) -> str:
    """Several things to say become one turn: a turn each was a spoken answer each, one after the other."""
    notes = list(dict.fromkeys(notes))
    if len(notes) == 1:
        return notes[0]
    return (f"[SEVERAL NOTES] {len(notes)} things came up together. Give ONE reply that covers all of them in this order, a short sentence each, "
            "and nothing twice; never a reply per note.\n\n" + "\n\n".join(f"({i}) {note}" for i, note in enumerate(notes, 1)))


class _NewLine(Exception):
    """Ends the conversation on purpose, to go on over a new line; with keep_context=False it begins empty."""

    def __init__(self, keep_context: bool = True):
        super().__init__(f"keep_context={keep_context}")
        self.keep_context = bool(keep_context)


def _new_line(exc: BaseException) -> _NewLine | None:
    """The `_NewLine` in what a group of tasks ended with, if that was it."""
    if isinstance(exc, BaseExceptionGroup):
        return next(filter(None, map(_new_line, exc.exceptions)), None)
    return exc if isinstance(exc, _NewLine) else None


class FridayLive:
    def __init__(self, ui: FridayUI):
        self.ui, self._asst_name = ui, "FRIDAY"
        # The line to Gemini, and the loop it runs on
        self.session = self.audio_in_queue = self.out_queue = self._loop = None
        self._reconnect_event: asyncio.Event | None = None
        self._turn_done_event: asyncio.Event | None = None
        self._remote_commands: asyncio.Queue | None = None   # what other devices asked this computer to do
        self._reconnect_keep, self._reconnect_reason = True, ""       # False: the next conversation begins empty
        # What the server gives for taking up a conversation that broke off. Kept here and never on the disk: a new start is a new day, with its own summary of the last.
        self._resume_handle: str | None = None
        self._goaway_pending = False                 # the server said that it will close the line
        self._rx_deadline = None                     # an answer is owed until then (_watch_stall)
        self._enhanced_live = self._tuned_live = True         # what the server may refuse; taken back when it does
        self._platform_notes_shown = False           # once in a run, and not at every new line
        self._outbox: list = []                      # what arrived while there was no session (sent on reconnect)
        self._say_queue = deque()                    # (queued at, text): volunteered sentences waiting for calm
        self._last_said_at = float("-inf")
        # Her voice
        self._speaking_lock, self._is_speaking = threading.Lock(), False
        self._interrupted = False                    # cut short: the rest of that answer is thrown away
        self._yield_voice = False                    # another device answers aloud (core/sync_hub.voice_owner): here she works, silent and not listening
        self._voice_gain, self._gain_checked = 1.0, float("-inf")     # her own level (core/voice_level.py)
        self._visemes = VisemeStream()               # the mouth's shapes, from the words
        self._out_latency = 0.20                     # what the speaker still holds when she has finished; asked of the device in _play_audio
        self._tail_until = 0.0                       # until then her last words may still be in the room
        self._play_cursor = 0.0                      # when the sound written next will be heard; the mouth goes by this
        self._echo = core_echo.ACTIVE = EchoGuard()
        self._last_out_logged = ""
        # The user: when he last spoke, what he holds down, whether he is here
        self._last_user_speech = time.monotonic()
        self._session_log: deque = deque(maxlen=40)  # the last turns, for taking up a dropped connection
        self._away_since: float | None = None        # when the user was last seen leaving (core/away.py)
        self._away_asleep = False                    # FRIDAY was asleep then: their wake command comes first
        self._quiet_was_on = False                   # quiet mode was on: tell what it held back once it ends
        self._quiet_slept = False                    # asleep for a meeting/call: wake when the quiet ends
        self._update_checked, self._update_offered = None, ""         # when GitHub was last asked; the version already offered (asked once, not every half hour)
        self._ptt_enabled = self._ptt_held = False
        self._ptt = None                             # core.hotkey.PushToTalk
        self._sky_key = self._sky_type = None        # Skydive's shortcuts, heard in every program: open or close, and talking or typing
        self._sky_turn = False                       # what is being said began while Skydive was open: it is for Skydive
        self._sky_back = False                       # Skydive has just been shut: she may say that she is back
        # Her eyes
        self._pending_vision = None                  # (picture, its type, the question, "screen" | "camera"), sent right after the tool's answer
        self._vision_cam_active = self._vision_close_pending = self._vision_busy = False
        self._vision_last_time = float("-inf")
        # What goes on by itself
        self._sys_monitor, self._proactive, self._routines = SystemMonitor(), ProactiveEngine(), None
        self._briefing_sent = False

        ui.on_text_command, ui.on_interrupt = self._on_text_command, self.interrupt
        ui.on_voice_change, ui.on_audio_device_change = self._on_voice_change, self._on_audio_device_change
        ui.on_push_to_talk, ui.ptt_hold = self.set_push_to_talk, self._on_ptt
        self._find_tools()
        self._lend_abilities()
        self._take_up_work()
        self._begin_listening()

    def _find_tools(self) -> None:
        """actions/ and plugins/ are read; a tool may not take the name of one that is there already."""
        own, folder = {t["name"] for t in live_tools.TOOLS}, Path(__file__).resolve().parent
        self._action_registry = discover_actions(folder / "actions", own, logger=lambda line: print(f"[Araçlar] {line}"))
        shipped = own | self._action_registry.names()
        self._plugin_registry = discover_plugins(folder / "plugins", shipped, logger=lambda line: print(f"[Eklentiler] {line}"),
                                                 notify=lambda line: self.ui.write_log(f"SYS: {line}"))
        self.ui.get_plugins, self.ui.get_plugin_settings = self._plugin_registry.list_for_ui, self._plugin_registry.settings_schemas
        # a tool FRIDAY learned can never be approved under the name of one she was shipped with
        self.ui.reserved_tool_names = lambda: shipped | {p["name"] for p in self._plugin_registry.list_for_ui() if not p.get("external")}
        from core import function_tests
        function_tests.use_registries(self._action_registry, self._plugin_registry)          # SİSTEM DENETİMİ tries every job with these same tools

    def _all_tools(self) -> list:
        return live_tools.TOOLS + self._action_registry.get_tool_declarations() + self._plugin_registry.get_tool_declarations()

    def _lend_abilities(self) -> None:
        """What a plugin may ask of her, through the `player` it is given. All of it runs on the plugin's own thread, so that a long job does not stop the conversation."""
        ui = self.ui
        ui.request_say = self.plugin_say             # say something in the middle of a job
        ui.tool_catalog, ui.run_tool = self._tool_catalog, self._run_tool_for_plugin
        ui.reload_plugins = self.reload_plugins      # learn_new_skill: offer a just-written tool
        ui.request_sleep = self._sleep_after_reply   # quiet_mode(listen=false): stop listening
        ui.request_snap_sleep = lambda: self._after_reply(self._sleep_until_snap)            # quiet_mode(action=sleep): "uyu", said in other words
        ui.lend_mic = self._lend_mic
        ui.friday_talking = lambda: bool(self._is_speaking or self._tail_active())
        ui.hear_again = lambda: self.request_reconnect(keep_context=False, reason="listening model")

    def _take_up_work(self) -> None:
        """Everything that waited for her to come back. One that fails is said and costs only itself."""
        def chrome():
            from core import chrome_bridge           # the owner's own Chrome (browser_bridge/ extension)
            threading.Thread(target=chrome_bridge.Bridge.get, name="chrome-bridge-start", daemon=True).start()

        def whatsapp():                              # conversations the owner had left running
            from core import whatsapp_call, whatsapp_chat
            whatsapp_chat.resume(self.ui)
            whatsapp_call.resume(self.ui)

        def jobs():
            from memory.continuity import recover_jobs
            if getattr(self.ui, "_jobs_recovered", False) is not True:
                recover_jobs()
                self.ui._jobs_recovered = True

        def background():                            # finished ones can speak, and one that a restart cut off goes on
            from core.tasks import desktop
            desktop.attach(self.ui)

        def routines():                              # without them _own_schedules does the least of it
            from core.routines import desktop
            self._routines = desktop.attach(desktop.CallbackHost(
                ready=self._routine_ready, idle_seconds=lambda: time.monotonic() - self._last_user_speech, say=self._routine_say, prompt=self.plugin_say,
                builtin=self._routine_builtin, log=self.ui.write_log))

        def reminders():
            from actions.reminder import repair_waiting
            if fixed := repair_waiting():
                self.ui.write_log(f"SYS: Bekleyen {fixed} hatırlatıcı onarıldı; Friday kapalıyken de görünecek.")

        for what, begin in (("Chrome bağlantısı", chrome), ("WhatsApp", whatsapp), ("yarım kalan işler", jobs), ("arka plan görevleri", background), ("rutinler", routines),
                            ("hatırlatıcılar", reminders)):
            try:
                begin()
            except Exception as exc:                 # noqa: BLE001
                print(f"[FRIDAY] {what} açılmadı: {type(exc).__name__}: {exc}")
        for name, work in (("resume-work", self._resume_interrupted_work), ("freellmapi-start", self._start_freellmapi)):
            threading.Thread(target=work, daemon=True, name=name).start()

    def _begin_listening(self) -> None:
        """Awake unless she waits for her name; asleep, the microphone's sound goes nowhere but to the ear on this computer."""
        self._snap_after, self._snap_detector = 0.0, None
        self._wake_detector, self._wake_enabled = None, get_wake_word_enabled()
        self._awake = not self._wake_enabled
        self.ui.wake_get_state, self.ui.on_wake_toggle, self.ui.on_wake_manual = self._wake_state, self._ui_wake_toggle, self._ui_wake_manual
        self.ui.skydive_opened, self.ui.skydive_closed, self.ui.skydive_toggle = self._sky_opened, self._sky_closed, self._sky_toggle
        for keys in (self._sky_keys, lambda: get_push_to_talk_enabled() and self.set_push_to_talk(True)):
            try:
                keys()
            except Exception as exc:                 # noqa: BLE001
                print(f"[FRIDAY] kısayol dinlenemiyor: {exc}")
        skydive.keys_changed = self._sky_keys


    @staticmethod
    def _start_freellmapi():
        """FreeLLMAPI connected but closed: open its desktop app (it then stays up)."""
        try:
            from core import brains, freellmapi
            if brains.is_on("freellmapi"):
                print(f"[FreeLLMAPI] {freellmapi.start(wait=30)}")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    # ── asleep and awake ─────────────────────────────────────────────────────
    def _wake_state(self) -> dict:
        """{"enabled", "awake", "ready"}. A running ear is ready; otherwise its files are looked for, without loading it."""
        running = self._wake_detector is not None and self._wake_detector.ready
        return {"enabled": self._wake_enabled, "awake": self._awake, "ready": running or wake_is_ready()}

    def _ensure_wake_detector(self) -> bool:
        if self._wake_detector is None:
            self._wake_detector = WakeWordDetector(on_detect=lambda: self.wake(reason="Hey FRIDAY"), logger=lambda line: print(f"[Uyandırma] {line}"),
                                                   notify=lambda line: self.ui.write_log(f"SYS: {line}"))
        return self._wake_detector.ready or self._wake_detector.start()

    def wake(self, reason: str = "wake word") -> None:
        if self._awake or self._leaving:
            return
        self._awake = True
        ear, self._snap_detector = self._snap_detector, None
        if ear is not None and reason != "parmak şıklatması":           # was a snap missed? Tells a deaf microphone from a detector too strict for it
            best = "hiçbiri şıklatmaya benzemedi" if ear.best < 0 else "biri şıklatmaya benziyordu ama emin olamadım" if ear.best < ear.MAYBE else "şıklatmaya benzeyeni vardı ama yetmedi"
            self.ui.write_log(f"SYS: Uyurken {ear.sudden} ani ses duydum" + (f"; {best} (en iyisi {ear.best:.1f}, gereken {ear.SURE})." if ear.sudden else "."))
        if reason not in ("sessiz mod bitti", "remote command", "ev alarmı", "eve geliş"):      # the user's own hand
            self._quiet_slept = False
            from core import quiet
            quiet.listening_again()
        self._last_user_speech = time.monotonic()   # from here on it counts how long nobody speaks
        try:
            from core import sync_hub
            sync_hub.set_active(True)
            if reason != "remote command":          # spoken to on purpose: answer here
                sync_hub.claim()
                self._yield_voice = False
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        if not self.ui.muted:
            self.ui.set_state("LISTENING")
        self.ui.write_log(f"SYS: Uyandım ({reason}).")

    def sleep(self, reason: str = "timeout") -> None:
        """Deaf to everything but what wakes her. The owner's other devices are told that she no longer listens here."""
        was_awake, self._awake = self._awake, False
        if not was_awake:
            return
        try:
            from core import sync_hub
            sync_hub.set_active(False)
        except Exception as exc:                     # noqa: BLE001
            _swallowed(exc)
        detector = getattr(self, "_wake_detector", None)
        if detector is not None:
            detector.reset()        # what was said before she slept must not wake her
        self.set_speaking(False)
        # Asleep with nothing that listens is asleep for good: in a meeting no snap was heard at all (26.12.2026).
        named = bool(self._wake_enabled and detector is not None and detector.ready)
        if self._snap_detector is None and not named:
            self._listen_for_snap(twice=self._quiet_slept)
        how = self._how_to_wake()
        self.ui.set_state("SLEEPING")
        self.ui.write_log(f"SYS: Uyuyorum ({reason}). Uyandırmak için: {how}." + ("" if named else " Mikrofon kapalıysa önce aç."))

    def _how_to_wake(self) -> str:
        """What wakes her from this sleep; also written under the core."""
        snap = self._snap_detector
        how = "Hey FRIDAY de" if snap is None else "iki kez parmak şıklat ya da yaz" if snap.twice else "parmak şıklat ya da yaz"
        if hasattr(self.ui, "set_sleep_hint"):
            self.ui.set_sleep_hint(how)
        return how

    def _listen_for_snap(self, twice: bool = False) -> None:
        self._snap_after = time.monotonic() + 0.6
        self._snap_detector = SnapDetector(SEND_SAMPLE_RATE, twice=twice)

    def _sleep_until_snap(self) -> None:
        """"Uyu": one snap wakes her. A meeting the model began for the same words is taken back."""
        from core import quiet
        begun = quiet.state()
        if begun.get("listen") is False and time.time() - float(begun.get("since") or 0.0) < 30:
            quiet.stop()
        self._quiet_slept = False
        if self._snap_detector is not None and not self._snap_detector.twice:
            return
        self._listen_for_snap()
        if self._is_speaking or (self.audio_in_queue and not self.audio_in_queue.empty()):
            self.interrupt()
        self.sleep(reason="uyu dedin")
        self._how_to_wake()                                    # asleep already, for a meeting: one snap is enough now

    def _wake_from_snap(self, detector: SnapDetector) -> None:
        if detector is self._snap_detector and not self.ui.muted:
            self.wake(reason="parmak şıklatması")

    async def _run_sleep_watch(self) -> None:
        """Waiting for her name, she goes back to sleep when nobody has spoken for a while. Never without a running ear: nothing would wake her."""
        while True:
            await asyncio.sleep(5)
            ear = self._wake_detector
            if not (self._wake_enabled and self._awake and ear is not None and ear.ready) or self._is_speaking or _debate_room():       # listening to a debate is not being away
                continue
            if time.monotonic() - self._last_user_speech > WAKE_SLEEP_TIMEOUT:
                self.sleep(reason=f"{WAKE_SLEEP_TIMEOUT / 60:.0f} dakikadır konuşan yok")

    def _ui_wake_toggle(self, enable: bool) -> str:
        """The switch on the settings page: "enabled", "disabled", "need_download" (the ear is not installed) or "failed"."""
        if enable and not wake_is_ready():
            return "need_download"
        on = bool(enable) and self._ensure_wake_detector()
        self._wake_enabled = on
        save_wake_word_enabled(on)
        if on:
            self.sleep(reason="uyandırma kelimesi açıldı")
        elif enable:
            self.ui.write_log("SYS: Hey FRIDAY algılayıcısı başlatılamadı. Uyandırma kapalı.")
            return "failed"
        else:
            self.wake(reason="uyandırma kelimesi kapatıldı")
        return "enabled" if on else "disabled"

    def _ui_wake_manual(self) -> None:
        if not self._awake:
            self.wake(reason="düğmeye bastın")
        elif self._wake_enabled:                     # without her name to wake her she is not put to sleep from here
            self.sleep(reason="düğmeye bastın")

    # ── tools for a plugin that puts others to work ──────────────────────────
    def _tool_catalog(self) -> list[dict]:
        """Every tool there is: name, description, fields."""
        try:
            return self._action_registry.get_tool_declarations() + self._plugin_registry.get_tool_declarations()
        except Exception as exc:                     # noqa: BLE001
            print(f"[Araçlar] liste okunamadı: {exc}")
            return []

    def _run_tool_for_plugin(self, name: str, parameters: dict) -> str:
        """One tool, for a plugin: what it said comes back and nothing goes to the conversation. A failure is told in core/outcome's words, which the caller knows from
        a success."""
        for registry in (self._action_registry, self._plugin_registry):
            if registry.has(name):
                try:
                    return registry.run(name, parameters or {}, player=self.ui)
                except Exception as exc:             # noqa: BLE001
                    return outcome.failed(name, f"the tool raised an error: {exc}")
        return outcome.failed(name, "there is no such tool")

    def _keep_task(self, task: asyncio.Task) -> asyncio.Task:
        """asyncio holds a running task only loosely, and one that nobody else holds may be thrown away in the middle of its work."""
        kept = self.__dict__.setdefault("_bg_tasks", set())
        kept.add(task)
        task.add_done_callback(kept.discard)
        return task

    def _stop_engines(self) -> None:
        """No routine begins any more; a background job ends after the step it is in and goes on at the next start."""
        try:
            if routines := getattr(self, "_routines", None):
                routines.shutdown()
            from core.tasks import desktop
            if (engine := desktop.engine()) is not None:
                engine.shutdown(wait=2.0)
        except Exception as exc:                     # noqa: BLE001
            print(f"[FRIDAY] arka plan işleri durdurulurken: {exc}")

    _leaving = False

    def leave(self) -> None:
        """The window begins to close: from here on not a word. Everything that has a voice of its own stops too. Any thread, once."""
        if self._leaving:
            return
        self._leaving, self._awake = True, False
        self._say_queue.clear()
        self._outbox.clear()
        self.interrupt()

        def others():
            from core import whatsapp_call
            for stop in (self._sky_leave, whatsapp_call.leave):
                try:
                    stop()
                except Exception as exc:
                    _swallowed(exc)
        self._silenced = threading.Thread(target=others, daemon=True, name="friday-hush")
        self._silenced.start()

    def finish(self) -> None:
        """Called on the Qt thread after the window has closed."""
        self.leave()
        self._stop_engines()
        self._silenced.join(3.0)

    # ── what the routines ask for (core/routines), on a thread of their own ──
    def _routine_ready(self) -> bool:
        """Something said now would be heard, and would not cut into her own words."""
        return bool(getattr(self, "session", None) and getattr(self, "_loop", None) and getattr(self, "_awake", False) and not self._is_speaking)

    def _routine_say(self, text: str) -> None:
        try:                                   # seen as well as heard
            if callable(getattr(self.ui, "show_hud", None)):
                self.ui.show_hud({"id": f"reminder:{time.monotonic()}", "kind": "info", "title": "HATIRLATMA",
                                  "icon": "⏰", "value": time.strftime("%H:%M"),
                                  "detail": " ".join(str(text).split())[:80], "state": "ok"})
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        self.plugin_say(f"[REMINDER — the user asked earlier to be reminded of this now]\n{text}\nTell them now, shortly, in the language they speak with you, and call no tool.")

    def _routine_builtin(self, name: str, options: dict) -> None:
        """The routines FRIDAY was shipped with."""
        if name in ("night_review", "night_briefing", "youtube_daily"):
            from plugins import night_shift, youtube_studio
            if name == "night_review":
                night_shift.build_report(options)
            else:
                said = night_shift.show_report(self.ui) if name == "night_briefing" else youtube_studio.daily(options, self.ui, self.plugin_say)
                if said:                                       # a channel is looked at every ten minutes, mostly for nothing
                    self.ui.write_log("SYS: " + said)
            return
        work = {"briefing": self._send_startup_briefing, "checkin": self._routine_checkin, "news_watch": self._routine_news_watch}.get(name)
        if work is None:
            raise ValueError(f"unknown built-in routine '{name}'")
        if not (getattr(self, "_loop", None) and self.session):
            raise RuntimeError("there is no line to the server now")
        asyncio.run_coroutine_threadsafe(work(options), self._loop)

    async def _routine_checkin(self, options: dict) -> None:
        """She asks by herself how it goes. What to ask is left to the model: it is given the hour, the memory and the last turns."""
        if not self.session or self._quiet():
            return
        self._proactive.mark_triggered()
        focuses = [str(one) for one in options.get("focuses") or () if str(one).strip()]
        try:
            memory, followed = await asyncio.gather(asyncio.to_thread(load_memory), asyncio.to_thread(list_monitors))
            self._say_queue.append((time.monotonic(), self._proactive.build_prompt(
                memory=memory, monitors=followed or None, recent_turns=list(self._session_log)[-8:] or None, focuses=focuses or None)))
        except Exception as exc:                     # noqa: BLE001
            print(f"[FRIDAY] kendiliğinden soru hazırlanamadı: {exc}")

    async def _routine_news_watch(self, _options: dict | None = None) -> None:
        """New headlines on the followed subjects, said aloud."""
        if self._quiet():
            return
        try:
            self._tell_news(await asyncio.to_thread(monitor_check_all))
        except Exception as exc:                     # noqa: BLE001
            print(f"[FRIDAY] izlenen konulara bakılamadı: {exc}")

    async def _own_schedules(self) -> None:
        """Only when the routines could not be loaded: a look at the news every half hour, and a question when it has been still for long."""
        news_at = time.monotonic() + 300
        while True:
            await asyncio.sleep(60)
            now = time.monotonic()
            if not self.session or not self._awake or self._is_speaking or self._quiet():
                continue
            if now >= news_at and now - self._last_user_speech > 30:
                news_at = now + 1800
                await self._routine_news_watch()
            if self._proactive.should_trigger(self._last_user_speech):
                await self._routine_checkin({})

    def _tell_news(self, alerts: list) -> None:
        """New headlines on followed subjects, one by one at a calm moment; kept while the user is away, and until the
        connection is back when it is down (a headline is found once and never again)."""
        if not alerts:
            return
        kept = load_memory().get("identity", {}).get("language", {})
        lang = str(kept.get("value", "") if isinstance(kept, dict) else kept).strip() or "Turkish"
        for alert in alerts:
            self.plugin_say(f"{alert}\n\nTell the user about it in {lang}, in one short sentence of your own.")

    def plugin_say(self, instruction: str) -> None:
        """Have her say something, from any thread and in the middle of a job. `instruction` tells what; the words are her own, in the user's language."""
        if self._leaving:
            return
        if self._hold_for_later(instruction):
            return                                    # nobody would hear it: told when they are back
        loop = getattr(self, "_loop", None)
        if not loop or not self.session:
            self._outbox.append(instruction)          # said as soon as the session is back
            return
        # Never cut into a sentence: a user turn injected while FRIDAY is talking (or while
        # the user is) interrupts the reply. Queue it; _drain_say sends it at the next calm
        # moment, one at a time, a few seconds apart.
        if all(text != instruction for _at, text in list(self._say_queue)):
            self._say_queue.append((time.monotonic(), instruction))

    _turn_open = 0.0        # since when a question is being answered (words, tools and all); 0: nobody waits for an answer
    _TURN_LIMIT = 60.0      # an answer that never comes holds nothing back for longer
    _SAY_GAP = 6.0          # seconds between two volunteered sentences
    _SAY_CALM = 2.5         # the user's own words must have ended this long ago
    _SAY_MAX_WAIT = 120.0   # past this it is said anyway — late beats never

    def _calm_for_say(self, now: float) -> bool:
        if self._is_speaking or (self.audio_in_queue is not None and not self.audio_in_queue.empty()):
            return False
        if now - (self._last_user_speech or 0.0) < self._SAY_CALM:
            return False
        if self._turn_open and now - self._turn_open < self._TURN_LIMIT:
            return False                                # a note now would cut into the answer, or be answered on top of it
        return now - self._last_said_at >= self._SAY_GAP

    async def _drain_say(self) -> None:
        """Send what plugins and the background want said, at a calm moment and all of it in one reply."""
        from core import heartbeat
        while True:
            await asyncio.sleep(0.4)
            heartbeat.beat("say_queue")
            if not self._say_queue or not self.session or skydive.on() or _debate_room():
                continue
            now = time.monotonic()
            queued_at = self._say_queue[0][0]
            if not self._calm_for_say(now) and now - queued_at < self._SAY_MAX_WAIT:
                continue
            text = _told_together([self._say_queue.popleft()[1] for _ in range(min(6, len(self._say_queue)))])
            self._last_said_at = now
            try:
                await self.session.send_client_content(
                    turns={"role": "user", "parts": [{"text": text}]}, turn_complete=True)
            except Exception as e:
                print(f"[PluginSay] {e}")
                self._outbox.append(text)

    # ── a line that says nothing any more ────────────────────────────────────
    def _arm_stall(self) -> None:
        """Something was sent that wants an answer. The clock is not set again while it runs, or a few more questions into a dead line would keep it from ever ringing."""
        self._rx_deadline = self._rx_deadline or time.monotonic() + _STALL_LIMIT

    def _clear_stall(self) -> None:
        """Something came: the line is alive."""
        self._rx_deadline = None

    async def _watch_stall(self) -> None:
        """The server can stop answering without closing the line: what is sent goes out, nothing comes back and nothing fails. Then the line is made anew; the conversation goes on."""
        while self._rx_deadline is None or time.monotonic() < self._rx_deadline:
            await asyncio.sleep(2)
        self._clear_stall()
        self.ui.write_log(f"SYS: {_STALL_LIMIT:.0f} saniyedir cevap gelmiyor; yeniden bağlanıyorum.")
        self.request_reconnect(keep_context=True, reason="no response")

    def reload_plugins(self, announce: str = "") -> list[str]:
        """Read plugins/ again, from any thread, and make the line anew so that the model is offered what was just written. `announce` is said there first. Returns the names of the
        plugins there are."""
        shipped = {t["name"] for t in live_tools.TOOLS} | self._action_registry.names()
        try:
            registry = discover_plugins(Path(__file__).resolve().parent / "plugins", shipped, logger=lambda line: print(f"[Eklentiler] {line}"),
                                        notify=lambda line: self.ui.write_log(f"SYS: {line}"))
        except Exception as exc:
            self.ui.write_log(f"SYS: Eklentiler yeniden yüklenemedi: {exc}")
            return []
        self._plugin_registry = registry
        self.ui.get_plugins = registry.list_for_ui
        self.ui.get_plugin_settings = registry.settings_schemas
        if announce:
            self._outbox.append(announce)          # said as soon as the new session is up
        self.request_reconnect(keep_context=True, reason="new skill")
        return sorted(d.get("name", "") for d in registry.get_tool_declarations())

    def request_reconnect(self, keep_context: bool = True, reason: str = ""):
        """Make the line anew, from any thread. keep_context=False: the conversation begins empty, for what the server does not change in one that is taken up."""
        self._reconnect_keep, self._reconnect_reason = keep_context, reason
        if getattr(self, "_loop", None) and self._reconnect_event is not None:
            self._loop.call_soon_threadsafe(self._reconnect_event.set)

    def _on_voice_change(self):
        """The voice belongs to the conversation: one that is taken up again would come back with the old one."""
        self.request_reconnect(keep_context=False, reason="new voice")

    def _on_audio_device_change(self):
        """Microphone and speaker are opened together with the line."""
        self.request_reconnect(keep_context=True, reason="audio device")

    def _ensure_executor(self):
        """Look at the threads before connecting. Once their pool had been shut under a loop that still ran, and from then on not even Gemini's address could be looked up: she tried
        for ever and never came back. It is a pool of her own, large enough for a long coding job beside the small ones."""
        loop = asyncio.get_running_loop()
        pool, refused = getattr(loop, "_default_executor", None), getattr(loop, "_executor_shutdown_called", False)
        dead = pool is not None and (getattr(pool, "_shutdown", False) or getattr(pool, "_broken", False))
        if pool is not None and not dead and not refused:
            return
        if refused:
            loop._executor_shutdown_called = False   # else asyncio does not take the new one either
        if dead:
            self.ui.write_log("SYS: Duran iş parçacıkları yenilendi.")
        loop.set_default_executor(ThreadPoolExecutor(max_workers=32, thread_name_prefix="friday"))

    async def _watch_reconnect(self):
        """Ends the conversation when a new line is wanted; run() then makes it."""
        await self._reconnect_event.wait()
        self._reconnect_event.clear()
        self.ui.write_log(f"SYS: Yeniden bağlanıyorum ({_WHY.get(self._reconnect_reason, 'ayar değişti')})" + ("." if self._reconnect_keep else "; yeni bir konuşma başlıyor."))
        raise _NewLine(self._reconnect_keep)

    def _resume_interrupted_work(self) -> None:
        time.sleep(25)                      # let the window and the session come up
        try:
            from datetime import datetime, timezone
            from memory.continuity import projects
            recent = []
            for p in projects(unfinished_only=True, limit=5):
                try:
                    age = (datetime.now(timezone.utc) - datetime.fromisoformat(p["updated"])).total_seconds()
                except Exception:
                    continue
                if p["status"] == "yarıda kaldı" and age < 6 * 3600:
                    recent.append(p)
            if not recent:
                return
            from actions import dev_agent
            p = recent[0]
            if hold.on():                   # "acil dur" outlives a restart: nothing starts by itself
                self.ui.write_log(f"SYS: '{p['title']}' yarıda kalmıştı; 'acil dur' açık olduğu için başlatmadım. "
                                  "'Çalışmaya devam et' deyip projeyi sürdürmemi isteyebilirsin.")
                return
            result = dev_agent.resume(str(p["id"]), player=self.ui)
            if str(result).startswith("[STARTED]"):
                self.ui.write_log(
                    f"SYS: '{p['title']}' projesi yarıda kalmıştı; "
                    f"kodlama görevi yeniden başlatıldı (#{p['id']}).")
            else:
                self.ui.write_log(
                    f"SYS: '{p['title']}' projesi sürdürülemedi: {str(result)[:180]}")
        except Exception as exc:
            print(f"[Resume] {exc}")

    def _last_words(self) -> str:
        """FRIDAY's own last sentence in this conversation."""
        return next((line for line in reversed(self._session_log) if not line.startswith("User: ")), "")

    def _persist_turn(self, role, text):
        try:
            from core import sync_hub
            sync_hub.note_turn(role, text)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        try:
            from memory.continuity import record
            record(role, text)
        except Exception as exc:
            self.ui.write_log(f"SYS: Hafıza kaydı başarısız: {exc}")

    def _on_text_command(self, text: str):
        raw = str(text).strip()
        if not raw.startswith(("[", "/")) and self._hear_hold(raw):
            return
        if not str(text).startswith("["):
            try:                                   # typed here: this computer answers
                from core import sync_hub
                sync_hub.claim()
                self._yield_voice = False
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
        from memory.continuity import record, resume_text
        if not str(text).startswith("["):
            try:
                record("Kullanıcı", text)
            except Exception as exc:
                self.ui.write_log(f"SYS: Hafıza kaydı başarısız: {exc}")
        if text.strip().casefold() in ("/hafiza", "nerede kaldık", "nerede kaldik"):
            self.ui.show_content("Nerede kaldık", resume_text())
            return
        if not str(text).startswith("["):
            from core import activity as _activity
            _activity.record("chat", f"Yazdın: {str(text)[:80]}", "info")
        if is_close_command(text):
            self.ui.close_assistant()
            return
        if self._whatsapp_order(text):
            return
        if skydive.opens(text) or skydive.order(text) == "close":              # "Skydive aç" / "Skydive'ı kapat", written
            if skydive.on() != skydive.opens(text):
                self._sky_toggle()
            return
        if skydive.on() and not raw.startswith(("[", "/")):
            skydive.tell(raw)
            return
        if _debate_room() and not raw.startswith("["):              # written in the room with her name before it: she may answer
            self._room_turn, self._last_user_text = True, raw
        from plugins.github_develop import local_command_mode

        if is_sleep_command(text):
            if self._loop and self._loop.is_running():
                self._loop.call_soon_threadsafe(self._sleep_until_snap)
            else:
                self.ui.write_log("SYS: Uyku modu için FRIDAY’ın ses oturumu hazır olmalı.")
            return

        command, _, instruction = text.strip().partition(" ")
        if command.casefold() in ("/friday-gelistir", "/friday-yayinla"):
            mode = "self_release" if command.casefold().endswith("-yayinla") else "self_edit"
            result = self._plugin_registry.run(
                "github_develop", {"mode": mode, "instruction": instruction}, player=self.ui
            )
            self.ui.write_log(f"SYS: {result}")
            return
        mode = local_command_mode(text)
        if mode:
            result = self._plugin_registry.run("github_develop", {"mode": mode}, player=self.ui)
            self.ui.write_log(f"SYS: {result}")
            return
        if not self._loop or not self.session:
            # Reconnecting or offline: keep it and send it the moment the session is back.
            self._outbox.append(text)
            self.ui.write_log("SYS: Bağlantı yeniden kuruluyor — mesajını aldım, bağlanınca ileteceğim.")
            return
        # Typing to FRIDAY is as deliberate as saying its name: it wakes it. (The
        # sleep gate exists so overheard speech is never taken as a command — a
        # typed line cannot be overheard.)
        if not self._awake:
            self.wake(reason="yazılı komut")
        self._writer.clear()                             # what was spoken before is not what is asked now
        self._user_before, self._last_user_text, self._last_user_at = self._last_user_text, text, time.monotonic()
        provenance.user_said(text)
        if not str(text).startswith("["):
            if confirm_gate.hear(text):               # the answer to the question on screen
                return
            self._hear_correction(text)
            from core import references
            text += references.context(text)
        from core.blender_commands import scene_command
        scene = scene_command(text)
        if scene is not None:
            result = self._plugin_registry.run("blender_studio", scene, player=self.ui)
            self.ui.write_log(f"SYS: {result}")
            return
        asyncio.run_coroutine_threadsafe(self._owner_wrote(text), self._loop)

    async def _owner_wrote(self, text: str) -> None:
        """A whole turn of the user's, in writing."""
        await self.session.send_client_content(turns={"role": "user", "parts": [{"text": text}]}, turn_complete=True)

    # ── speaking ─────────────────────────────────────────────────────────────
    def _tail_active(self) -> bool:
        """Her last words may still be coming out of the speaker."""
        return time.monotonic() < self._tail_until

    def set_speaking(self, value: bool):
        """When she stops, what the speaker still holds and the room's echo are waited for. The microphone stays open meanwhile, only her own voice is left out of it, so an answer at
        once is heard."""
        with self._speaking_lock:
            self._is_speaking = value
        self._tail_until = 0.0 if value else time.monotonic() + self._out_latency + _TAIL_MARGIN
        if value or not self.ui.muted:
            self.ui.set_state("SPEAKING" if value else "LISTENING")

    def set_push_to_talk(self, enabled: bool) -> str:
        """Hold a key to talk, or not. Returns where the key is heard: "global", the window alone, or "off"."""
        from core.hotkey import PushToTalk
        self._ptt_enabled, self._ptt_held = bool(enabled), False
        if not enabled:
            key, self._ptt = self._ptt, None
            if key is not None:
                key.stop()
            return "off"
        self._ptt = self._ptt or PushToTalk(self._on_ptt)
        heard = self._ptt.start()
        self.ui.write_log(f"SYS: Konuşmak için basılı tut: {self._ptt.label}" + ("." if heard == "global" else " (yalnız bu pencere öndeyken)."))
        return heard

    def _sky_keys(self) -> None:
        """Skydive's two shortcuts, heard in every program: open or close, and talking or typing. Again whenever they are changed."""
        from core.hotkey import PushToTalk
        for old in (self._sky_key, self._sky_type):
            if old is not None:
                old.stop()
        self._sky_key = PushToTalk(lambda held: held and self._sky_toggle(), chord=skydive.shortcut().split("+"))
        self._sky_type = PushToTalk(lambda held: held and skydive.on() and skydive.current().show("typing", {}), chord=skydive.TYPE_KEY.split("+"))
        if self._sky_key.start() != "global":
            self._sky_key = self._sky_type = None            # the window's own shortcut carries it (gui/window.py)
        else:
            self._sky_type.start()

    def _sky_toggle(self, only_open: bool = False) -> None:
        """The shortcut or the dock button: Skydive on or off, from any thread."""
        def go():
            try:
                if only_open and skydive.on():
                    return
                from core import screenact
                ok, why = screenact.available()
                if not ok:
                    self.ui.write_log(f"SYS: Skydive açılamadı; fare ve klavye kullanılamıyor: {why}")
                    return
                from plugins import skydive as plug
                if plug.toggle(self.ui) and not self._awake:
                    self.wake(reason="Skydive")
            except Exception as exc:
                self.ui.write_log(f"SYS: Skydive açılamadı: {exc}")
        threading.Thread(target=go, daemon=True, name="skydive-toggle").start()

    _sky_turn = _sky_back = False
    _room_turn = False                           # what is being said began while the debate room was open
    _room_told = ""                              # and this much of it the room has been told

    _room_over = 0.0                             # when his last sentence in the room ended, by its sound
    _room_ear = False                            # that sentence is told from its recording; the line's turn need not tell it
    _room_lately: tuple = ("", 0.0)              # the rough words of what the room was told that way, and when

    def _room_rough(self, since: float) -> str:
        """What the line has written down of the sentence that ended last; "" when none of it has come since `since`."""
        if not self._room_turn or self._last_user_at <= since:
            return ""
        said, at = self._room_lately
        text = self._last_user_text
        return text.removeprefix(said).strip(" .,!?") if said and text != said and self._in_started < at else text

    def _room_sentence(self, room, now: float) -> None:
        """He has finished a sentence in the debate room. What the line wrote down of it is a rough guess: its recording is written down well
        (core/debate_live.py), and that is what the two are told. Runs beside the listening."""
        before, self._room_over = self._room_over, now
        clip = room.sentence_over(self._room_rough(before))
        if clip:
            self._room_ear = True
            self._keep_task(asyncio.create_task(self._tell_room_well(room, clip, before)))

    async def _tell_room_well(self, room, clip: bytes, before: float) -> None:
        try:
            text = await asyncio.wait_for(asyncio.to_thread(room.write_down, clip, self._room_rough(before)), 2.5)
        except Exception as exc:                     # noqa: BLE001 - late or refused: the rough words are still there
            print(f"[Tartışma] kayıt yazıya dökülemedi: {type(exc).__name__}")
            text = ""
        rough = self._room_rough(before)             # more of it may have come meanwhile
        text = my_words.fix(text) or rough
        if not text:
            self._room_ear = False                   # nothing yet: the turn's end tells it, as without a recording
            return
        if _debate_room() is not room or not self._awake or room.for_friday(rough):       # FRIDAY has heard her name and answers
            return
        if room.for_friday(text):                    # the rough words had lost her name, so she kept silent
            self.ui.debate("hear", {"text": text})
            return
        self._room_lately = (self._last_user_text if rough else "", time.monotonic())
        await self._give_room(text)

    def _late_words(self) -> bool:
        """What the line writes down now belongs to a sentence that is over: nobody is speaking."""
        return not core_pace.mine().open and time.monotonic() - self._room_over < 3.0

    def _told_by_ear(self, room, text: str) -> bool:
        """This turn of the line is a sentence the room has been told, or is being told, from its recording."""
        ear, self._room_ear = self._room_ear and time.monotonic() - self._room_over < 12.0, False
        if room is None or room.for_friday(text):
            return False
        said, at = self._room_lately
        late = at >= self._room_over and 0 <= self._in_started - self._room_over < 2.0 and self._late_words()
        return ear or late or (time.monotonic() - at < 8.0 and len(text) > 2 and text in said)

    def _for_the_room(self) -> bool:
        """The debate room is open and what is said is not for FRIDAY: she neither answers nor acts (core/debate.py)."""
        room = _debate_room()
        return room is not None and not (self._room_turn and room.for_friday(self._last_user_text))

    async def _tell_room(self, text: str) -> str:
        """The sentence goes to JARVIS and ULTRON. Returns it, or "" when it was not for them."""
        room = _debate_room()
        if room is None or not text or room.for_friday(text):
            return ""
        self._room_told = await self._give_room(text)
        return self._room_told

    async def _give_room(self, text: str) -> str:
        if is_close_command(text) or is_sleep_command(text):
            self.ui.debate("close")
            return ""
        self.ui.write_log(f"You: {text}")
        if not await asyncio.to_thread(self._hear_hold, text):
            self.ui.debate("hear", {"text": text})
        return text

    def _sky_opened(self) -> None:
        """Skydive listens and does; from here to its end she says nothing, the sentence she is in included."""
        if self._is_speaking or (self.audio_in_queue is not None and not self.audio_in_queue.empty()):
            self.interrupt()

    def _sky_closed(self) -> None:
        """Skydive is shut: the conversation is back. Said once the turn that shut it is over, so that nothing is said twice."""
        self._sky_back = self._awake
        if not self._sky_turn:
            self._sky_talk_again()

    def _sky_leave(self) -> None:
        """Shut because she sleeps or the program ends: nothing to announce."""
        self._sky_turn = True
        skydive.stop()
        self._sky_turn = self._sky_back = False

    def _sky_talk_again(self) -> None:
        if self._sky_back and not skydive.on():
            self._sky_back = False
            self.plugin_say("[SKYDIVE] Skydive kapandı, sohbet yeniden açık. Skydive açıkken söylenenlerin hepsiyle Skydive ilgilendi: onlara cevap verme, "
                            "onları yapma. Şimdi yalnız çok kısa bir cümleyle yeniden sohbette olduğunu söyle.")

    def _on_ptt(self, held: bool) -> None:
        """The talk key goes down or up, on the thread that hears the keys. Going down also wakes her; going up does not put her to sleep."""
        self._ptt_held = held
        if held and not self._awake:
            self.wake(reason="konuşma tuşu")
        self.ui.set_state("LISTENING" if held or self._awake else "SLEEPING")

    def interrupt(self) -> None:
        """Quiet, now: what is waiting to be said is thrown away, and she listens."""
        self._playback_epoch = getattr(self, "_playback_epoch", 0) + 1
        self._interrupted, self._play_cursor = True, 0.0
        if (waiting := self.audio_in_queue) is not None:
            with contextlib.suppress(asyncio.QueueEmpty):
                while True:
                    waiting.get_nowait()
        self.set_speaking(False)
        self._visemes.reset()                        # these words are not said any more
        if callable(clear := getattr(self.ui, "clear_voice_animation", None)):
            clear(self._playback_epoch)
        if self._turn_done_event:
            self._turn_done_event.clear()
        self.ui.write_log("SYS: Sustum, dinliyorum.")

    def _build_config(self) -> types.LiveConnectConfig:
        """Everything the server is told when the line is opened (core/live_prompt.py)."""
        from memory.config_manager import load_api_keys
        try:
            user = str(load_api_keys().get("user_name") or "").strip()
        except Exception as exc:                     # noqa: BLE001
            print(f"[FRIDAY] ayarlar okunamadı: {exc}")
            user = ""
        tools = self._all_tools()
        told = live_prompt.written(self._asst_name, user, tools, vigil=getattr(self, "_vigil", None), say=self.ui.write_log)
        return live_prompt.line(LIVE_MODEL, told, tools, self._resume_handle, by_herself=self._enhanced_live, fine=self._tuned_live)

    # ── tools of the conversation itself (core/live_tools.py) ────────────────
    async def _look(self, args: dict) -> str:
        """One picture. It is sent right behind this answer (_flush_pending_vision), so she speaks once and with the picture before her."""
        now, where = time.monotonic(), "camera" if str(args.get("angle") or "").strip().lower() == "camera" else "screen"
        if self._vision_busy or now - self._vision_last_time < _LOOK_AGAIN:
            return "NOT EXECUTED: the last picture is still being answered. Answer from that one and do not call this again."
        self._vision_busy, self._vision_last_time = True, now
        try:
            picture, kind = await asyncio.to_thread(_capture_camera if where == "camera" else _capture_screen)
        except Exception:
            self._vision_busy, self._vision_last_time = False, float("-inf")          # no picture came: the next request may try again
            raise
        if where == "camera":
            self.ui.start_camera_stream()
            self._vision_cam_active = True
        self._pending_vision = (picture, kind, args.get("text") or "What do you see?", where)
        return f"[VISION_ACTIVE] The {where} picture comes right behind this result. Say nothing until you have it, then answer once, from what is really in it."

    async def _take_back(self, args: dict) -> str:
        what = str(args.get("action") or "undo").strip().lower()
        if what not in ("undo", "list"):
            return f"NOT EXECUTED: '{what}' is not one of undo, list."
        if what == "list":
            changes = undo_stack.history()
            return "Can be taken back, the latest first:\n" + "\n".join(f"{n}. {change}" for n, change in enumerate(changes, 1)) if changes else "Nothing that could be taken back."
        try:
            count = max(1, int(args.get("count") or 1))
        except (TypeError, ValueError):
            count = 1
        return await asyncio.to_thread(undo_stack.undo_many, count)

    async def _follow_subject(self, args: dict) -> str:
        what, subject = (str(args.get(name) or "").strip() for name in ("action", "topic"))
        if what.lower() == "list":
            followed = await asyncio.to_thread(list_monitors)
            return "Followed: " + ", ".join(followed) if followed else "No topics are followed."
        work = {"add": add_monitor, "remove": remove_monitor}.get(what.lower())
        return await asyncio.to_thread(work, subject) if work and subject else "NOT EXECUTED: action must be add, remove or list, and add and remove need a topic."

    async def _own_tool(self, name: str, args: dict) -> str | None:
        """One of her own tools; None when the name is not one of them."""
        if name == "recall_memory":
            return await asyncio.to_thread(search_memory, args.get("query", ""), limit=8)
        if name == "system_status":
            from core.hardware_privacy import system_status_result
            return system_status_result(await asyncio.to_thread(get_system_status), self.ui)
        if name == "close_camera":
            self.ui.stop_camera_stream()
            return "The camera is closed."
        work = {"screen_process": self._look, "undo": self._take_back, "manage_monitor": self._follow_subject}.get(name)
        return await work(args) if work else None

    def _hud_card(self, tool: str, args: dict, phase: str, result, card_id: str) -> None:
        """Show what a tool is doing as a HUD card. Never lets the screen cost a tool call."""
        try:
            from core import hud_cards
            card = hud_cards.card_for(tool, args, phase, str(result or ""), card_id)
            if card:
                self._show_hud_everywhere(card)
        except Exception as exc:
            print(f"[HUD] card skipped: {exc}")

    def _bring_to_front(self, tool: str, args: dict, result) -> None:
        """What a tool opened comes to the front — never left behind FRIDAY's
        window — and a "page opened" HUD card unfolds over it (core/front.py)."""
        try:
            from core import front
            if not front.target_for(tool, args, result):
                return
        except Exception:
            return

        def work():
            try:
                card = front.present(tool, args, result)
                if card and callable(getattr(self.ui, "agent_overlay", None)):
                    self.ui.agent_overlay("card", {"card": card})
            except Exception as exc:
                print(f"[Front] {exc}")
        threading.Thread(target=work, daemon=True, name=f"front-{tool}").start()

    def _show_hud_everywhere(self, card: dict) -> None:
        if callable(getattr(self.ui, "show_hud", None)):
            self.ui.show_hud(card)

    async def _execute_tool(self, fc) -> types.FunctionResponse:
        """Run a tool and record what happened in the Control Centre's live
        activity log — the real outcome, read from the tool's own result."""
        from core import activity
        if dictation.on() and fc.name not in ("dictation", "meeting_notes"):        # a dictated sentence is not an order, whatever it sounds like
            return types.FunctionResponse(id=getattr(fc, "id", None), name=fc.name, response={
                "result": "NOT EXECUTED: the user is dictating a text; this was a sentence to write down, not a request. Say only '.'."})
        if (skydive.on() or getattr(self, "_sky_turn", False)) and not (fc.name == "skydive" and str((fc.args or {}).get("action") or "") in ("stop", "status")):
            return types.FunctionResponse(id=getattr(fc, "id", None), name=fc.name, response={
                "result": "NOT EXECUTED: Skydive is open and is doing what the user says by itself. Say only '.'."})
        if _debate_room() and fc.name != "debate_room" and self._for_the_room():
            return types.FunctionResponse(id=getattr(fc, "id", None), name=fc.name, response={
                "result": "NOT EXECUTED: the debate room is open and hears the user by itself; this was said to JARVIS and ULTRON. Say only '.'."})
        if fc.name == "quiet_mode" and time.monotonic() - self._last_user_at < 15 and is_sleep_command(self._last_user_text):
            self._sleep_until_snap()                            # "uyu" was taken for a meeting, and no snap woke her from that
            return types.FunctionResponse(id=getattr(fc, "id", None), name=fc.name, response={"result": "Asleep already, as the user said. Say only '.'."})
        if time.monotonic() - self._last_user_at < 5:           # said in this very sentence: before the turn is over
            await asyncio.to_thread(self._hear_hold, self._last_user_text)
        args = self._cleaned_args(fc.name, fc.args)      # what the tool gets is also what is held, shown, checked afterwards and remembered
        held = hold.refuse(fc.name, args)
        if held:
            return types.FunctionResponse(id=getattr(fc, "id", None), name=fc.name, response={"result": held})
        card_id = f"{fc.name}:{getattr(fc, 'id', None) or time.monotonic()}"
        self._hud_card(fc.name, args, "start", "", card_id)
        try:
            resp = await self._execute_tool_inner(fc)
        except BaseException as exc:
            if not isinstance(exc, asyncio.CancelledError):
                activity.record_tool(fc.name, args, error=exc)
                self._hud_card(fc.name, args, "end", f"error: {exc}", card_id)
            raise
        try:
            result = (getattr(resp, "response", None) or {}).get("result", "")
        except Exception:
            result = ""
        if provenance.marked(result) is not result:            # an order hidden in a file's name, a title
            result = resp.response["result"] = provenance.marked(result)
        provenance.saw(result)                 # a page or mail it brought back is not the user speaking
        activity.record_tool(fc.name, args, result=result)
        self._hud_card(fc.name, args, "end", result, card_id)
        self._bring_to_front(fc.name, args, result)
        if not str(result).startswith("NOT EXECUTED"):
            try:                               # look at the result before "bitti"; remember what "öbürü" may mean
                from core import intent, references, verify
                references.note(fc.name, args, result)
                if not intent.is_read_only(fc.name, args):
                    self._last_tool = (fc.name, time.monotonic())
                seen = await asyncio.to_thread(verify.after, fc.name, args, result)
                if seen:
                    result = resp.response["result"] = f"{result}\n{seen}"
                    if "FAILED" in seen:
                        self.ui.write_log(f"SYS: Kendi kontrolüm — {fc.name}: istenen sonuç oluşmadı.")
                unread = self._not_used(fc.name, args)
                if unread and isinstance(result, str):
                    result = resp.response["result"] = result + unread
            except Exception as exc:
                print(f"[SelfCheck] {exc}")
        try:                                   # learning from its own mistakes, with every tool
            from core import tool_lessons
            state = activity.status_of(result)
            ok_now = state == "ok" and not str(result).startswith(("NOT EXECUTED", "STILL RUNNING"))
            asked_back = state == "warn" and not str(result).startswith("status=")      # "Hangi gün?", "… bulamadım": nothing was called wrongly
            learned = None
            if not asked_back:
                learned = tool_lessons.record(fc.name, args, ok_now, str(result))
            if learned:
                print(f"[Lessons] learned: {learned['tool']} {learned['bad']} → {learned['good']}")
            elif not ok_now and not asked_back and not str(result).startswith(("NOT EXECUTED", "STILL RUNNING")):
                cure = tool_lessons.hint(fc.name, args)
                if cure:
                    resp.response["result"] = f"{result}\n{cure}"
        except Exception as exc:
            print(f"[Lessons] {exc}")
        try:                                   # a tool failed for a missing library FRIDAY may install itself
            from core import installer
            pkg = installer.missing_package(result)
            if pkg and fc.name != "install_package":
                resp.response["result"] = (f"{result}\n[MISSING_PACKAGE] {pkg}: tell the user in one sentence that "
                                           f"this needs '{pkg}', and offer to install it. Only if they agree, call "
                                           f"install_package(package='{pkg}'), then retry their request.")
        except Exception as exc:
            print(f"[Installer] {exc}")
        try:                                   # what the user asks for, when — habits come from this
            asked = time.monotonic() - self._last_user_at < 90
            rs = str(result or "")
            if asked and activity.status_of(result) == "ok" and not rs.startswith(("NOT EXECUTED", "STILL RUNNING")) \
                    and "status=ask" not in rs[:40]:
                from core import habits
                habits.record(fc.name, args)
        except Exception as exc:
            print(f"[Habits] {exc}")
        return resp

    def _whatsapp_order(self, text: str) -> bool:
        """"WhatsApp'ı takip et" is carried out here, whatever the model made of it: it once answered "zaten
        takipte" without calling the tool. Skipped when the model did call it for these words."""
        action = whatsapp_command(text)
        if not action:
            return self._other_message_order(text) or self._whatsapp_call_order(text)
        from plugins import whatsapp
        if whatsapp.called_lately(action):
            return True
        self.ui.write_log({"watch_on": "SYS: WhatsApp takibi açılıyor…", "watch_off": "SYS: WhatsApp takibi kapatılıyor…",
                           "sync_contacts": "SYS: WhatsApp rehberi okunuyor…"}[action])

        def go():
            result = self._plugin_registry.run("whatsapp", {"action": action}, player=self.ui)
            if not result.startswith("status=started"):
                self.ui.write_log(f"SYS: {result[:200]}")
        threading.Thread(target=go, daemon=True, name="whatsapp-order").start()
        return True

    def _other_message_order(self, text: str) -> bool:
        platform, action = other_message_command(text)
        if not action:
            return False
        from plugins import message_assistant as tool
        if not tool.called_lately(action):
            def go():
                result = self._plugin_registry.run("message_assistant", {"platform": platform, "action": action}, player=self.ui)
                if not result.startswith("status=started"):
                    self.ui.write_log(f"SYS: {result[:400]}")
            threading.Thread(target=go, daemon=True, name="message-order").start()
        return True

    def _whatsapp_call_order(self, text: str) -> bool:
        action = whatsapp_call_command(text)
        if not action:
            return False
        from core import whatsapp_call
        from plugins import whatsapp_call as tool
        desk = whatsapp_call.get(self.ui)
        if action == "join" and desk.ringing:
            action = "answer"
        if (action == "answer" and not desk.ringing) or (action in ("take", "hangup") and desk.talk is None):
            return False                              # no WhatsApp call: the words mean something else
        if not tool.called_lately(action):
            def go():
                result = self._plugin_registry.run("whatsapp_call", {"action": action}, player=self.ui)
                if not result.startswith(("status=started", "[CONFIRMATION_PENDING]")):
                    self.ui.write_log(f"SYS: {result[:200]}")
            threading.Thread(target=go, daemon=True, name="whatsapp-call-order").start()
        return True

    _last_user_text = ""
    _user_before = ""                          # what the user said the time before
    _unanswered = ("", 0.0)              # the user's words of a turn that ended without any answer, and when
    _last_user_at = float("-inf")        # never yet
    _last_tool = ("", 0.0)          # the last tool that changed something, and when: what a correction is about
    _in_started = 0.0               # when the sentence being heard began
    _duck_until = 0.0               # someone may be cutting in: FRIDAY speaks softly until this is clear

    def _hear_correction(self, text: str) -> None:
        """The user corrected something: the second time it becomes a rule (core/corrections.py)."""
        from core import corrections
        if not corrections.is_correction(text):
            return
        name, at = self._last_tool
        tool = name if time.monotonic() - at < corrections.ABOUT else ""

        def work():
            try:
                rule = corrections.heard(text, tool)
                if rule:
                    self.ui.write_log(f"SYS: Öğrendim (iki kez düzelttin): {rule['rule']}")
                    self.plugin_say(corrections.instruction(rule))
            except Exception as exc:
                print(f"[Corrections] {exc}")
        threading.Thread(target=work, daemon=True, name="corrections").start()

    _CONTINUE = ("If the user's request had more steps after this one (e.g. 'then render it', 'then send it to my "
                 "phone'), go on with the next step now, after reporting this one; otherwise just report.")
    _goaway_pending = False

    def _user_away(self) -> bool:
        """Nobody would hear FRIDAY now: asleep, or no voice and no hand on the computer for a while."""
        try:
            from core import away
            return away.is_away(bool(getattr(self, "_awake", True)),
                                time.monotonic() - (getattr(self, "_last_user_speech", 0.0) or 0.0),
                                away.input_idle_seconds())
        except Exception:
            return False

    _AWAY_KINDS = (("[TOOL_LATE_RESULT]", "result", ""), ("[UPDATE_AVAILABLE]", "update", "update"),
                   ("[REMINDER", "reminder", ""), ("[HEADS_UP]", "heads_up", ""), ("[DEADLINE_NOTE]", "deadline", "deadline"), ("[YEARLY_NOTE]", "deadline", "yearly"),
                   ("[PAGE_CHANGED]", "page", ""), ("[MONITOR_ALERT]", "news", ""), ("[MEETING_NOTES]", "result", ""), ("[HABIT_SUGGESTION]", "habit", "habit"), ("[CARE_NOTE]", "care", ""))

    # Kinds that are only true in the moment: when they cannot be said now they are dropped,
    # not kept — "three hours without a break" told after the break is just wrong.
    _AWAY_DROP = ("care",)

    def _sleep_after_reply(self, reason: str = "sessiz mod") -> None:
        """Go to sleep for a meeting once the confirmation now being spoken has been heard."""
        def go():
            from core import quiet
            if quiet.state().get("listen") is not False:       # taken back meanwhile: it was "uyu", or the user spoke again
                return
            self._quiet_slept = True
            self.sleep(reason=reason)
        self._after_reply(go)

    def _after_reply(self, then) -> None:
        """Do this once what is being spoken now has been heard (asleep, audio is dropped)."""
        def go():
            time.sleep(1.5)
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                busy = self._is_speaking or (self.audio_in_queue is not None and not self.audio_in_queue.empty())
                if not busy:
                    break
                time.sleep(0.3)
            time.sleep(0.8)
            then()
        threading.Thread(target=go, daemon=True, name="quiet-sleep").start()

    def _quiet(self) -> bool:
        """Quiet mode (core/quiet.py): the user asked FRIDAY to volunteer nothing for now."""
        try:
            from core import quiet
            return skydive.on() or bool(_debate_room()) or quiet.is_on()
        except Exception:
            return False

    def _hold_for_later(self, instruction: str) -> bool:
        """When the user is away, or asked for quiet, keep what FRIDAY meant to say for later
        (core/away.py, core/quiet.py)."""
        kind, key = "note", ""
        for tag, k, kk in self._AWAY_KINDS:
            if instruction.lstrip().startswith(tag):
                kind, key = k, kk
                break
        try:
            from core import quiet
            hushed = quiet.holds(kind)
        except Exception:
            hushed = False
        if skydive.on():                                  # not a word while Skydive is open: told when it is shut
            hushed = True
            if kind == "reminder":
                skydive.note("Bir hatırlatman var; Skydive'ı kapatınca söyleyeceğim.")
        elif _debate_room():                              # nor into a debate
            hushed = True
            if kind == "reminder":
                self.ui.debate("note", {"text": "FRIDAY: Bir hatırlatman var; odayı kapatınca söyleyeceğim."})
        if not hushed and not self._user_away():
            return False
        if kind in self._AWAY_DROP:
            return True
        try:
            from core import away
            away.add(instruction, kind=kind, key=key)
        except Exception as exc:
            print(f"[Away] {exc}")
            return False
        self._push_if_gone(instruction, kind)
        self.ui.write_log("SYS: Sessiz mod — bir bilgi sonraya saklandı." if hushed else
                          "SYS: Sen yokken gelen bir bilgi saklandı; döndüğünde söyleyeceğim.")
        return True

    def _push_if_gone(self, text: str, kind: str) -> None:
        """Away from the desk and a job finished / an alarm went off: a word to their phone too."""
        try:
            from core import away
            if not away.should_push(kind, away.input_idle_seconds()):
                return
            note = away.phone_note(text, kind)
            if note and away.push_to_phones(*note):
                self.ui.write_log(f"SYS: Telefonunuza bildirildi — {note[0]}")
        except Exception as exc:
            print(f"[Away] push: {exc}")

    async def _watch_away(self) -> None:
        """When the user is back, tell them in one welcome what came up while they were away."""
        from core import away
        from core import heartbeat
        await asyncio.sleep(5)
        while True:
            await asyncio.sleep(3)
            heartbeat.beat("away")
            try:
                from core import quiet as _quiet_mod
                note = _quiet_mod.chip_note()
                if note != getattr(self, "_chip_note", ""):
                    self._chip_note = note
                    if hasattr(self.ui, "set_mode_note"):
                        self.ui.set_mode_note(note)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            try:
                now = time.monotonic()
                quiet = now - (self._last_user_speech or 0.0)
                idle = away.input_idle_seconds()
                if self._quiet():
                    self._quiet_was_on = True          # nothing is told until quiet ends
                    continue
                if getattr(self, "_quiet_slept", False):
                    self._quiet_slept = False          # the meeting is over: listen again by itself
                    if not self._awake:
                        self.wake(reason="sessiz mod bitti")
                        self._last_user_speech = time.monotonic() - 3   # let the held report go out
                if self._quiet_was_on and not away.is_away(self._awake, quiet, idle):
                    if not away.pending():
                        self._quiet_was_on = False
                    elif self.session and await self._tell_held_after_quiet(quiet, idle):
                        self._quiet_was_on = False
                    continue
                if away.is_away(self._awake, quiet, idle):
                    # kept on self: a reconnect while the user is out must not forget they left
                    if self._away_since is None:
                        self._away_since = now
                    self._away_asleep = self._away_asleep or not self._awake
                    continue
                if self._away_since is None or not self.session:
                    continue
                with self._speaking_lock:
                    speaking = self._is_speaking or (self.audio_in_queue is not None
                                                     and not self.audio_in_queue.empty())
                try:
                    from core import jobs
                    busy = bool(jobs.current())
                except Exception:
                    busy = False
                if not away.ready_to_tell(self._awake, speaking, busy, quiet, idle):
                    if quiet < 6 and not away.pending():
                        # they started talking at once: their words come first, no bare greeting after
                        self._away_since = None
                        self._away_asleep = False
                    continue
                gone = now - self._away_since
                woke_by_command = self._away_asleep
                self._away_since, self._away_asleep = None, False
                from datetime import datetime
                wall = datetime.now()
                brief = self._morning_briefing_options()
                if brief is not None and away.morning_due(wall.date().isoformat(), wall.hour, gone,
                                                          woke_by_command, True):
                    items = away.take()
                    extra = " ".join(x for x in (str(brief.get("extra") or ""), away.overnight_extra(items)) if x)
                    self.ui.write_log("SYS: Günaydın — sabah brifingi.")
                    self._keep_task(asyncio.create_task(self._send_startup_briefing({**brief, "extra": extra})))
                    continue
                items = away.take()
                if items:
                    self.ui.write_log(f"SYS: Sen yokken {len(items)} gelişme oldu — özetliyorum.")
                    text = away.welcome_instruction(items, gone)
                elif away.should_welcome(gone, woke_by_command):
                    self.ui.write_log("SYS: Tekrar hoş geldin, patron.")
                    text = away.greeting_instruction(gone, datetime.now().hour)
                else:
                    continue
                self._say_queue.append((time.monotonic(), text))
            except Exception as exc:
                print(f"[Away] {exc}")

    def _morning_briefing_options(self) -> dict | None:
        """The opening briefing's options when it is switched on, else None."""
        try:
            r = self._routines.find_builtin("briefing") if self._routines else None
            if r is not None:
                return dict(r.get("options") or {}) if r.get("enabled") else None
            from memory.config_manager import get_brief_enabled
            return {} if get_brief_enabled() else None
        except Exception:
            return None

    async def _tell_held_after_quiet(self, quiet: float, idle) -> bool:
        """Quiet is over: what was held back, in one short report. True once it was sent."""
        from core import away, quiet as quiet_mode
        with self._speaking_lock:
            speaking = self._is_speaking or (self.audio_in_queue is not None and not self.audio_in_queue.empty())
        try:
            from core import jobs
            busy = bool(jobs.current())
        except Exception:
            busy = False
        if not away.ready_to_tell(self._awake, speaking, busy, quiet, idle):
            return False
        items = away.take()
        if items:
            self.ui.write_log(f"SYS: Sessiz mod bitti — bu arada {len(items)} gelişme oldu.")
            self._say_queue.append((time.monotonic(), quiet_mode.ended_instruction(items, away.describe)))
        return True

    def _start_watchers(self) -> None:
        """The loops that look after the user and the computer, not after the voice line: they start with the first conversation and go on
        while the line is down. They used to end with every dropped connection, so a delayed light, a watched page or a USB drive waited for
        the internet, and the audit of 25.12.2026 found three of them "stopped" while the line was being made again."""
        running = self.__dict__.setdefault("_watchers", {})
        for watcher in (self._watch_away, self._drain_say, self._watch_vigil, self._watch_sentinel):
            name = watcher.__name__
            if name not in running or running[name].done():
                running[name] = self._keep_task(asyncio.create_task(self._kept_going(watcher)))

    async def _kept_going(self, watcher) -> None:
        """A loop that breaks is written down and started again, later each time (1 … 10 min)."""
        pause = 30.0
        while True:
            began = time.monotonic()
            await self._guarded(watcher)
            pause = 30.0 if time.monotonic() - began > 600 else min(600.0, pause * 2)
            await asyncio.sleep(pause)

    async def _guarded(self, watcher) -> None:
        """A side watcher that fails stops alone; it never takes the voice session down with it
        (an exception in a TaskGroup task cancels every other task in the group)."""
        try:
            await watcher()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[Watcher] {getattr(watcher, '__name__', watcher)} stopped: {exc}")
            try:
                from core import heartbeat
                heartbeat.stopped(str(getattr(watcher, "__name__", watcher)).replace("_watch_", "").replace("_drain_say", "say_queue"),
                                  repr(exc))
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            try:
                from core import logbook
                logbook.write(f"watcher {getattr(watcher, '__name__', watcher)} stopped: {exc!r}")
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)

    async def _run_home_timers(self) -> None:
        """Delayed smart-home commands whose time has come ('yarım saat sonra ışıkları kapat')."""
        try:
            from plugins import smart_home
            done = await asyncio.to_thread(smart_home.run_due_timers)
        except Exception as exc:
            print(f"[SmartHome] timers: {exc}")
            return
        for line in done:
            self.ui.write_log("SYS: Akıllı ev (zamanlı) — " + line)

    def _heads_up_once(self) -> None:
        """A quarter of an hour before an appointment-like reminder: one heads-up (core/heads_up.py)."""
        try:
            from core import heads_up, sync_hub
            told = getattr(self, "_heads_up_told", None)
            if told is None:
                told = self._heads_up_told = set()
            local = heads_up.from_routines(self._routines.list()) if self._routines else []
            pool = heads_up.merge(list(sync_hub._state.get("reminders") or []), local)
            for r in heads_up.due_soon(pool, told):
                told.add(r.get("id"))
                self.ui.write_log(f"SYS: Yaklaşan — {r.get('text', '')}")
                self.plugin_say(heads_up.instruction(r))
        except Exception as exc:
            print(f"[HeadsUp] {exc}")
        try:
            self._deadline_once()
        except Exception as exc:
            print(f"[Deadlines] {exc}")
        try:
            self._yearly_once()
        except Exception as exc:
            print(f"[Yearly] {exc}")

    def _deadline_once(self) -> None:
        """A hand-in seven, three, one day away or today (core/deadlines.py): one sentence each time, while the user is here."""
        from datetime import datetime

        from core import deadlines
        from memory import memory_manager as mm
        now = datetime.now()
        if time.monotonic() - getattr(self, "_deadline_said", float("-inf")) < 3600:      # two hand-ins are not two remarks in a row
            return
        if not 8 <= now.hour < 23:
            return
        from core import away
        gone = self._user_away() and away.should_push("deadline", away.input_idle_seconds())      # nobody at the desk: the phone, even with its page closed
        if not gone and (not self.session or self._user_away() or not self._is_idle_for_note()):
            return
        memory = mm.load_memory()
        told = deadlines.told(memory)                 # shared: what the phone said is not said again here
        hit = deadlines.warning(memory, now, told)
        if hit is None:
            return
        key, name, day = hit
        if gone and not away.push_to_phones("FRIDAY — teslim", f"{name}: {deadlines.say_day(day)}, {deadlines.left(day, now.date())}."):
            return                                    # no phone took it: said when the user is back
        self._deadline_said = time.monotonic()
        today = now.date().isoformat()
        for old in [k for k in told if k.rsplit("|", 1)[-1] < today]:
            mm.forget(deadlines.SAID + old, "notes")
        mm.remember(deadlines.SAID + key, str((day - now.date()).days), "notes")
        self.ui.write_log(f"SYS: Teslim — {name}: {deadlines.left(day, now.date())}")
        if not gone:
            self.plugin_say(deadlines.instruction(name, day, now.date()))

    def _yearly_once(self) -> None:
        """A birthday or another day of every year, a week before, the day before and on the day (core/yearly.py)."""
        from datetime import datetime

        from core import yearly
        from memory import memory_manager as mm
        now = datetime.now()
        if time.monotonic() - getattr(self, "_deadline_said", float("-inf")) < 3600 or not 8 <= now.hour < 23:      # not right after a hand-in was spoken of
            return
        if not self.session or self._user_away() or not self._is_idle_for_note():
            return
        memory = mm.load_memory()
        told = yearly.told(memory)
        hit = yearly.warning(memory, now, told)
        if hit is None:
            return
        key, name, day, nth = hit
        self._deadline_said, today = time.monotonic(), now.date()
        for old in [k for k in told if k.rsplit("|", 1)[-1] < today.isoformat()]:
            mm.forget(yearly.SAID + old, "notes")
        mm.remember(yearly.SAID + key, str((day - today).days), "notes")
        self.ui.write_log(f"SYS: Önemli gün — {name}: {yearly.left(day, today)}")
        self.plugin_say(yearly.instruction(name, day, nth, today))

    def _timer_done(self, instruction: str, name: str) -> None:
        """A countdown ran out (core/timers.py). It was asked for: said at once, whether or not anybody is at the keyboard, and sent to the phone when not."""
        self.ui.write_log(f"SYS: Süre doldu — {name}")
        if self._user_away():
            from core import away
            threading.Thread(target=away.push_to_phones, args=("FRIDAY — süre doldu", name), daemon=True, name="friday-timer-push").start()
        if self.session and getattr(self, "_loop", None):
            self._say_queue.append((time.monotonic(), instruction))
        else:
            self._outbox.append(instruction)

    async def _watch_home_once(self) -> None:
        """Home Assistant sensors (core/home_watch.py): doors/windows said as they change; smoke, gas,
        leaks are alarms — said even in quiet mode, ahead of anything else, and sent to the phone."""
        from core import home_watch
        try:
            from plugins import smart_home
            if not (smart_home._cfg().get("url") and smart_home._cfg().get("token")):
                return
            states = await asyncio.to_thread(smart_home._states)
        except Exception:
            return                                  # not connected or unreachable: nothing to watch now
        if getattr(self, "_home_watch", None) is None:
            self._home_watch = home_watch.HomeWatch()
        notes = self._home_watch.tick(states)
        if not notes:
            return
        leaving = [t.replace(" left home.", "") for sev, t in notes if sev == "leave"]
        if leaving:
            rain = None
            try:
                from core import open_data
                conf = await asyncio.to_thread(smart_home._request, "GET", "/api/config")
                if conf and conf.get("latitude") is not None:
                    rain = await asyncio.to_thread(open_data.rain_soon, conf["latitude"], conf["longitude"])
            except Exception:
                rain = None
            msg = home_watch.leaving_note(leaving, home_watch.lights_left_on(states), rain)
            if msg:
                try:
                    from core import away
                    away.push_to_phones(*msg)
                    self.ui.write_log("SYS: " + msg[1])
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
            notes = [n for n in notes if n[0] != "leave"]
            if not notes:
                return
        text = home_watch.instruction(notes)
        self.ui.write_log("SYS: Ev — " + " ".join(t for _, t in notes))
        if text.startswith("[WELCOME_HOME]") and not self._quiet():
            # They just walked in: the desk being idle says nothing about the room. Greet now,
            # with whatever waited for them folded in, instead of holding the greeting.
            try:
                from core import away
                items = away.take()
                if items:
                    text += "\nAlso, briefly, what came up while they were out:\n" + away.describe(items)
                self._away_since, self._away_asleep = None, False
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            if not self._awake:
                self.wake(reason="eve geliş")
            self._say_queue.append((time.monotonic(), text))
            return
        if any(sev == "alarm" for sev, _ in notes):
            try:
                from core import away
                away.push_to_phones("FRIDAY — EV ALARMI", " ".join(t for sev, t in notes if sev == "alarm"))
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            if not self._awake:
                self.wake(reason="ev alarmı")       # asleep, its voice would be thrown away
            if self.session:
                self._say_queue.appendleft((time.monotonic() - self._SAY_MAX_WAIT, text))   # now, not later
            else:
                self._outbox.insert(0, text)
            return
        self.plugin_say(text)

    async def _watch_sentinel(self) -> None:
        """Ambient awareness (core/sentinel.py): a USB drive, the charger, the internet back, a download
        finished — one sentence each, as it happens."""
        from core import sentinel
        if getattr(self, "_sentinel", None) is None:          # one view for the whole run, across reconnects
            self._sentinel = await asyncio.to_thread(sentinel.Sentinel)
            self._sentinel_notes = []
        from core import heartbeat
        from core import timers
        timers.bind(self._timer_done)
        await asyncio.sleep(15)
        while True:
            heartbeat.beat("sentinel")
            try:
                self._sentinel_notes += await asyncio.to_thread(self._sentinel.tick)
                await self._watch_home_once()
                await self._run_home_timers()
                self._heads_up_once()
                from core import page_watch
                page_watch.start(self.plugin_say)            # pages the user asked to watch; does nothing until one is due
                from core import folder_backup
                folder_backup.start(self.plugin_say)         # folders kept every day; speaks only when one could not be
                talking = time.monotonic() - (self._last_user_speech or 0.0) < 5 or self._is_speaking
                if self._sentinel_notes and not talking:
                    notes, self._sentinel_notes = self._sentinel_notes[-4:], []
                    self.ui.write_log("SYS: " + " ".join(notes))
                    self.plugin_say(sentinel.instruction(notes))
            except Exception as exc:
                print(f"[Sentinel] {exc}")
            await asyncio.sleep(15)

    async def _watch_vigil(self) -> None:
        """FRIDAY keeping watch: once, dryly, after hours without a break or deep into the night
        (core/vigil.py). Grounded in measured activity; off when the user says so."""
        from datetime import datetime
        from core import away, vigil
        watch = getattr(self, "_vigil", None) or vigil.Vigil()   # survives reconnects: the stretch goes on
        self._vigil = watch
        from core import heartbeat
        await asyncio.sleep(60)
        while True:
            heartbeat.beat("vigil")
            try:
                now = time.monotonic()
                note = await asyncio.to_thread(
                    watch.due, now, datetime.now(), away.input_idle_seconds(),
                    now - (self._last_user_speech or 0.0))
                if note and self.session and self._is_idle_for_note():
                    watch.mark(note, now, datetime.now())
                    self.ui.write_log(f"SYS: Bakım notu — {note['minutes']} dakikadır aralıksız çalışıyorsun.")
                    self.plugin_say(vigil.instruction(note))
            except Exception as exc:
                print(f"[Vigil] {exc}")
            await asyncio.sleep(60)

    def _is_idle_for_note(self) -> bool:
        """Like _is_idle, but the user may be typing: only speech and FRIDAY's own work must be quiet."""
        try:
            from core import jobs
            busy = bool(jobs.current())
        except Exception:
            busy = False
        quiet = time.monotonic() - (getattr(self, "_last_user_speech", 0.0) or 0.0) > 60
        return (self._awake and not self._is_speaking and quiet and not busy and not self._quiet()
                and (self.audio_in_queue is None or self.audio_in_queue.empty()))

    def _is_idle(self) -> bool:
        """Nobody is talking, nothing of FRIDAY's is running: a moment that interrupts no one."""
        try:
            from core import jobs
            busy = bool(jobs.current())
        except Exception:
            busy = False
        quiet = time.monotonic() - (getattr(self, "_last_user_speech", 0.0) or 0.0) > 120
        return (self._awake and not self._is_speaking and quiet and not busy
                and (self.audio_in_queue is None or self.audio_in_queue.empty())
                and not self._user_away()       # an offer to an empty room is an offer lost
                and not self._quiet())

    async def _watch_updates(self) -> None:
        """Every half hour: a newer FRIDAY on GitHub? Offer it once at a quiet moment (or install it, if the
        user turned automatic updates on)."""
        from core import app_updater
        from memory.config_manager import get_plugin_config
        await asyncio.sleep(180)
        while True:
            if self._update_checked is None or time.monotonic() - self._update_checked >= 1800:
                self._update_checked = time.monotonic()
                try:
                    info = await asyncio.to_thread(app_updater.check)
                except Exception as exc:
                    print(f"[Update] check failed: {exc}")
                    info = None
                from core import boot_watch
                if info and info.get("newer") and boot_watch.went_back(app_updater.ROOT, info.get("sha") or "-"):
                    info = None                         # this one was put aside: the next version is offered
                if info and info.get("newer") and info.get("sha") != self._update_offered:
                    while not self._is_idle():
                        await asyncio.sleep(20)
                    self._update_offered = info["sha"]
                    verified = bool((info.get("security") or {}).get("enforced"))
                    if (get_plugin_config("self_update") or {}).get("auto") and not verified:
                        # Unattended installs need cryptographic verification; without a pinned
                        # publisher root the user decides (docs/update-security.md).
                        self.ui.write_log("SYS: Otomatik güncelleme beklemede — yayıncı imzası bu bilgisayarda "
                                          "doğrulanamıyor; sormadan kurmuyorum.")
                    if (get_plugin_config("self_update") or {}).get("auto") and verified:
                        self.ui.write_log(f"SYS: Yeni sürüm ({info['sha'][:8]}) kuruluyor — otomatik güncelleme açık.")
                        self.ui.start_update()
                    else:
                        from plugins.self_update import summary
                        self.ui.write_log(f"SYS: Yeni FRIDAY sürümü var ({info['sha'][:8]}).")
                        self.plugin_say("[UPDATE_AVAILABLE] " + summary(info))
            await asyncio.sleep(60)

    async def _watch_habits(self) -> None:
        """Every couple of hours, at a quiet moment: a command the user gives at the same time
        day after day may become a routine — offered once, set up only on their yes."""
        from core import habits
        await asyncio.sleep(600)
        while True:
            try:
                found = await asyncio.to_thread(habits.suggestions)
            except Exception as exc:
                print(f"[Habits] {exc}")
                found = []
            if found:
                while not self._is_idle():
                    await asyncio.sleep(30)
                h = found[0]
                habits.mark_offered(h["sig"])
                self.ui.write_log(f"SYS: Alışkanlık fark edildi: {h['sig']} (~{h['time']}, {h['days']} gün)")
                self.plugin_say(habits.offer_text(h))
            await asyncio.sleep(7200)

    async def _watch_initiative(self) -> None:
        """A hand-in is close and something is missing: said once, at a quiet moment (core/initiative.py)."""
        from core import initiative
        await asyncio.sleep(300)
        while True:
            try:
                notes = await asyncio.to_thread(initiative.due) if initiative.enabled() else []
                if notes:
                    while not self._is_idle():
                        await asyncio.sleep(30)
                    notes = await asyncio.to_thread(initiative.due)       # it may have been finished meanwhile
                if notes:
                    await asyncio.to_thread(initiative.mark, notes[0])
                    self.ui.write_log(f"SYS: Teslim yaklaşıyor — {notes[0]['title']} ({notes[0]['left']} gün)")
                    self.plugin_say(initiative.instruction(notes[0]))
            except Exception as exc:
                print(f"[Initiative] {exc}")
            await asyncio.sleep(1200)

    async def _flush_outbox(self) -> None:
        """Send what waited while the connection was down, in the order it came and as one turn: one reply, not one for each."""
        await asyncio.sleep(1.5)                    # let the session settle (greeting, wake state)
        while skydive.on() or _debate_room():
            await asyncio.sleep(0.5)
        pending, self._outbox = list(self._outbox), []
        if not pending:
            return
        try:
            await self.session.send_client_content(
                turns={"role": "user", "parts": [{"text": _told_together(pending)}]}, turn_complete=True)
        except Exception as exc:
            print(f"[Outbox] {exc}")
            self._outbox[:0] = pending

    async def _run_blocking(self, name: str, fn):
        """A tool on a worker thread, but never longer than its wait: past that it finishes in the
        background and its result is told when it arrives (core/toolwait.py)."""
        from core import toolwait
        return await toolwait.run(name, fn, on_late=self._late_result)

    def _late_result(self, name: str, text: str) -> None:
        """A tool that outlived its wait finished: tell the user what came of it."""
        try:
            from core import activity
            activity.record_tool(name, {}, result=text)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        self.ui.write_log(f"SYS: {name} tamamlandı: {text[:160]}")
        self.plugin_say(f"[TOOL_LATE_RESULT] The '{name}' tool you started earlier has just finished. Tell the user "
                        f"its outcome briefly, in their language. Do not call it again. {self._CONTINUE} Result: {text}")

    def _cleaned_args(self, name: str, args) -> dict:
        args = dict(args or {})
        for registry in (getattr(self, "_action_registry", None), getattr(self, "_plugin_registry", None)):
            if registry is not None and registry.has(name):
                return registry.cleaned(name, args)
        from core.action_loader import coerce_parameters
        return coerce_parameters(args, next((tool["parameters"] for tool in live_tools.TOOLS if tool["name"] == name), None))

    def _intent_guard(self, name: str, args: dict) -> str:
        """'' to run the tool, else why not: the user's words were a question, not an order."""
        if time.monotonic() - self._last_user_at > 90:
            return ""                       # a tool the model chose on its own (briefing, follow-up …)
        from core import intent, references
        blocked = intent.guard(name, args, self._last_user_text) or references.guard(name, args, self._last_user_text)
        return (blocked and self._no_such_step(name, args)) or blocked

    def _not_used(self, name: str, args: dict) -> str:
        from core.action_loader import not_used
        return next((not_used(r.handler(name), args, r.schema(name)) for r in (getattr(self, "_action_registry", None), getattr(self, "_plugin_registry", None))
                     if r is not None and r.has(name)), "")

    def _lost_target(self, name: str, args: dict) -> str:
        from core import intent
        from core.action_loader import lost_target
        if not intent.cannot_undo(name, args):
            return ""
        return next((lost_target(name, args, r.schema(name)) for r in (getattr(self, "_action_registry", None), getattr(self, "_plugin_registry", None))
                     if r is not None and r.has(name)), "")

    def _no_such_step(self, name: str, args: dict) -> str:
        """A step the tool does not have was answered with "that was a question", and the question then stayed unanswered."""
        from core.action_loader import unknown_step
        for registry in (getattr(self, "_action_registry", None), getattr(self, "_plugin_registry", None)):
            if registry is not None and registry.has(name):
                return unknown_step(name, args, registry.schema(name))
        return ""

    async def _execute_tool_inner(self, fc) -> types.FunctionResponse:
        name = fc.name
        if name == "shutdown_friday":
            return types.FunctionResponse(id=fc.id, name=name, response={"result": "Use the explicit application close command."})
        # Put right first: every check below must see the very words the tool will get. ["clear"] was asked about nowhere and ran as "clear".
        args = self._cleaned_args(name, fc.args)

        began = time.monotonic()
        self.ui.set_state("THINKING")

        # A question, a how-to or a "what if" never changes anything — whatever the tool.
        if (well := my_words.fix(self._writer.words())) and time.monotonic() - self._written_at < 20:
            self._last_user_text = well                            # the guards below read what he said, not a guess at it
        blocked = self._intent_guard(name, args)
        if blocked and self._writer.waiting() and (well := my_words.fix(await asyncio.to_thread(self._writer.words, 1.5))):
            self._last_user_text = well                            # refused on a word that may have been written down wrong
            blocked = self._intent_guard(name, args)
        blocked = blocked or self._lost_target(name, args)
        if blocked:
            print(f"[FRIDAY] 🛑 {name} not run — {blocked[:80]}")
            if not self.ui.muted:
                self.ui.set_state("LISTENING")
            return types.FunctionResponse(id=fc.id, name=name, response={"result": blocked})


        if name == "save_memory":
            category, key, value = args.get("category", "notes"), args.get("key", ""), args.get("value", "")
            if key and args.get("remove"):
                from memory.memory_manager import forget, kept
                from core import confirm
                at, value = kept(key, category)
                result = (confirm.request("memory_delete", "Hafızadan silinsin mi?",
                                          f"{at.partition('/')[2].replace('_', ' ')}: {value[:200]}\n(Günlükler ve yedekler etkilenmez.)",
                                          lambda: forget(at.partition("/")[2], at.partition("/")[0]))
                          if at else f"Nothing is stored as {category}/{key}; nothing was removed. recall_memory shows what is kept and under which name.")
                if not self.ui.muted:
                    self.ui.set_state("LISTENING")
                return types.FunctionResponse(id=fc.id, name=name, response={"result": result})
            elif key and value:
                if category not in MEMORY_CATEGORIES:
                    category = "notes"
                if not asked_to_keep(self._last_user_text, self._user_before, self._last_words(), category):
                    self._listening_again()
                    return types.FunctionResponse(id=fc.id, name=name, response={
                        "result": "NOT SAVED: the user did not ask for this to be remembered; they only said it. Go on "
                                  "talking and do not mention memory.", "silent": True})
                refused = provenance.memory_refusal(category)
                if refused:
                    self.ui.write_log(f"SYS: Hafızaya yazmadım — {category}/{key}: okunan metinden geldi, sen istemedin.")
                    self._listening_again()
                    return types.FunctionResponse(id=fc.id, name=name, response={"result": f"NOT EXECUTED: {refused}."})
                update_memory({category: {key: {"value": value}}})
            self._listening_again()
            return types.FunctionResponse(id=fc.id, name=name, response={"result": "Saved, as the user asked."})

        # Deleting for good is asked first, in one sentence (core/boundaries.py).
        from core import boundaries
        asked, gate = boundaries.question(name, args), f"boundary:{name}"
        if not asked:                          # an address from a page or mail, with something of the user's added to it
            leaving = await asyncio.to_thread(provenance.leak, name, args)
            if leaving:
                asked, gate = ("Bu adres açılsın mı?", f"{leaving}\n{str(args.get('url') or args)[:300]}"), f"boundary:leak:{name}"
        if asked:
            result = await asyncio.to_thread(lambda: confirm_gate.request(
                gate, asked[0], asked[1], lambda: self._run_tool_for_plugin(name, args)))
            if not self.ui.muted:
                self.ui.set_state("LISTENING")
            return types.FunctionResponse(id=fc.id, name=name, response={"result": result})

        settings_before = None
        if name in undo_stack.SETTINGS_TOOLS and self._plugin_registry.has(name):
            from core import intent
            if not intent.is_read_only(name, args):
                try:
                    settings_before = await asyncio.to_thread(undo_stack.settings_state)
                except Exception as exc:
                    print(f"[Undo] settings not read: {exc}")

        try:
            if (own := await self._own_tool(name, args)) is not None:
                result = own

            elif self._action_registry.has(name):
                if name == "file_processor" and not args.get("file_path") and self.ui.current_file:
                    args["file_path"] = self.ui.current_file         # none was named: the one on the conversation's card
                # A folder on that card is where the work goes, whatever the model says: with one lying there it still began "bir quiz eklentisi yap" as a new project somewhere else.
                # Whoever wants a new one takes the folder off the card (✕).
                if name == "dev_agent" and not args.get("folder") and self.ui.current_file and Path(self.ui.current_file).is_dir() \
                        and str(args.get("mode") or "").lower() not in ("status", "stop", "open", "run", "resume"):
                    args.update(folder=self.ui.current_file, mode="improve")
                # What a tool says while it works is only written down: said aloud it was answered, and then the tool's result was too. Once it has returned (not once nobody waits for
                # it any more), what it says is news and is spoken.
                at_work = [True]

                def _tool_speak(text, at_work=at_work, _name=name):
                    if at_work[0]:
                        self.ui.write_log(f"{_name}: {str(text)[:300]}")
                    else:
                        self.plugin_say(text)

                def _call(at_work=at_work):
                    try:
                        return self._action_registry.run(name, args, player=self.ui, speak=_tool_speak)
                    finally:
                        at_work[0] = False
                r = await self._run_blocking(name, _call)
                result = outcome.result_text(name, r)
                if name == "web_search" and r and not r.startswith(("No results", "Search failed")):
                    asked = args.get("query") or ", ".join(args.get("items", []))
                    self.ui.show_content(" — ".join(filter(None, (args.get("mode", "search").upper(), asked[:38]))), outcome.unwrap(r))        # without the marks that are for the model

            else:
                if not self._plugin_registry.has(name):
                    result = f"Unknown tool: {name}"
                else:
                    said = await self._run_blocking(name, lambda: self._plugin_registry.run(name, args, player=self.ui))
                    result = outcome.result_text(name, said)
                    if settings_before is not None:
                        await asyncio.to_thread(undo_stack.settings_commit, name, settings_before)

        except Exception as exc:                     # noqa: BLE001 - told by the result below: a turn of its own was a second answer
            traceback.print_exc()
            self.ui.write_log(f"ERR: {name} — {str(exc)[:120]}")
            result = outcome.crashed(name, exc)
        self._listening_again()

        print(f"[FRIDAY] 🔧 {name} {args} · {time.monotonic() - began:.1f} sn → {str(result)[:80]}")
        # A tool that lets her go on talking also says when its answer may come in; without that she would read it out over her own sentence.
        when = self._action_registry.scheduling(name) or self._plugin_registry.scheduling(name)
        return types.FunctionResponse(id=fc.id, name=name, response={"result": result}, **({"scheduling": when} if when else {}))

    def _listening_again(self) -> None:
        """What she was doing is done."""
        if not self.ui.muted:
            self.ui.set_state("LISTENING")

    def _queue_mic_audio(self, queue, chunk):
        """On the session's loop. When the line does not keep up, the oldest sound goes: what is said now matters. A microphone of the line before is not listened to."""
        if queue is not self.out_queue:
            return
        if queue.full():
            queue.get_nowait()
            self._mic_dropped_chunks = getattr(self, "_mic_dropped_chunks", 0) + 1
        queue.put_nowait(chunk)

    async def _queue_playback_audio(self, data):
        queue = self.audio_in_queue
        epoch = getattr(self, "_playback_epoch", 0)
        for offset in range(0, len(data), 2400):
            while (queue is self.audio_in_queue and self._awake and not self._leaving
                   and not self._interrupted
                   and epoch == getattr(self, "_playback_epoch", 0)):
                try:
                    queue.put_nowait(data[offset:offset + 2400])
                    break
                except asyncio.QueueFull:
                    # Keep the event loop responsive, and recheck interruption
                    # BEFORE putting: a cut-in must not resurrect old speech.
                    await asyncio.sleep(0.01)
            else:
                return

    async def _send_realtime(self):
        pace, last = core_pace.mine(), time.monotonic()
        while True:
            try:
                msg = await asyncio.wait_for(self.out_queue.get(), 0.1 if pace.open else None)
            except TimeoutError:
                # In the middle of a sentence and no sound comes any more: the key was let go or the microphone shut.
                # The server hears neither speech nor silence then, and would go on waiting for more.
                released = self._ptt_enabled and not self._ptt_held
                if time.monotonic() - last >= (0.15 if released else core_pace.STOPPED_S) and pace.stopped():
                    await self.session.send_realtime_input(audio_stream_end=True)
                    if self._awake:
                        self._sentence_over(time.monotonic())
                continue
            last = time.monotonic()
            if not self._awake:
                pace.open = False
                continue
            await self.session.send_realtime_input(audio=types.Blob(data=msg["data"], mime_type=msg.get("mime_type", "audio/pcm")))
            # The sentence is over: say so, and the server answers now instead of after its own 0.8 s of silence.
            # While she only writes down, a pause for thought is not the end of anything.
            before = pace.open
            over = pace.feed(msg["data"])
            if not msg.get("again"):
                self._last_sound.sent(msg["data"], pace.open or before, last)
                skydive.microphone(msg["data"], pace.open or before, last)
                if not skydive.on():                       # Skydive keeps and hears the recording itself
                    room = None if dictation.on() else _debate_room()
                    (room.microphone if room else self._writer.ear.feed)(msg["data"], pace.open or before)
            if over and get_quick_reply_enabled() and not dictation.on():
                await self.session.send_realtime_input(audio_stream_end=True)
            if over and not msg.get("again"):
                self._sentence_over(last)                  # behind the signal: the answer comes first

    _writer = Writer()                           # his sentences, written down from their recordings (core/write_down.py)

    def _sentence_over(self, now: float) -> None:
        """He has finished a sentence, by its sound: it is written down well beside the conversation. Never stops the microphone."""
        try:
            self._write_sentence(now)
        except Exception as exc:                     # noqa: BLE001 - the rough words stand
            _swallowed(exc)

    def _write_sentence(self, now: float) -> None:
        if skydive.on():
            return
        writing = dictation.on()
        if not writing and (room := _debate_room()):
            self._room_sentence(room, now)
            return
        fresh = now - self._last_user_at < 4 and self._in_started > self._written_at
        lately = "\n".join(line[:300] for line in list(self._session_log)[-3:])
        if self._writer.over(self._last_user_text if fresh else "", "" if writing else lately, DICTATION if writing else TALK):
            self._written_at = now

    _written_at = 0.0

    _last_sound = LastWords()                    # one conversation in this process

    def _say_again(self) -> None:
        """The line broke in the middle of a sentence, or before its answer: the new one hears that sentence first."""
        said = self._last_sound.take(time.monotonic())
        if not said or not self._awake or self.ui.muted or dictation.on() or skydive.on():
            return
        for block in said[-(self.out_queue.maxsize - 20):]:
            self.out_queue.put_nowait({"data": block, "mime_type": "audio/pcm", "again": True})       # said once more, never a third time
        print("[FRIDAY] 🔁 Kopan bağlantıda yarım kalan söz yeniden gönderildi")

    _mic_tap = None

    def _lend_mic(self, taker) -> None:
        """The microphone goes to `taker(pcm)` and nowhere else (the hearing test), until None gives it back."""
        self._mic_tap = taker

    async def _listen_audio(self):
        loop, mic_queue = asyncio.get_running_loop(), self.out_queue

        # What the microphone just heard while FRIDAY spoke: once it proves to be a person,
        # the beginning of the sentence is still here to be sent.
        speech_blocks: deque[bytes] = deque(maxlen=12)      # ~0.8 s
        interruption_pending = False
        tone = mic_tone.of(get_input_device())               # a quiet microphone, raised on its way out

        def cut_in(blocks):
            nonlocal interruption_pending
            try:
                deaf = not self._awake or self.ui.muted or self._yield_voice or (self._ptt_enabled and not self._ptt_held)
                if deaf or mic_queue is not self.out_queue:
                    return
                with self._speaking_lock:
                    over_her = self._is_speaking
                if over_her:
                    turn_finished = bool(self._turn_done_event and self._turn_done_event.is_set())
                    self.interrupt()
                    if turn_finished:
                        self._interrupted = False
                for block in blocks:
                    self._queue_mic_audio(mic_queue, {"data": tone.apply(block), "mime_type": "audio/pcm"})
            finally:
                interruption_pending = False

        def callback(indata, frames, time_info, status):
            nonlocal interruption_pending
            self._mic_heartbeat = time.monotonic()      # the microphone is alive
            tap = self._mic_tap
            if tap is not None:
                speech_blocks.clear()
                if not self.ui.muted:
                    tap(indata.tobytes())
                return
            # Asleep: the sound goes to the ear on this computer, which works on a thread of its own, and never to Gemini.
            if not self._awake:
                speech_blocks.clear()
                if self.ui.muted:
                    return
                snap = self._snap_detector
                if snap is not None:
                    if time.monotonic() >= self._snap_after and snap.feed(indata):
                        loop.call_soon_threadsafe(self._wake_from_snap, snap)
                elif self._wake_detector is not None:
                    self._wake_detector.feed(indata)
                return
            with self._speaking_lock:
                friday_speaking = self._is_speaking

            if (self.ui.muted or self._yield_voice
                    or (self._ptt_enabled and not self._ptt_held)
                    or _call_in_the_room()):        # the owner listens to a WhatsApp call, or talks on it
                speech_blocks.clear()
                return
            if interruption_pending:
                return
            if _debate_speaking():                  # the debate room talks out loud: only somebody talking over it gets through
                self._tail_until = time.monotonic() + self._out_latency + _TAIL_MARGIN
                speech_blocks.append(indata.tobytes())
                heard = self._echo.cutting_in(
                    self._echo.is_user_speech(indata, SEND_SAMPLE_RATE, viseme.loudness(indata)))
                room = _debate_room()
                if heard and room is not None:
                    room.duck()
                if heard == "yes":
                    blocks = tuple(speech_blocks)
                    speech_blocks.clear()
                    interruption_pending = True
                    if room is not None:
                        room.cut_in()
                    loop.call_soon_threadsafe(cut_in, blocks)
                return
            if friday_speaking:
                speech_blocks.append(indata.tobytes())
                heard = self._echo.cutting_in(
                    self._echo.is_user_speech(indata, SEND_SAMPLE_RATE, viseme.loudness(indata)))
                if heard:
                    # Probably being interrupted: go quiet NOW, stop once it is certain.
                    # Her softer voice also leaves the person's standing out more clearly.
                    self._duck_until = time.monotonic() + 0.6
                if heard == "yes":
                    blocks = tuple(speech_blocks)
                    speech_blocks.clear()
                    interruption_pending = True
                    loop.call_soon_threadsafe(cut_in, blocks)
                return

            # She has finished and the speaker has not: only what is not her own voice goes on, or she would answer her own last sentence.
            if self._tail_active():
                speech_blocks.append(indata.tobytes())
                if not self._echo.cutting_in(
                        self._echo.is_user_speech(indata, SEND_SAMPLE_RATE, viseme.loudness(indata))):
                    return
                self._tail_until = 0.0          # somebody really speaks
                speech_blocks.pop()             # this block is sent below, after the ones before it
                # It took four blocks of speech to be sure, and a word begins softer than that: with three
                # sent, a quick answer lost its beginning ("yapma" came through as "ma").
                for block in tuple(speech_blocks)[-7:]:
                    loop.call_soon_threadsafe(self._queue_mic_audio, mic_queue,
                                              {"data": tone.apply(block), "mime_type": "audio/pcm"})
            elif self._echo.playing:
                self._echo.reset()
            speech_blocks.clear()

            loop.call_soon_threadsafe(self._queue_mic_audio, mic_queue, {"data": tone.apply(indata.tobytes()), "mime_type": "audio/pcm"})
            try:
                self.ui.set_audio_level(viseme.loudness(indata))
            except Exception as exc:                 # noqa: BLE001 - the window is closing; an error in here would open a dialog of its own
                _swallowed(exc)

        def opened(device, latency=None):
            if latency is None:
                try:
                    return opened(device, audio_devices.mic_latency(device))
                except Exception as exc:                 # a driver that wants its own buffer gets it
                    _swallowed(exc)
                    latency = "high"
            return sd.InputStream(device=device, latency=latency, callback=callback, samplerate=SEND_SAMPLE_RATE, blocksize=CHUNK_SIZE, channels=CHANNELS, dtype="int16")

        # A microphone that is pulled out raises nothing: it only calls no more, and FRIDAY would stay deaf. A few seconds without a sound mean that it is gone.
        from core import activity, selfheal
        try:
            mic = self._open_device("input", opened)
            while True:
                self._mic_heartbeat = time.monotonic()
                with mic:
                    while not selfheal.mic_dead(self._mic_heartbeat, getattr(mic, "active", True)):
                        await asyncio.sleep(0.25)
                self.ui.write_log("SYS: Mikrofon sustu (çıkarılmış ya da bağlantısı kopmuş olabilir) — yeniden bağlanıyorum.")
                mic = await self._open_again("input", opened, tries=60, longest=10.0)
                if mic is None:
                    raise RuntimeError("no microphone could be opened")
                self.ui.write_log("SYS: ✅ Mikrofon yeniden bağlandı.")
                activity.record("voice", "Mikrofon kendiliğinden yeniden bağlandı", "ok", count=False)
        except RuntimeError as exc:
            if "has been deleted" not in str(exc):       # else the window was closed under it: FRIDAY ends
                raise

    def _calls_cancelled(self, ids) -> None:
        """The user spoke meanwhile: the server waits for these answers no longer."""
        self.__dict__.setdefault("_calls_off", deque(maxlen=64)).extend(ids)
        for one in ids:
            call = self.__dict__.setdefault("_calls", {}).get(one)
            if call is not None:
                call["off"] = True

    async def _answer_calls(self, session, calls) -> None:
        """Runs what the model asked for and sends the answers back. A call the server has given up is not answered; the same one asked for
        again while it still works joins it: nothing is done twice, and one question has one answer."""
        running, answers = self.__dict__.setdefault("_calls", {}), []
        for fc in calls:
            ident = getattr(fc, "id", None) or f"{fc.name}:{id(fc)}"
            if ident in self.__dict__.get("_calls_off", ()):
                continue
            print(f"[FRIDAY] 📞 {fc.name}")
            key = (fc.name, repr(sorted((getattr(fc, "args", None) or {}).items(), key=str)))
            old = next((c for c in running.values() if c["off"] and not c["joined"] and c["key"] == key), None)
            if old is not None:
                old["joined"] = True
            call = running[ident] = {"key": key, "off": False, "joined": False, "work": old["work"] if old is not None else asyncio.Task(
                self._execute_tool(fc), loop=asyncio.get_running_loop(), eager_start=True)}
            try:
                answer = await asyncio.shield(call["work"])
                if old is not None:
                    answer = answer.model_copy(update={"id": getattr(fc, "id", None)})
            except Exception as exc:
                traceback.print_exc()
                answer = types.FunctionResponse(id=getattr(fc, "id", None), name=fc.name, response={"result": outcome.crashed(fc.name, exc)})
            finally:
                running.pop(ident, None)
            if not call["off"]:
                answers.append((fc, answer))
            elif not call["joined"]:
                self._nobody_waits(fc, answer)
        if not answers:
            return
        if self.session is not session:                       # the line was made again under the tool
            for fc, answer in answers:
                self._nobody_waits(fc, answer)
            return
        try:
            await session.send_tool_response(function_responses=[answer for _fc, answer in answers])
        except Exception as exc:                              # the receiving side sees the broken line itself and makes a new one
            print(f"[FRIDAY] Tool answer not sent: {exc}")
            for fc, answer in answers:
                self._nobody_waits(fc, answer)
            return
        self._turn_open = time.monotonic()
        await self._flush_pending_vision()

    def _nobody_waits(self, fc, answer) -> None:
        """Done, but the question is over. What was only looked up is let go; what was changed is told."""
        from core import intent
        result = str((getattr(answer, "response", None) or {}).get("result", ""))
        if result.startswith(("NOT EXECUTED", "STILL RUNNING", "Asleep")) or intent.is_read_only(fc.name, getattr(fc, "args", None) or {}):
            self.ui.write_log(f"SYS: {fc.name}: {result[:160]}")
        else:
            self._late_result(fc.name, result[:1500])

    async def _flush_pending_vision(self) -> bool:
        """The picture a tool has just taken goes right behind the tool's answer, with where it comes from: a picture of this window has a face in it, and was taken for the user's."""
        if not (self._pending_vision and self.session):
            return False
        (picture, kind, question, where), self._pending_vision = self._pending_vision, None
        provenance.picture(picture, "kamera" if where == "camera" else "ekran")        # an order written in it is not the owner's
        print(f"[FRIDAY] 👁 {where}: {len(picture) // 1024} KB")
        await self.session.send_client_content(turns={"role": "user", "parts": [
            {"inline_data": {"mime_type": kind, "data": base64.b64encode(picture).decode("ascii")}},
            {"text": f"[IMAGE SOURCE: {'WEBCAM' if where == 'camera' else 'SCREEN CAPTURE'}]\n\n{question}"}]}, turn_complete=True)
        # The camera stays open until she has answered; the end of that turn closes it.
        self._vision_cam_active, self._vision_close_pending, self._vision_busy = False, self._vision_cam_active, self._vision_cam_active
        return True

    # ── microphone and speaker ───────────────────────────────────────────────
    def _open_device(self, kind: str, open_it):
        """`open_it(device)` with the chosen one, or the system's own when that is not there or cannot be opened (another program may hold it): she is never left deaf or dumb for it."""
        name = get_input_device() if kind == "input" else get_output_device()
        device = audio_devices.resolve(name, kind)
        try:
            return open_it(device)
        except Exception as exc:                     # noqa: BLE001
            if device is None:
                raise
            self.ui.write_log(f"SYS: {'Mikrofon' if kind == 'input' else 'Hoparlör'} açılamadı ({name}): {exc}. Bilgisayarın kendi aygıtını kullanıyorum.")
            return open_it(None)

    async def _open_again(self, kind: str, open_it, tries: int, longest: float):
        """After it was pulled out or fell silent: tried again and again, a little later each time. None when it never came back."""
        for attempt in range(1, tries + 1):
            await asyncio.sleep(min(attempt * longest / 5, longest))
            try:
                return self._open_device(kind, open_it)
            except Exception as exc:                 # noqa: BLE001
                _swallowed(exc)
        return None

    def _move_mouth(self, sound, epoch: int) -> None:
        """The mouth's shapes for a piece of sound, with the moment they will be heard. That is not now: pieces are handed over much faster than they are played. The first of a sentence
        sounds one step of the device later, every other when the one before it ends; only a time that cannot be (past, or further off than the device can hold) begins anew."""
        now = time.time()
        if not now <= self._play_cursor <= now + self._out_latency + _MOUTH_SLACK:
            self._play_cursor = now + CHUNK_SIZE / RECEIVE_SAMPLE_RATE
        at, step = self._play_cursor, viseme.HOP / RECEIVE_SAMPLE_RATE
        self._play_cursor += sound.size / RECEIVE_SAMPLE_RATE
        if shapes := viseme.heard(sound, RECEIVE_SAMPLE_RATE):
            self.ui.push_visemes(self._visemes.frames(shapes, step), step, at, epoch=epoch)
        else:
            self.ui.set_audio_level(viseme.loudness(sound))

    def _hear_hold(self, text: str) -> str:
        """"Acil dur" and its end (core/hold.py), said or written. The answer is on the screen; nothing has to be spoken for it to be true."""
        was = hold.on()
        got = hold.hear(text)
        if got and hold.on() != was:
            self.ui.write_log("SYS: ACİL DUR — süren işler durduruldu, yenisi başlamaz. Açmak için: 'çalışmaya devam et'." if got == "held"
                              else "SYS: Acil dur kalktı; çalışmaya devam ediyorum.")
        return got

    async def _dictate(self, text: str) -> None:
        """What was said goes to the program with the cursor (core/dictation.py); a problem is shown, never spoken over the user."""
        try:
            line = await asyncio.to_thread(dictation.hear, text)
        except Exception as exc:
            line = f"Yazılamadı ({str(exc)[:80]}): {text[:160]}"
        if line == "MEETING_OVER":                    # said aloud, so no tool call came: the notes are made, then told
            self.ui.write_log("SYS: Toplantı bitti; notu çıkarıyorum.")

            def notes():
                from plugins import meeting_notes
                self.plugin_say("[MEETING_NOTES] " + meeting_notes.run({"action": "stop"}, player=self.ui))
            threading.Thread(target=notes, daemon=True, name="friday-meeting").start()
        elif line:
            self.ui.write_log("SYS: Dikte — " + line)

    async def _receive_audio(self):
        self._sky_turn = False                       # a turn that the old connection never ended must not keep her silent
        self._sky_talk_again()
        in_buf: list[str] = []                       # the sentence that is being said to her …
        out_buf: list[str] = []                      # … and the one she is saying

        try:
            while True:                              # each time it ends, a turn has ended
                async for response in self.session.receive():
                    self._clear_stall()                      # whatever it is: the line lives
                    # What the conversation can be taken up with. Not in the middle of a turn: the server says when.
                    held = getattr(response, "session_resumption_update", None)
                    if held is not None and held.resumable and held.new_handle:
                        self._resume_handle = held.new_handle

                    # ── The server is about to close this connection ──────────
                    # It says so in advance (go_away). Reconnect on our terms —
                    # at the next quiet moment, with the resumption handle — rather
                    # than being cut off in the middle of a sentence.
                    _ga = getattr(response, "go_away", None)
                    if _ga is not None and not self._goaway_pending:
                        self._goaway_pending = True
                        print(f"[FRIDAY] 🔁 Server will close the connection (time left: "
                              f"{getattr(_ga, 'time_left', '?')}) — reconnecting at the next pause")
                        if not self._is_speaking and self.audio_in_queue.empty():
                            self.request_reconnect(keep_context=True, reason="go_away")

                    sc = response.server_content
                    if sc and getattr(sc, "interrupted", False):
                        if not self._interrupted and (self._is_speaking or not self.audio_in_queue.empty()):
                            self.interrupt()
                        out_buf.clear()

                    if response.data or response.tool_call or (sc and sc.turn_complete):
                        self._last_sound.answered()
                        self._turn_open = 0.0 if sc and sc.turn_complete else time.monotonic()

                    if (response.data or response.tool_call) and in_buf and self._room_turn and self._awake and not self._room_told and not self._room_ear and not dictation.on():
                        await self._tell_room(my_words.fix(combined_text(in_buf)))     # the sentence is over: they need not wait for the turn's end

                    if response.data:
                        if skydive.on() and self._sky_turn and in_buf:
                            skydive.over()                    # she has begun to answer: the sentence is over
                        if self._interrupted or not self._awake or dictation.on() or skydive.on() or self._sky_turn or self._for_the_room():
                            pass  # discard while asleep, interrupted, or only writing down (or doing) what is said
                        else:
                            if (over := self._turn_done_event) and over.is_set():
                                over.clear()
                            took = core_pace.mine().answered()
                            if took is not None:
                                print(f"[FRIDAY] ⚡ Cevap {took:.2f} sn")
                            await self._queue_playback_audio(response.data)

                    if sc:
                        if hers := getattr(sc.output_transcription, "text", ""):
                            txt = _clean_transcript(hers)
                            if txt and not dictation.on() and not skydive.on() and not self._sky_turn and not self._for_the_room() and not _is_repeat_chunk(txt, out_buf):
                                out_buf.append(txt)
                                self.ui.set_caption(combined_text(out_buf))
                                self._visemes.feed_text(txt)

                        if his := getattr(sc.input_transcription, "text", ""):
                            if txt := _clean_transcript(his):
                                # Live API kimi zaman tüm cümleyi tekrar gönderir.
                                # Düz metin parçalarını körü körüne biriktirmek
                                # komutun iki kez duyulmuş gibi görünmesine yol açar.
                                if not in_buf:
                                    self._in_started = time.monotonic()
                                    self._user_before = self._last_user_text
                                    self._sky_turn = skydive.on()
                                    self._room_turn = bool(_debate_room()) and not self._sky_turn
                                in_buf = merge_input_chunk(in_buf, txt)
                                self._last_user_speech = self._turn_open = time.monotonic()
                                # Niyet koruması, tekrarsız konuşma metnini kullanır.
                                # The server may end a turn while the user is still talking: the rest belongs to its beginning.
                                begun, at = self._unanswered
                                self._last_user_text = my_words.fix(combined_text(in_buf))
                                if begun and self._in_started - at < 2.5:
                                    self._last_user_text = f"{begun} {self._last_user_text}"
                                self._last_user_at = self._last_user_speech
                                core_pace.mine().words(self._last_user_text)
                                provenance.user_said(self._last_user_text)
                                if self._sky_turn and self._awake and not dictation.on():
                                    skydive.heard(self._last_user_text)      # done while it is being said
                                elif self._room_turn and self._awake and not self._room_told and not dictation.on() and (room := _debate_room()):
                                    if room.for_friday(self._last_user_text):
                                        room.hush()                  # it is FRIDAY who answers, as always
                                    elif not self._late_words():
                                        room.hearing(self._last_user_text)      # they stop and listen

                        if sc.turn_complete:
                            if core_pace.mine().changed:
                                self._keep_task(asyncio.create_task(asyncio.to_thread(core_pace.keep, core_pace.mine())))
                            user_text = my_words.fix(combined_text(in_buf))
                            if mic_tone.current().changed:
                                self._keep_task(asyncio.create_task(asyncio.to_thread(mic_tone.keep)))
                            if dictation.on():               # written, not answered and not obeyed — before any command is looked for
                                in_buf, out_buf = [], []
                                self._interrupted = False
                                self._visemes.reset()
                                if self._turn_done_event:
                                    self._turn_done_event.set()
                                again = self._writer.told_already(user_text)
                                well = my_words.fix(await asyncio.to_thread(self._writer.take, user_text, 3.0))
                                if not dictation.steers(user_text):
                                    user_text = well
                                if user_text and not again:
                                    await self._dictate(user_text)
                                if self._goaway_pending:
                                    self.request_reconnect(keep_context=True, reason="go_away")
                                continue
                            was_sky, self._sky_turn = self._sky_turn, False
                            if was_sky and self._awake and user_text:
                                in_buf, out_buf = [], []
                                self._interrupted = False
                                self._visemes.reset()
                                if self._turn_done_event:
                                    self._turn_done_event.set()
                                self.ui.write_log(f"You: {user_text}")
                                if is_close_command(user_text):
                                    self._sky_leave()
                                    self.interrupt()
                                    self.ui.close_assistant()
                                    return
                                if is_sleep_command(user_text):
                                    self._sky_leave()
                                    self._sleep_until_snap()
                                elif not await asyncio.to_thread(self._hear_hold, user_text):
                                    skydive.turn_over(user_text)
                                self._sky_talk_again()
                                if self._goaway_pending:
                                    self.request_reconnect(keep_context=True, reason="go_away")
                                continue
                            told, self._room_told = self._room_told, ""
                            if self._room_turn and self._awake and user_text and not told and self._told_by_ear(_debate_room(), user_text):
                                told = user_text
                            elif self._room_turn and self._awake and user_text and not told:
                                told = await self._tell_room(user_text)
                                self._room_told = ""
                                if told and (room := _debate_room()):
                                    room.heard_already()
                            elif told and len(rest := user_text.removeprefix(told).strip(" .,!?")) > 2 and rest != user_text:
                                self.ui.debate("hear", {"text": rest})      # words that were written down late
                            if told:
                                in_buf, out_buf = [], []
                                self._interrupted = False
                                self._unanswered = ("", 0.0)
                                self._visemes.reset()
                                if self._turn_done_event:
                                    self._turn_done_event.set()
                                if self._goaway_pending:
                                    self.request_reconnect(keep_context=True, reason="go_away")
                                continue
                            if self._awake and skydive.opens(user_text) and not dictation.on():
                                self._sky_toggle(only_open=True)
                            dictation.turn_over(spoke=bool(out_buf))
                            if self._awake:
                                await asyncio.to_thread(self._hear_hold, user_text)
                            if self._awake and is_close_command(user_text):
                                in_buf, out_buf = [], []
                                self.interrupt()
                                self.ui.close_assistant()
                                return
                            if self._awake:
                                self._whatsapp_order(user_text)
                            if self._awake and is_sleep_command(user_text):
                                in_buf, out_buf = [], []
                                self._sleep_until_snap()
                                self._interrupted = False  # this turn has already ended
                                continue
                            if self._turn_done_event:
                                self._turn_done_event.set()
                            if self._goaway_pending:          # the turn is over: now is the quiet moment
                                self.request_reconnect(keep_context=True, reason="go_away")

                            if self._interrupted:             # the end of an answer that was cut short: nothing of it counts
                                self._interrupted = False
                                in_buf, out_buf = [], []
                                self._visemes.reset()
                                continue

                            full_in = user_text if in_buf else ""
                            well = my_words.fix(await asyncio.to_thread(self._writer.take, full_in, 0.7)) if full_in or out_buf else ""       # she has answered already; late: the rough words stand
                            if full_in or out_buf:
                                self._unanswered = ("" if out_buf else full_in, time.monotonic())
                            if full_in and self._awake:
                                if confirm_gate.hear(full_in, self._in_started):
                                    well = full_in
                                else:
                                    self._hear_correction(well)
                            if full_in := well:              # what is shown and remembered
                                self._last_out_logged = ""   # new exchange
                                self.ui.write_log(f"You: {full_in}")
                                from core import activity as _activity
                                _activity.record("voice", f"FRIDAY'la konuştun: {full_in[:80]}", "info")
                                self._session_log.append(f"User: {full_in}")
                                self._persist_turn("Kullanıcı", full_in)
                            in_buf = []

                            full_out = combined_text(out_buf)
                            if len(full_out) >= _REPEAT_MIN and full_out in self._last_out_logged:       # the end of the last answer, once more
                                full_out = ""
                            if full_out and self._awake:
                                self._last_out_logged = full_out
                                self.ui.write_log(f"{self._asst_name}: {full_out}")
                                if _debate_room():
                                    self.ui.debate("note", {"text": f"FRIDAY: {full_out}"})
                                from core import activity as _activity
                                _activity.record("voice", f"{self._asst_name} yanıtladı: {full_out[:80]}", "info")
                                self._session_log.append(f"{self._asst_name}: {full_out}")
                                try:
                                    from core import sync_hub
                                    sync_hub.note_reply(full_out)
                                except Exception as _swallowed_exc:
                                    _swallowed(_swallowed_exc)
                                self._persist_turn("FRIDAY", full_out)
                            out_buf = []

                            if self._vision_close_pending:        # what the camera saw has been told: it is closed, a moment later
                                self._vision_close_pending = self._vision_busy = False
                                asyncio.get_running_loop().call_later(2.0, self.ui.stop_camera_stream)

                    if response.tool_call:
                        self._unanswered = ("", 0.0)
                        core_pace.mine().worked()
                        # Beside the listening, not in its place: while a tool worked she heard nothing, and a question asked again
                        # and again meanwhile was answered as often once it was done.
                        self._keep_task(asyncio.Task(self._answer_calls(self.session, response.tool_call.function_calls),
                                                     loop=asyncio.get_running_loop(), eager_start=True))
                    gone = getattr(response, "tool_call_cancellation", None)
                    if gone is not None:
                        self._calls_cancelled(gone.ids or [])
        except Exception as exc:
            print(f"[FRIDAY] ❌ Dinlerken: {type(exc).__name__}: {exc}")
            raise

    _room_kept_at = -1e9

    def _begin_with_known_room(self) -> None:
        """How her voice comes back in this room, as an earlier run learned it, so that even the first sentence can be stopped by talking over it."""
        try:
            speaker = get_output_device()
            room = None if self._echo.calibrated else core_echo.known_room(f"{get_input_device() or '-'}|{speaker or '-'}", audio_devices.get_output_volume(speaker))
            if room and self._echo.begin_with(room):
                print("[FRIDAY] 🔊 Oda tanıdık: ilk cümlede de üstüne konuşulabilir")
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    def _keep_known_room(self) -> None:
        try:
            speaker = get_output_device()
            core_echo.keep_room(f"{get_input_device() or '-'}|{speaker or '-'}", audio_devices.get_output_volume(speaker), self._echo)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)

    async def _play_audio(self):
        def opened(device):
            speaker = sd.RawOutputStream(device=device, samplerate=RECEIVE_SAMPLE_RATE, blocksize=CHUNK_SIZE, channels=CHANNELS, dtype="int16")
            speaker.start()
            return speaker

        stream = self._open_device("output", opened)
        behind = getattr(stream, "latency", None)           # how much it holds back: so much longer her voice is in the room after she has finished
        if isinstance(behind, (int, float)) and 0.0 < behind < 1.0:
            self._out_latency = float(behind)
        await asyncio.to_thread(self._begin_with_known_room)

        try:
            heard_epoch = getattr(self, "_playback_epoch", 0)
            while True:
                if heard_epoch != getattr(self, "_playback_epoch", 0):
                    # Interrupted: what was already handed to the device (up to half a
                    # second on Windows) must not play on over the user.
                    heard_epoch = self._playback_epoch
                    self._duck_until = 0.0
                    try:
                        await asyncio.to_thread(_cut_speaker, stream)
                    except Exception as _swallowed_exc:
                        _swallowed(_swallowed_exc)      # a dead device is reopened by the write below
                try:
                    chunk = await asyncio.wait_for(self.audio_in_queue.get(), 0.1)
                except TimeoutError:
                    if self._turn_done_event and self._turn_done_event.is_set() and self.audio_in_queue.empty():
                        self.set_speaking(False)
                        self._turn_done_event.clear()
                        if time.monotonic() - self._room_kept_at > 180 and self._echo.room() is not None:
                            self._room_kept_at = time.monotonic()
                            self._keep_task(asyncio.create_task(asyncio.to_thread(self._keep_known_room)))
                    continue

                epoch = getattr(self, "_playback_epoch", 0)
                # A remote audio owner must not make the local core appear to speak.
                if self._yield_voice or self._interrupted:
                    self.set_speaking(False)
                    continue
                self.set_speaking(True)

                # What has come already goes out together, but no more than a tenth of a second: it is what still plays when she is interrupted.
                batch = bytearray(chunk)
                while len(batch) < RECEIVE_SAMPLE_RATE * 2 // 10 and not self.audio_in_queue.empty():
                    batch.extend(self.audio_in_queue.get_nowait())
                try:
                    self._move_mouth(np.frombuffer(bytes(batch), dtype=np.int16), epoch)
                except Exception as exc:                 # noqa: BLE001 - she speaks on with her mouth shut
                    _swallowed(exc)

                if self._yield_voice or self._interrupted or epoch != getattr(self, "_playback_epoch", 0):
                    continue        # interrupted or handed to another device
                out_bytes = bytes(batch)
                try:
                    if time.monotonic() - self._gain_checked > 3:       # a new level, or the hour turned night
                        from core import voice_level
                        self._voice_gain = voice_level.gain()
                        self._gain_checked = time.monotonic()
                    gain = self._voice_gain * (0.2 if time.monotonic() < self._duck_until else 1.0)
                    if abs(gain - 1.0) >= 0.01:
                        from core import voice_level
                        out_bytes = voice_level.apply(out_bytes, gain)
                except Exception as _swallowed_exc:
                    _swallowed(_swallowed_exc)
                # Barge-in needs to know what really goes to the speaker, at the level it
                # goes: whatever else the microphone hears is somebody talking.
                self._echo.note_output(np.frombuffer(out_bytes, dtype=np.int16), RECEIVE_SAMPLE_RATE)
                try:
                    await asyncio.to_thread(stream.write, out_bytes)
                except (RuntimeError, asyncio.CancelledError):
                    break                                # FRIDAY ends
                except Exception as exc:                 # noqa: BLE001 - it was pulled out or switched off
                    print(f"[FRIDAY] hoparlör sustu ({exc}); yeniden bağlanıyorum")
                    try:
                        stream.close()
                    except Exception as closing:         # noqa: BLE001
                        _swallowed(closing)
                    stream = await self._open_again("output", opened, tries=30, longest=5.0)
                    if stream is None:
                        raise
                    self.ui.write_log("SYS: ✅ Hoparlör yeniden bağlandı.")
        finally:
            self._playback_epoch = getattr(self, "_playback_epoch", 0) + 1
            self._play_cursor = 0.0
            self._visemes.reset()
            if callable(clear := getattr(self.ui, "clear_voice_animation", None)):
                clear(self._playback_epoch)
            self.set_speaking(False)
            if stream is not None:
                try:
                    stream.close()
                except Exception as exc:                 # noqa: BLE001
                    _swallowed(exc)

    # ── the first words of the day ───────────────────────────────────────────
    async def _send_startup_briefing(self, options: dict | None = None) -> None:
        """A greeting at once, and the news behind it: they are fetched while she speaks. `options` is what the routine says: news, news_topic, extra."""
        from core import away
        try:
            away.mark_briefed(datetime.now().date().isoformat())      # one morning briefing a day
        except Exception as exc:                     # noqa: BLE001
            _swallowed(exc)
        options = options or {}
        topic = str(options.get("news_topic") or "").strip() or _WORLD_NEWS
        extra = str(options.get("extra") or "").strip()
        news = asyncio.create_task(asyncio.to_thread(_fetch_news_sync, topic)) if options.get("news", True) is not False else None
        who = (await asyncio.to_thread(load_memory)).get("identity", {})
        name, language = (str(kept.get("value", "") if isinstance(kept := who.get(key, {}), dict) else kept).strip() for key in ("name", "language"))
        await asyncio.sleep(0.3)
        if (over := self._turn_done_event) is not None:
            over.clear()                             # its next ringing is the end of this greeting
        if not self.session:
            return
        await self.session.send_client_content(turns={"role": "user", "parts": [{"text": " ".join(filter(None, (
            "Greet the user in your own manner, as the assistant who knows their day: warm and unhurried, in natural sentences (the feel of 'Günaydın patron, erkencisin.'), and not as a report.",
            f"Say that it is {datetime.now():%H:%M}. If [THE USER RIGHT NOW] holds one thing that matters today, bring up that one.",
            "Say that you are looking at the news." if news else "", "At most two short sentences, and no tool.",
            f"Their name is {name}; how to address them stands under [ADDRESS AND MANNER]." if name else "",
            f"Greet in {language}; from their first answer on, speak what they speak." if language else "")))}]}, turn_complete=True)
        if news or extra:
            self._keep_task(asyncio.create_task(self._tell_the_news(news, topic, extra, language)))

    async def _tell_the_news(self, news: asyncio.Task | None, topic: str, extra: str, language: str) -> None:
        """Behind the greeting. The turn's end says only that it is written: the last words are waited for a moment, or this would cut into them."""
        try:
            if self._turn_done_event:
                await asyncio.wait_for(self._turn_done_event.wait(), 6)
        except TimeoutError as exc:
            _swallowed(exc)
        await asyncio.sleep(0.9)
        wanted, headlines = [], ""
        if news:
            try:
                headlines = await asyncio.wait_for(news, 8)
            except Exception as exc:                 # noqa: BLE001
                self.ui.write_log(f"SYS: Haberler alınamadı: {type(exc).__name__}: {exc}")
            if headlines and not headlines.startswith(("No news found", "Search failed", "Please provide")):
                self.ui.show_content("HABERLER", headlines)
                wanted.append(f"These are the headlines ({topic}):\n{outcome.untrusted('news', headlines)}\n\nTell ONE of them in a sentence, and that all of them stand on the screen.")
            else:
                wanted.append("The news could not be fetched. Say so in a few words.")
        if extra:
            wanted.append(f"The user wants this in the briefing too: {extra}. Do it now; use a tool if it takes one.")
        else:
            wanted.append("Call no tool.")
        if language:
            wanted.append(f"Speak {language}, or what the user has spoken since.")
        if self.session:
            await self.session.send_client_content(turns={"role": "user", "parts": [{"text": "[BRIEFING] " + "\n".join(wanted)}]}, turn_complete=True)

    async def _run_system_monitor(self) -> None:
        """A warning about the computer is shown here; the model is only told of it in general words, and only when somebody would hear it."""
        from core.hardware_privacy import route_monitor_alert
        while True:                                  # every ten seconds, as long as the line stands
            await asyncio.sleep(10)
            if not (alert := await asyncio.to_thread(self._sys_monitor.check)):
                continue

            async def later(message):
                self._say_queue.append((time.monotonic(), message))
            heard = self.session and self._awake and not self._is_speaking and time.monotonic() - self._last_user_speech >= 10 and not (self._user_away() or self._quiet())
            try:
                await route_monitor_alert(alert, self.ui, later if heard else None)
            except Exception as exc:                 # noqa: BLE001
                print(f"[FRIDAY] sistem uyarısı iletilemedi: {exc}")

    # ── what the owner's other devices ask for ───────────────────────────────
    async def _process_remote_commands(self) -> None:
        """Said or written on the phone, done here; it wakes her too. While the line is being made it waits a few seconds."""
        while True:
            text = await self._remote_commands.get()
            if not text:
                continue
            try:
                patience = time.monotonic() + 8
                while not self.session and time.monotonic() < patience:
                    await asyncio.sleep(0.1)
                if not self.session:
                    self._outbox.append(text)        # said as soon as the session is back
                    continue
                if not self._awake:
                    self.wake(reason="remote command")
                provenance.user_said(text)           # said or typed on the owner's other device
                await self.session.send_client_content(turns={"role": "user", "parts": [{"text": text}]}, turn_complete=True)
                self.ui.write_log(f"[Web]: {text}")
            except Exception as exc:                 # noqa: BLE001
                print(f"[FRIDAY] diğer cihazdan gelen istek iletilemedi: {exc}")
                await asyncio.sleep(0.5)


    async def _wait_for_line(self, seconds: float) -> None:
        """Up to `seconds`, but no longer than the internet is away: when it is back, nobody waits for a long pause to end."""
        end = time.monotonic() + seconds
        await asyncio.sleep(min(seconds, 3))
        while time.monotonic() < end:
            try:
                _r, w = await asyncio.wait_for(asyncio.open_connection("generativelanguage.googleapis.com", 443), 2)
                w.close()
                return
            except (OSError, TimeoutError):
                await asyncio.sleep(min(1.5, max(0.0, end - time.monotonic())))

    @asynccontextmanager
    async def _open_session(self, live_model: str, config):
        """The Gemini Live conversation; the client is built anew on every reconnect."""
        from memory.config_manager import load_api_keys
        client = genai.Client(api_key=load_api_keys()["gemini_api_key"],
                              http_options={"api_version": "v1alpha" if self._enhanced_live and not _gemini.new_ears(live_model) else "v1beta"})
        async with client.aio.live.connect(model=live_model, config=config) as session:
            yield session

    def _publish_engine_status(self, phase):
        """How the line stands, for the window: one of gui/engine_status.py's words and nothing else."""
        if callable(tell := getattr(self.ui, "set_engine_status", None)):
            tell(phase)

    # ── one conversation after the other ─────────────────────────────────────
    async def run(self):
        self._loop, self._reconnect_event, self._remote_commands = asyncio.get_running_loop(), asyncio.Event(), asyncio.Queue()
        confirm_gate.bind(show=self.ui.show_confirm, hide=self.ui.hide_confirm, log=self.ui.write_log,
                          done=lambda _key, title, result: self.plugin_say(confirm_gate.told(title, result)))
        set_trim_notifier(self.ui.write_log)
        audio_devices.configure(SEND_SAMPLE_RATE, RECEIVE_SAMPLE_RATE)      # what the streams are opened with, so that the list on the settings page holds only what opens
        audio_devices.prefetch()                                            # looked for now, on a thread: the settings page must not wait for it
        from core import model_watch
        model_watch.start(self.ui.write_log)                                # Which thinking models rest, which exist: kept over a restart, looked up once a day.
        self._keep_task(asyncio.create_task(self._process_remote_commands()))
        try:
            self._join_devices()
        except Exception as exc:                     # noqa: BLE001
            print(f"[Cihazlar] kapalı: {exc}")
        while True:
            pause = await self._one_line()
            if pause is None:
                continue
            self.set_speaking(False)
            self.ui.set_state("SLEEPING")
            self._publish_engine_status("retry")
            await self._wait_for_line(pause)

    def _join_devices(self) -> None:
        """One FRIDAY on every device: shared memory and the command mailbox in the user's private gist (core/sync_hub.py). Off until set up."""
        from core import sync_hub
        _loop = self._loop

        def _inject_remote(text, _loop=_loop):
            _loop.call_soon_threadsafe(self._remote_commands.put_nowait, text)
        def _on_owner(mine, name):
            self._yield_voice = not mine
            self.ui.write_log("SYS: Sesli yanıt bu bilgisayarda." if mine else
                              f"SYS: Sesli yanıtı {name or 'başka bir cihaz'} veriyor — "
                              f"burada sessizim, yazdıklarını yine yaparım.")
        sync_hub.on_owner_change(_on_owner)
        sync_hub.on_update(self.ui.start_update)
        try:
            from actions.reminder import on_shared_reminder
            sync_hub.on_reminder(on_shared_reminder)     # set on the phone → said here too
        except Exception as e:
            print(f"[Sync] shared reminders off: {e}")
        def _on_item(kind, target, title, text, ui=self.ui):
            # a picture, code or link another device sent to this computer
            if kind == "image":
                ui.show_image(target, title)
            elif kind in ("code", "text"):
                ui.show_content(title, text)
            elif kind == "camera":                       # the phone became this computer's camera, or stopped being it
                ui.start_camera_stream() if target else ui.stop_camera_stream()
            elif kind == "web":
                from plugins import web_studio
                web_studio._open(ui, Path(target))       # sites and games are looked at in Kod Ajanı
            elif kind == "say":
                self.plugin_say(f"[FROM_DEVICE] The user's other device ({target}) sent this to be told here: "
                                f"{outcome.untrusted('device', text)}\nSay it in one or two natural sentences.")
            ui.write_log(f"SYS: {title or target}")
        sync_hub.on_item(_on_item)

        # One brain: a device joining is learnt at once (and said by the
        # device that has the voice); what was said on another device
        # becomes silent context here, so the talk goes on where it was.
        def _on_device(event, dev, ui=self.ui):
            who = sync_hub.describe_device(dev)
            try:
                from core import hud_cards
                card = hud_cards.device_card(event, who, sync_hub.describe_caps(dev.get("caps"))
                                             if event == "new" else "")
                if card:
                    self._show_hud_everywhere(card)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            if event == "new":
                caps = sync_hub.describe_caps(dev.get("caps"))
                ui.write_log(f"SYS: Yeni cihaz bağlandı — {who}. Yapabildikleri: {caps}.")
                if not getattr(self, "_yield_voice", False):
                    try:
                        self.plugin_say(f"[Sistem notu, kullanıcı söylemedi] Yeni cihaz bağlandı: {who}. "
                                       f"Yapabildikleri: {caps}. Kullanıcıya tek kısa cümleyle söyle.")
                    except Exception as _swallowed_exc:
                        _swallowed(_swallowed_exc)
            elif event == "online":
                ui.write_log(f"SYS: {who} bağlandı.")
            elif event == "offline":
                ui.write_log(f"SYS: {who} bağlantısı kesildi.")
        sync_hub.on_device_event(_on_device)

        self._remote_ctx = []

        def _flush_remote_context(_loop=_loop):
            # never while FRIDAY is talking here: new content would cut it off
            if not self._remote_ctx or self._is_speaking:
                return
            session = self.session
            if session is None:
                return          # the next session starts with recent_context() anyway
            turns, self._remote_ctx = self._remote_ctx[-12:], []
            note = sync_hub.remote_turns_note(turns)
            try:
                asyncio.run_coroutine_threadsafe(session.send_client_content(
                    turns={"role": "user", "parts": [{"text": note}]}, turn_complete=False), _loop)
            except Exception as exc:
                print(f"[Sync] context: {exc}")

        def _on_remote_turns(turns):
            self._remote_ctx.extend(turns)
            _flush_remote_context()
            if self._remote_ctx:          # speaking now: try again shortly
                threading.Timer(4.0, _flush_remote_context).start()
                threading.Timer(12.0, _flush_remote_context).start()
        sync_hub.on_remote_turns(_on_remote_turns)
        def _projector_alici_upkeep():
            # A while after the start and then every ten minutes: is the projector's Alıcı heard of? One that is not is put right;
            # every six hours also brought up to date. Nothing without a projector, or while it is off.
            from core import adb_control, projector_link
            time.sleep(90)
            turn = 0
            while True:
                for look in (adb_control.auto_update_receiver,) * (turn % 36 == 0) + (projector_link.tend,):
                    try:
                        if not hold.on() and (note := look()):
                            self.ui.write_log("SYS: " + note)
                    except Exception as exc:         # noqa: BLE001
                        print(f"[ADB] projeksiyon bakımı: {exc}")
                turn += 1
                time.sleep(600)
        threading.Thread(target=_projector_alici_upkeep, daemon=True, name="alici-upkeep").start()
        def _on_line(text, ok):
            self.ui.write_log("SYS: " + text)
            if not ok and not getattr(self, "_yield_voice", False):
                self.plugin_say(f"[Sistem notu, kullanıcı söylemedi] {text} Kullanıcıya tek kısa cümleyle söyle.")
        sync_hub.keep(_inject_remote, _on_line)

    async def _one_line(self) -> float | None:
        """One line, from connecting to its end. Returns how long to rest before the next one; None: none at all."""
        global LIVE_MODEL
        phase = "connecting"
        self._publish_engine_status(phase)
        self._ensure_executor()
        self.ui.set_state("INITIALISING")
        before, LIVE_MODEL = LIVE_MODEL, _gemini.live_model()          # the best one that does not rest for its quota
        model = LIVE_MODEL
        if model != before:                          # a conversation kept by one model cannot be taken up by another
            self._resume_handle = None
        resumed = self._resume_handle is not None
        if not _has_key():
            # Without a key connecting failed with a bare KeyError every few seconds and told nobody anything.
            if not getattr(self, "_no_engine_said", False):
                self._no_engine_said = True
                self.ui.write_log("SYS: Gemini anahtarı yok — Ayarlar → Zekâ → Beyinler'den ekle; anahtar olmadan konuşamam.")
            self._publish_engine_status("configuration")
            self.ui.set_state("SLEEPING")
            await asyncio.sleep(5)
            return None
        self._no_engine_said = False
        try:
            async with self._open_session(model, self._build_config()) as session, asyncio.TaskGroup() as together:
                phase = "ready"
                self._begin_conversation(session)
                self._publish_engine_status(phase)
                if resumed:
                    self.ui.write_log("SYS: Yeniden bağlandım; konuşmaya kaldığımız yerden devam.")
                await self._wake_or_sleep()
                self._tell_what_is_forbidden()
                self._reconnect_event.clear()        # what was asked for before this line is done with it
                self._start_watchers()
                self._say_again()
                for work in self._works_of_a_line():
                    together.create_task(work)
            return self._pause                       # it ended by itself: she is being closed
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:                 # noqa: BLE001 - a group of tasks ends in a BaseExceptionGroup, which "except Exception" lets through: then she was gone
            return await self._after_a_break(exc, model, resumed, was_ready=phase == "ready")
        finally:
            self.session = None

    def _begin_conversation(self, session) -> None:
        """A new line: nothing of the last one's half-done turn may come over to it."""
        send = session.send_client_content

        async def watched(*args, **kw):
            """Whoever asks something, the answer is waited for from here on."""
            provenance.sent(kw.get("turns") or (args[0] if args else None))    # somebody else's words in it are not the owner's
            result = await send(*args, **kw)
            # context-only turns (turn_complete=False, e.g. words said on another device) get no answer by design: no stall clock
            if kw.get("turn_complete", True) is not False:
                self._arm_stall()
                self._last_said_at = self._turn_open = time.monotonic()      # whoever sent it: the next note waits for its answer
            return result
        session.send_client_content = watched
        self.audio_in_queue, self.out_queue, self._turn_done_event = asyncio.Queue(maxsize=128), asyncio.Queue(maxsize=200), asyncio.Event()
        self.session, self._rx_deadline, self._turn_open, self._pending_vision = session, None, 0.0, None
        self._vision_cam_active = self._vision_close_pending = self._vision_busy = self._interrupted = self._goaway_pending = False
        self._vision_last_time = float("-inf")
        self._ready_at, self._pause = time.monotonic(), 0.0

    async def _wake_or_sleep(self) -> None:
        """Waiting for her name she begins asleep, at the first line of a run: a line that broke in the middle of a talk must not put her to sleep. And only when the ear really runs, or
        nothing would wake her."""
        first, self._connected_once = not getattr(self, "_connected_once", False), True
        if first:
            from memory.continuity import resume_text
            try:
                self.ui.show_content("Nerede kaldık", resume_text())
            except Exception as exc:                 # noqa: BLE001
                self.ui.write_log(f"SYS: Hafıza gösterilemedi: {exc}")
        ear = self._wake_enabled and await asyncio.to_thread(self._ensure_wake_detector)          # it takes seconds the first time
        if self._wake_enabled and not ear:
            self.ui.write_log("SYS: 'Hey FRIDAY' dinlenemiyor; onun yerine hep dinliyorum. Ayarlar'dan uyandırma kelimesini kapatıp açarsan yeniden kurulur.")
        by_name = bool(ear) and (first or not self._awake)
        self._awake = self._snap_detector is None and not by_name
        self.ui.set_state("LISTENING" if self._awake else "SLEEPING")
        if self._awake:
            self.ui.write_log("SYS: Buradayım, dinliyorum.")
        elif self._snap_detector is None:
            self.ui.write_log("SYS: Buradayım, uyuyorum. 'Hey FRIDAY' de, uyanayım.")

    def _tell_what_is_forbidden(self) -> None:
        """What this system lets no program do is said once in a run: there a click that never happened is reported as done, and she only looked broken."""
        if self._platform_notes_shown:
            return
        self._platform_notes_shown = True
        try:
            from core import platform_support
            for line in platform_support.describe_for_user(platform_support.detect()):
                self.ui.write_log(line)
        except Exception as exc:                     # noqa: BLE001
            _swallowed(exc)

    def _works_of_a_line(self) -> list:
        """Everything that runs as long as the line does; when one of them breaks, all end and the line is made anew."""
        works = [self._watch_reconnect(), self._watch_stall(), self._send_realtime(), self._listen_audio(), self._receive_audio(), self._play_audio(), self._run_system_monitor(),
                 self._run_sleep_watch(), *(self._guarded(watcher) for watcher in (self._watch_updates, self._watch_habits, self._watch_initiative))]
        if self._outbox:
            works.append(self._flush_outbox())
        if self._routines is not None:
            self._routines.session_started(self._awake)                     # the briefing is one of them
        else:
            works.append(self._own_schedules())
            if self._awake and not self._briefing_sent and get_brief_enabled():
                self._briefing_sent = True
                works.append(self._send_startup_briefing())
        return works

    async def _after_a_break(self, exc: BaseException, model: str, resumed: bool, was_ready: bool) -> float | None:
        """Why the line ended, and what is changed before the next one. Returns the rest before it; None: at once."""
        if (wanted := _new_line(exc)) is not None:   # nothing broke
            self._publish_engine_status("retry")
            if not wanted.keep_context:
                self._resume_handle = None
            return None
        self._publish_engine_status("error")
        why = str(exc)
        print(f"[FRIDAY] ❌ Bağlantı: {type(exc).__name__}: {why}")

        def about(*words) -> bool:
            return any(word in why.lower() for word in words)
        # Too old, or of a conversation the server has forgotten: tried again and again it would keep her from ever coming back.
        if resumed and about("resum", "handle", "invalid_argument", "not_found"):
            self._resume_handle = None
            self.ui.write_log("SYS: Önceki konuşma sürdürülemedi; yeni bir konuşma başlıyor.")
            return None
        traceback.print_exception(exc)
        if _gemini.note_live_failure(model, why):    # its quota is used up, or it is out of order: the next one speaks
            other = _gemini.live_model()
            if other != model:
                self.ui.write_log(f"SYS: Ses modeli {other.split('/')[-1]} oldu; öncekinin kotası doldu ya da sunucusu arızalı.")
            else:
                self.ui.write_log("SYS: Bütün ses modellerinin kotası dolu; yeniden deniyorum.")
                await asyncio.sleep(15)
            return None
        # The server no longer takes one of the fields it may do without: the newest go first, then the other.
        refused = about("invalid_argument", "unknown name", "unexpected keyword")
        if self._tuned_live and (refused or about("realtime_input", "media_resolution", "thinking", "transcription", "language")):
            self._tuned_live = False
            print("[FRIDAY] ince ayarlar kabul edilmedi; onlarsız bağlanıyorum")
            return None
        if self._enhanced_live and (refused or about("proactiv")):
            self._enhanced_live = False
            print("[FRIDAY] kendiliğinden susma kabul edilmedi; onsuz bağlanıyorum")
            return None
        if about("api key not valid", "1007"):
            self._publish_engine_status("configuration")
            self.ui.write_log("ERR: Gemini anahtarı geçersiz; yenisini gir.")
            self.ui.set_state("SLEEPING")
            self.ui.prompt_reconfig()
            while not self.ui.ready:                 # until he has written one
                await asyncio.sleep(1)
            return None
        if about("timeouterror", "timed out", "getaddrinfo", "cancellederror", "connectionrefusederror", "oserror", "cannot connect"):
            self._pause = min(max(getattr(self, "_pause", 0.0), 3.0) * 2, 60.0)
            self.ui.write_log("NET: İnternete ulaşamıyorum; gelince kendim bağlanırım.")
        else:
            # A line that had held and then broke is taken up at once; one that breaks every time gets a rest.
            self._pause = 0.3 if was_ready and time.monotonic() - getattr(self, "_ready_at", -1e9) > 30 else 3.0
        return self._pause


def _exit_process(code: int = 0) -> None:
    """End now. Python itself would first wait for every tool that is still at work, and the program stayed behind long after its window was closed. What the plugins want done at
    the end is done."""
    import atexit
    import os
    for last in (atexit._run_exitfuncs, *(stream.flush for stream in (sys.stdout, sys.stderr) if stream is not None)):
        try:
            last()
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
    os._exit(code)


def main():
    try:                                   # everything printed and every crash, kept on disk
        from core import logbook
        print(f"[FRIDAY] Günlük: {logbook.install()}")
    except Exception as exc:
        print(f"[FRIDAY] Günlük dosyası açılamadı: {exc}")
    # A busy worker thread keeps the interpreter for 5 ms at a time, and drawing one picture asks for it hundreds of times:
    # three busy ones left the window at one picture a second. A millisecond keeps it, and the voice, going.
    sys.setswitchinterval(0.001)
    if sys.platform == "win32":            # Windows counts such a wait in steps of 15.6 ms unless somebody asks for finer ones
        try:
            import ctypes
            ctypes.windll.winmm.timeBeginPeriod(1)
        except Exception as exc:
            _swallowed(exc)
    ui = FridayUI()
    # Observe very short-lived Qt dialogs and native console windows. This
    # never opens its own window, and makes otherwise invisible flickers
    # identifiable in FRIDAY's activity log and the local window_flash.log.
    from gui import collector
    from gui import pulse
    pulse.start(ui._app)                   # what makes the window stand still is written down (Sistem Denetimi · Akıcılık)
    collector.start(ui._app)               # before the workers begin: see there why a way could end FRIDAY
    try:
        from core.window_flash import start as start_flash_diagnostics
        start_flash_diagnostics(ui._app, ui._win, notify=ui.write_log)
    except Exception as exc:
        print(f"[window-flash] diagnostics unavailable: {type(exc).__name__}")
    from memory.continuity import recover_jobs
    from core import session_record
    try:
        recover_jobs()
        ui._jobs_recovered = True
        session_record.event("tasks", "Yarım kalan arka plan görevleri kurtarıldı", "ok", kind="startup")
    except Exception as exc:
        ui.write_log(f"SYS: Görev günlüğü okunamadı: {exc}")
        session_record.event("tasks", f"Görev günlüğü okunamadı: {exc}", "fail", kind="startup")
    from core import boot_watch
    root = Path(__file__).resolve().parent
    note = boot_watch.take_note(root)
    from core import one_home
    for said in (note, one_home.take_note()):
        if said:
            ui.write_log("SYS: " + said)
    if boot_watch.SAFE:
        ui.write_log("SYS: Son iki açılış yarıda kaldı. Bu kez güvenli açtım: eklediğin eklentiler kapalı, bilgisayarın kendi mikrofonu ve "
                     "hoparlörü kullanılıyor. Kapatıp açınca eski düzenine döner.")
        session_record.event("system", "Güvenli açılış", "warn", kind="startup")
    stayed = threading.Timer(boot_watch.STAYED, boot_watch.stayed, args=(root,))
    stayed.daemon = True
    stayed.start()

    def tidy():
        try:
            one_home.after_opening()
        except Exception as exc:                 # noqa: BLE001 - tried again at the next start
            print(f"[FRIDAY] OneDrive'daki klasör alınamadı: {type(exc).__name__}: {exc}")
    threading.Thread(target=tidy, daemon=True, name="friday-tek-klasor").start()
    running: list[FridayLive] = []               # she, once there is a key

    def runner():
        ui.wait_for_api_key()
        try:
            from memory.config_manager import protect_by_default
            note = protect_by_default()
            if note:
                ui.write_log("SYS: " + note)
        except Exception as exc:
            print(f"[FRIDAY] Anahtar koruması denetlenemedi: {type(exc).__name__}")
        running.append(FridayLive(ui))
        asyncio.run(running[0].run())

    # One goodbye for every way out: the window's ✕, "kapan", an update's restart, Windows shutting down.
    def leave():
        one_friday.stage("closing")
        for friday in running:
            friday.leave()
    ui._win.leaving.connect(leave)
    ui._app.aboutToQuit.connect(leave)
    ui._win.gone.connect(ui._app.quit)     # another window still open (the live plan) kept a FRIDAY without a face running, and talking
    from core import one_friday
    from PyQt6.QtCore import QTimer
    asked = QTimer(ui._win)
    asked.timeout.connect(lambda: one_friday.called() and ui._win.come_forward())
    asked.start(500)
    one_friday.stage("open")
    one_friday.end_the_others_soon(root, ui.write_log)
    threading.Thread(target=runner, daemon=True).start()
    session_record.event("system", "Pencere ve arayüz hazır · ses oturumu başlatılıyor", "ok", kind="startup")
    ui.run()
    session_record.phase("kapanış")

    # os._exit below bypasses Python's usual wait for non-daemon threads.
    # The Qt loop has ended, but the updater may still be replacing files.
    worker = getattr(ui._win, "_update_worker", None)
    if worker is not None:
        worker.join()

    # The window is closed: write the session summary, stop the engines, go. Whatever hangs in it does not keep her here.
    code = 75 if getattr(ui._win, "_restart_requested", False) else 0
    import os
    late = threading.Timer(15.0, os._exit, args=(code,))
    late.daemon = True
    late.start()
    for friday in running:
        try:
            friday.finish()
            session_record.event("system", "Oturum özeti kaydedildi, motorlar durduruldu", "ok", kind="shutdown")
        except Exception as e:
            print(f"[FRIDAY] finish: {e!r}")
    stayed.cancel()
    boot_watch.closed(root)
    session_record.end(code)
    _exit_process(code)

if __name__ == "__main__":
    main()
