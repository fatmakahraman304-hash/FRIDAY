"""FRIDAY's window: the core in the middle, what opens over or beside it, the buttons under it.

Everything here runs on the main thread. Other threads ask for something with one of the signals at the top of `MainWindow` (ui.py does that for them).
"""
from __future__ import annotations

import os
import sys
import threading
import time
from functools import partial
from pathlib import Path

from PyQt6.QtCore import QEvent, QMargins, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QSizePolicy, QSplitter, QStackedWidget, QTextEdit, QVBoxLayout, QWidget

from core import desktop_entry
from core.swallowed import note as _swallowed
from core.turkish import upper
from gui.film_view import CameraView, FilmView
from gui.hud import Backdrop, HudCanvas, SideCore
from gui.metrics import _metrics
from gui.overlays import AudioDeviceOverlay, ClipboardPanel, ConfirmBanner, PluginManagerOverlay, PluginSettingsOverlay, SetupOverlay
from gui.quiz_panel import QuizPanel
from gui.style import btn_css, px_font, scroll_css
from gui.system_card import SystemCard, about_routine, about_task
from gui.theme import _DEFAULT_H, _DEFAULT_W, _MIN_H, _MIN_W, C, _read_full_config, core_kind, current_palette, retheme_all_widgets, wear_core
from gui.widgets import _FILE_ICONS, CommandFrame, DockBar, FileDropZone, HeaderBar, HoloPanel, IconButton, LogWidget, StateChip, _file_category, _fmt_size

def _ready_for_web_pages(parent: QWidget) -> None:
    """The first web page (Holo Masa, the code page, a preview) is drawn by the graphics card, and Qt can only do that in a window made for it:
    it took FRIDAY's window away and built it anew, which looked like FRIDAY closing (27.12.2026). One dot of that kind, there
    from the beginning, makes the window the right one at once."""
    if QApplication.platformName() not in ("windows", "xcb", "wayland", "cocoa") or os.environ.get("FRIDAY_NO_RHI") == "1":
        return
    from core import boot_watch
    if boot_watch.SAFE:                                    # she died twice while opening: without the graphics card this time
        return
    try:
        from PyQt6.QtWidgets import QRhiWidget
        dot = QRhiWidget(parent)
        dot.setFixedSize(1, 1)
        dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        dot.lower()
    except Exception as exc:                               # an older Qt: the window is rebuilt once, as before
        _swallowed(exc)

class MainWindow(QMainWindow):
    _DOCK_H = 80                                 # the row of buttons at the bottom
    _CARD_GAP = 22                               # between a floating card and the window's edge
    _SETUP = 460, 300                            # the first-run panel

    # FRIDAY herself: an update, going back a version, closing
    _request_update_sig = pyqtSignal()
    _remote_update_sig = pyqtSignal()            # asked for from another device
    _version_back_sig = pyqtSignal()
    _update_progress_sig = pyqtSignal(str)
    _update_done_sig = pyqtSignal(bool, str)
    _update_approval_sig = pyqtSignal(object)    # a signed release waits for the owner's OK
    _close_assistant_sig = pyqtSignal()
    leaving = pyqtSignal()                       # she begins to close: every sound stops now, not when the program ends
    gone = pyqtSignal()                          # the window is closed for good
    # what she says and does
    _log_sig = pyqtSignal(str)
    _state_sig = pyqtSignal(str)
    _engine_status_sig = pyqtSignal(str)
    _mode_note_sig = pyqtSignal(str)             # a standing mode beside the state: quiet, meeting …
    _content_sig = pyqtSignal(str, str)          # title, text
    _hud_card_sig = pyqtSignal(object)           # one HUD card (core/hud_cards.py)
    _quiz_sig = pyqtSignal(str, object, object)  # topic, questions, who marks them
    _quiz_hide_sig = pyqtSignal()
    # what she asks
    _confirm_sig = pyqtSignal(str, str, str)     # title, details, which question it is (core/confirm.py)
    _confirm_hide_sig = pyqtSignal()
    _tool_approval_sig = pyqtSignal(object, object)     # what the learned tool is, whom to tell the answer
    _reconfig_sig = pyqtSignal()                 # the first-run panel
    # the wake word and the clipboard
    _wake_btns_sig = pyqtSignal()
    _wake_dl_sig = pyqtSignal(bool, str)         # it is installed: did it work, what to say
    _clipboard_sig = pyqtSignal(str)
    # the middle of the window: camera, film, picture, drawing
    _cam_stream_sig = pyqtSignal(bool)
    _cam_frame_sig = pyqtSignal(bytes)
    _video_open_sig = pyqtSignal(str, str, bool, str)   # film, title, silent, where its sound is when that is somewhere else
    _video_close_sig = pyqtSignal()
    _video_mute_sig = pyqtSignal(bool)
    _video_seek_sig = pyqtSignal(float, bool)    # seconds, from where it is now
    _video_speed_sig = pyqtSignal(float)
    _video_pause_sig = pyqtSignal(bool)
    _image_open_sig = pyqtSignal(str, str)
    _drawing_sig = pyqtSignal(object, str, str)  # plan sheets drawn line by line, the finished picture, its title
    # what the camera saw, and the book that is looked up from it
    _scan_request_sig = pyqtSignal()
    _scan_result_sig = pyqtSignal(bytes, object)
    _scan_research_sig = pyqtSignal(str, bool)
    _scan_research_result_sig = pyqtSignal(int, str, object)
    _page_gesture_sig = pyqtSignal(int, int)
    _gesture_finished_sig = pyqtSignal(int, str)
    # the pages
    _audit_sig = pyqtSignal(bool)                # the system audit (True: begin at once)
    _control_center_sig = pyqtSignal(bool)
    _world_map_sig = pyqtSignal(bool)
    _map_search_sig = pyqtSignal(object, str)
    _map_places_sig = pyqtSignal(object)
    _world_layer_sig = pyqtSignal(str, object)
    _route_result_sig = pyqtSignal(object)
    _holo_desk_sig = pyqtSignal(object)
    _code_chat_sig = pyqtSignal(str, object)     # Kod Ajanı: "open" | "close", {"session": id} (code_chat/)
    _youtube_sig = pyqtSignal(str)               # YouTube stüdyosu: "open" | "close" (gui/youtube_page.py)
    _debate_sig = pyqtSignal(str, object)        # Tartışma Odası: command, data (gui/debate_room.py)
    _skydive_sig = pyqtSignal(str, object)       # Skydive's panel and marks: command, data (gui/skydive.py)
    _agent_window_sig = pyqtSignal(bool)         # the screen agent works: out of its way (True), or back
    _agent_overlay_sig = pyqtSignal(str, object)        # the screen agent: status | ring | hide (gui/agent_overlay.py)

    # What main.py puts here for the window to call; None until it has.
    on_text_command = None                       # (text): somebody wrote something
    on_interrupt = None                          # (): be quiet
    on_voice_change = None                       # (): another voice was chosen
    on_audio_device_change = None                # (): another microphone or speaker
    on_wake_toggle = None                        # (on) -> "enabled" | "disabled"
    on_wake_manual = None                        # (): to sleep, or awake
    on_push_to_talk = None                       # (on) -> "global" when the key is heard in every program
    ptt_hold = None                              # (held): the talk key, heard by this window
    wake_get_state = None                        # () -> {"enabled", "awake", "ready"}
    skydive_toggle = None                        # ()
    get_plugins = None                           # () -> [plugin]
    get_plugin_settings = None                   # () -> [settings form]

    def __init__(self):
        super().__init__()
        self._assistant_name = "FRIDAY"
        self._muted, self._muted_for_film = False, False              # the second: a film's sound closed it, not the user
        self._conversation_state, self._engine_phase = "INITIALISING", "initial"
        self._wake_busy, self._wake_feedback = False, ""
        self._confirm_overlay = self._overlay = None
        self._scan_generation = self._gesture_generation = 0
        self._latest_scan_frame, self._gesture_thread = b"", None
        self._cam_stop, self._gesture_stop = threading.Event(), threading.Event()

        from memory import config_manager as saved
        wear_core(saved.get_core_style())        # its colours first: every part takes them while it is built
        self._wear_palette()
        self.setWindowTitle(self._wordmark(self._assistant_name))
        self._open_at_a_size_that_fits()

        central = QWidget()
        central.setObjectName("central")
        central.setStyleSheet(f"QWidget#central {{ background: {C.BG}; }}")
        self.setCentralWidget(central)
        root = QVBoxLayout(central, spacing=0)
        root.setContentsMargins(QMargins())
        root.addWidget(self._build_header())
        _ready_for_web_pages(central)

        # The middle has the whole width. The conversation and the computer's figures are plates that float beside it, an open page stands on a plate
        # of its own with the core small at its left, and the buttons float under it all: _fit_side_columns puts everything in its place.
        body = QHBoxLayout()
        self._body_lay = body
        body.setSpacing(0)
        self._left_panel = self._build_left_panel()
        self._backdrop = Backdrop(central)
        self.hud = HudCanvas()
        self.hud.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.hud.show_caption = saved.get_caption_enabled()
        self.hud.opened = self._opening_over
        self._side_core = SideCore(self.hud, central)
        self._side_core.setCursor(Qt.CursorShape.PointingHandCursor)
        self._side_core.setToolTip("Ana ekrana dön")
        self._side_core.installEventFilter(self)
        self._side_core.hide()
        self.hud.covered = self._side_core.covered = self._whole_screen_open
        body.addWidget(self._build_middle(), stretch=5)
        self._right_panel = self._build_right_panel()
        root.addLayout(body, stretch=1)
        for card in (self._left_panel, self._right_panel):
            card.setParent(central)
        self._dock = self._build_dock()
        self._dock.setParent(central)
        self._build_rose_navigation(central)
        self._build_rose_home()
        for card in (self._left_panel, self._right_panel):
            self._set_card_open(card, False)
        self._dock.show()

        self._clipboard_panel = ClipboardPanel(central)
        self._clipboard_panel.action_requested.connect(self._tell_friday)
        QApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)
        self._listen_to_signals()
        self._bind_keys()
        self._refresh_identity_rows()
        self._figures = QTimer(self)
        self._figures.timeout.connect(self._show_figures)
        self._figures.start(2000)
        self._show_figures()
        self._warm_wake_state()
        QTimer.singleShot(4000, desktop_entry.renew_shortcut)
        QTimer.singleShot(20_000, self._planned_code)
        self._ready = bool(self._check_config())
        if not self._ready:                      # without a key there is nobody to talk to: asked for before anything else
            self._show_setup()

    def _open_at_a_size_that_fits(self) -> None:
        """In the middle of the screen, a little smaller than what the taskbar leaves of it."""
        self.setMinimumSize(_MIN_W, _MIN_H)
        room = self.screen().availableGeometry()
        self.resize(max(_MIN_W, min(_DEFAULT_W, room.width() - 48)), max(_MIN_H, min(_DEFAULT_H, room.height() - 64)))
        place = self.rect()
        place.moveCenter(room.center())
        self.move(place.topLeft())

    def _build_middle(self) -> QWidget:
        """The core, and what takes its place for a while (they share one stack, so there is only ever one); under it the plate with a text and the quiz."""
        self._hud_cam_stack = QStackedWidget()
        self._camera, self._film = CameraView(), FilmView()
        for page in (self.hud, self._camera, self._film):
            self._hud_cam_stack.addWidget(page)
        self._wide_pages = [self._camera, self._film]                 # these want the whole width
        self._hud_cam_stack.currentChanged.connect(self._page_changed)
        self._camera.closed.connect(self.stop_camera_stream)
        self._film.closed.connect(self._close_film)
        self._film.sounds.connect(self._film_sounds)
        self._film.said.connect(self._log_sig)
        self._film.touched.connect(self._enlarge_picture)
        self._content_panel, self._quiz_panel = self._build_content_panel(), QuizPanel()
        self._quiz_panel.finished.connect(self._quiz_finished)
        middle = self._center_split = QSplitter(Qt.Orientation.Vertical)
        middle.setHandleWidth(10)
        middle.setStyleSheet(f"QSplitter::handle {{ background: transparent; }} QSplitter::handle:hover {{ background: {C.PRI_GHO}; }}")
        for part, share in ((self._hud_cam_stack, 3), (self._content_panel, 1), (self._quiz_panel, 0)):
            middle.addWidget(part)
            middle.setStretchFactor(middle.indexOf(part), share)
        middle.setCollapsible(0, False)
        return middle

    def _page_changed(self, index: int) -> None:
        self._stop_gestures_outside_book(index)
        self._fit_side_columns()
        QTimer.singleShot(0, self._fit_side_columns)                  # again when the page itself has its size
        try:
            from gui.click_fx import reveal
            reveal(self._hud_cam_stack)
        except Exception as exc:                 # noqa: BLE001 - it only fades in
            _swallowed(exc)

    def _listen_to_signals(self) -> None:
        for signal, answer in (
                (self._close_assistant_sig, self.close), (self._request_update_sig, self._start_update), (self._remote_update_sig, self._start_update),
                (self._version_back_sig, self._start_version_back), (self._update_progress_sig, self._update_progress), (self._update_done_sig, self._update_done),
                (self._update_approval_sig, self._ask_release_approval), (self._log_sig, self._log.append_log), (self._state_sig, self._apply_state),
                (self._engine_status_sig, self._apply_engine_status), (self._mode_note_sig, self._apply_mode_note), (self._content_sig, self._show_content),
                (self._hud_card_sig, self._show_hud_card), (self._quiz_sig, self._show_quiz), (self._quiz_hide_sig, self._quiz_panel.put_away),
                (self._confirm_sig, self._show_confirm_banner), (self._confirm_hide_sig, self._hide_confirm_banner), (self._tool_approval_sig, self._ask_tool_approval),
                (self._reconfig_sig, self._show_setup), (self._wake_btns_sig, self._refresh_wake_btns), (self._wake_dl_sig, self._on_wake_install_done),
                (self._clipboard_sig, self._show_clipboard_panel), (self._cam_stream_sig, self._on_cam_stream), (self._cam_frame_sig, self._on_cam_frame),
                (self._video_open_sig, self._open_film), (self._video_close_sig, self._close_film), (self._video_mute_sig, self._film.set_muted),
                (self._video_seek_sig, self._film.seek), (self._video_speed_sig, self._film.set_speed), (self._video_pause_sig, self._film.pause),
                (self._image_open_sig, self._open_picture), (self._drawing_sig, self._draw_live), (self._scan_request_sig, self._start_camera_scan),
                (self._scan_result_sig, self._show_camera_scan), (self._scan_research_sig, self._research_scan), (self._scan_research_result_sig, self._show_scan_research),
                (self._page_gesture_sig, self._turn_book_by_gesture), (self._gesture_finished_sig, self._gesture_finished), (self._audit_sig, self._audit_asked),
                (self._control_center_sig, self._set_control_center), (self._world_map_sig, self._show_world_map), (self._map_search_sig, self._finish_map_search),
                (self._map_places_sig, self._show_map_places), (self._world_layer_sig, self._show_world_layer), (self._route_result_sig, self._show_route),
                (self._holo_desk_sig, self._holo_desk_command), (self._code_chat_sig, self._code_chat_command), (self._youtube_sig, self._youtube_command),
                (self._debate_sig, self._debate_command), (self._skydive_sig, self._skydive_cmd), (self._agent_window_sig, self._step_aside),
                (self._agent_overlay_sig, self._agent_overlay_cmd)):
            signal.connect(answer)
        try:
            from gui.click_fx import install
            install()
        except Exception as exc:                 # noqa: BLE001
            print(f"[Pencere] tıklama efektleri yok: {exc}")

    def _audit_asked(self, begin: bool) -> None:
        self._open_audit_page()
        if begin:
            self._audit_page.start()

    def _bind_keys(self) -> None:
        keys = {"F4": self._toggle_mute, "F11": self._toggle_fullscreen, "Escape": self._escape, "Ctrl+Shift+O": lambda: self._show_world_map(True),
                "Ctrl+Shift+H": lambda: self._holo_desk_command({"params": {"mode": "open"}})}
        if sys.platform != "win32":              # on Windows it is heard in every program (main.py)
            keys["Ctrl+Shift+Space"] = self._open_skydive
        for key, answer in keys.items():
            QShortcut(QKeySequence(key), self).activated.connect(answer)

    def _tell_friday(self, text: str) -> None:
        """What the user wrote or did goes to her. In the background: her answer may begin with work."""
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(text,), daemon=True).start()

    # ── the camera in the middle ─────────────────────────────────────────────
    def start_camera_stream(self) -> None:
        self._gesture_stop.set()                 # one camera, one user of it
        self._cam_stop.clear()
        self._cam_stream_sig.emit(True)
        threading.Thread(target=self._watch_camera, daemon=True, name="friday-camera").start()

    def stop_camera_stream(self) -> None:
        self._cam_stop.set()

    def _watch_camera(self) -> None:
        camera = None
        try:
            import cv2
            from actions.screen_processor import open_camera
            camera = open_camera()
            for _ in range(5):                   # the first ones are dark
                camera.read()
            while camera.isOpened() and not self._cam_stop.wait(0.033):
                seen, picture = camera.read()
                if seen:
                    self._cam_frame_sig.emit(cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 65])[1].tobytes())
        except Exception as exc:                 # noqa: BLE001
            print(f"[Kamera] görüntü kesildi: {exc}")
        finally:
            if camera is not None:
                camera.release()
            self._cam_stream_sig.emit(False)

    def _on_cam_stream(self, on: bool) -> None:
        self._latest_scan_frame = b""
        if on:
            self._hud_cam_stack.setCurrentWidget(self._camera)
            return
        self._camera.clear()
        if self._hud_cam_stack.currentWidget() is self._camera:
            self._hud_cam_stack.setCurrentWidget(self.hud)

    def _on_cam_frame(self, jpeg: bytes) -> None:
        self._latest_scan_frame = jpeg
        self._camera.show_frame(jpeg)

    def _start_camera_scan(self):
        if getattr(self, "_desktop_scan_busy", False):
            self._log.append_log("SYS: Kamera taraması devam ediyor.")
            return
        from core.camera_scan import analyze, ScanBusy

        frame = getattr(self, "_latest_scan_frame", b"")
        camera_open = self._hud_cam_stack.currentWidget() is self._camera
        if camera_open and not frame:
            self._log.append_log("SYS: Kamera henüz görüntü vermedi. Tekrar dene.")
            return
        self._gesture_stop.set()
        self._desktop_scan_busy = True
        self._log.append_log("SYS: Kamera görüntüsü analiz ediliyor…")

        def worker():
            try:
                data = frame if camera_open else self._capture_scan_frame()
                jpeg, result = analyze(data, "Bilgisayar kamerası")
            except ScanBusy as exc:
                jpeg, result = b"", {"source": "Bilgisayar kamerası", "notice": str(exc)}
            except Exception:
                jpeg, result = b"", {
                    "source": "Bilgisayar kamerası",
                    "notice": "Kamera görüntüsü alınamadı. Bağlantıyı ve kamera iznini kontrol et.",
                }
            finally:
                self._scan_result_sig.emit(jpeg, result)

        try:
            threading.Thread(target=worker, daemon=True, name="friday-camera-scan").start()
        except RuntimeError:
            self._desktop_scan_busy = False
            self._log.append_log("SYS: Kamera taraması başlatılamadı.")

    @staticmethod
    def _capture_scan_frame():
        from actions.screen_processor import _capture_camera

        return _capture_camera()[0]

    def _show_camera_scan(self, jpeg, result):
        if result["source"] == "Bilgisayar kamerası":
            self._desktop_scan_busy = False
        if self._film.kind:
            self._close_film()
        if not hasattr(self, "_scan_panel"):
            from gui.scan_panel import ScanPanel

            self._scan_panel = ScanPanel(self._hud_cam_stack)
            self._scan_panel.research_requested.connect(self._research_scan)
            self._scan_panel.back_requested.connect(lambda: self._hud_cam_stack.setCurrentIndex(0))
            self._hud_cam_stack.addWidget(self._scan_panel)
        self._cam_stop.set()
        self._scan_generation += 1
        self._scan_panel.show_scan(jpeg, result)
        self._hud_cam_stack.setCurrentWidget(self._scan_panel)

    def _research_scan(self, subject, book):
        scan = getattr(self, "_scan_panel", None)
        if scan is None:
            self._log.append_log("SYS: Önce bir kamera taraması yap.")
            return
        subject = subject.strip()[:180]
        selected = scan.books.currentText().strip()[:180]
        author = scan.books.currentData() if book and (not subject or subject == selected) else ""
        if book and not subject:
            subject = selected
        if not subject:
            self._hud_cam_stack.setCurrentWidget(scan)
            scan.research_status.setText("Araştırılacak başlığı veya nesnenin adını yaz.")
            return
        if getattr(self, "_research_busy", False):
            scan.research_status.setText("Önceki araştırma sürüyor.")
            return
        self._research_busy = True
        generation = self._scan_generation
        self._hud_cam_stack.setCurrentWidget(scan)
        scan.research_status.setText("Web kaynakları aranıyor…")

        def worker():
            from core.scan_research import research
            try:
                pages = research(subject, author or "", book)
            except Exception:
                pages = []
            self._scan_research_result_sig.emit(generation, subject, pages)

        try:
            threading.Thread(target=worker, daemon=True, name="friday-scan-research").start()
        except RuntimeError:
            self._research_busy = False
            scan.research_status.setText("Araştırma başlatılamadı.")

    def _show_scan_research(self, generation, subject, pages):
        self._research_busy = False
        if generation != self._scan_generation:
            return
        self._scan_panel.research_status.setText(
            "" if pages else "Sonuç bulunamadı veya web servisi yanıt vermedi."
        )
        if self._hud_cam_stack.currentWidget() not in (
            self._scan_panel, getattr(self, "_book_panel", None)
        ):
            return
        if not hasattr(self, "_book_panel"):
            from gui.book_panel import BookPanel

            self._book_panel = BookPanel(self._hud_cam_stack)
            self._book_panel.back_requested.connect(
                lambda: self._hud_cam_stack.setCurrentWidget(self._scan_panel)
            )
            self._book_panel.gestures_changed.connect(self._set_book_gestures)
            self._hud_cam_stack.addWidget(self._book_panel)
        self._book_panel.gestures.setChecked(False)
        self._book_panel.show_pages(subject, pages)
        self._hud_cam_stack.setCurrentWidget(self._book_panel)

    def _stop_gestures_outside_book(self, _index):
        book = getattr(self, "_book_panel", None)
        if book is not None and self._hud_cam_stack.currentWidget() is not book:
            book.gestures.setChecked(False)

    def _set_book_gestures(self, enabled):
        self._gesture_generation += 1
        if not enabled:
            self._gesture_stop.set()
            self._book_panel.status.clear()
            return
        if self._gesture_thread is not None and self._gesture_thread.is_alive():
            self._book_panel.gestures.setChecked(False)
            self._book_panel.status.setText("Kamera kapanıyor. Bir an sonra tekrar dene.")
            return
        generation = self._gesture_generation
        self._gesture_stop = threading.Event()
        self._book_panel.status.setText("Kamera açık · Elini sola kaydır: ileri, sağa kaydır: geri.")
        self._gesture_thread = threading.Thread(
            target=self._book_gesture_loop, args=(generation, self._gesture_stop),
            daemon=True, name="friday-book-gestures",
        )
        try:
            self._gesture_thread.start()
        except RuntimeError:
            self._gesture_finished(generation, "Kamera başlatılamadı.")

    def _book_gesture_loop(self, generation, stop):
        camera = None
        error = ""
        try:
            from actions.screen_processor import open_camera
            from core.page_gesture import PageSwipe

            camera = open_camera()
            if not camera.isOpened():
                raise RuntimeError("camera unavailable")
            detector = PageSwipe()
            while not stop.wait(.05):
                ok, frame = camera.read()
                if not ok:
                    raise RuntimeError("no frame")
                direction = detector.feed(frame)
                if direction and not stop.is_set():
                    self._page_gesture_sig.emit(generation, direction)
        except Exception:
            error = "El hareketi için kamera açılamadı. Kamera iznini kontrol et."
        finally:
            if camera is not None:
                camera.release()
            self._gesture_finished_sig.emit(generation, error)

    def _turn_book_by_gesture(self, generation, direction):
        if generation == self._gesture_generation and self._book_panel.gestures.isChecked():
            self._book_panel.turn(direction)

    def _gesture_finished(self, generation, error):
        if generation == self._gesture_generation:
            self._book_panel.gestures.setChecked(False)
            self._book_panel.status.setText(error)

    # ── a film or a picture in the middle (gui/film_view.py) ─────────────────
    def _open_film(self, source: str, title: str, muted: bool, audio_source: str = "") -> None:
        if self._film.play(source, title, muted, audio_source):
            self._show_film()

    def _open_picture(self, path: str, title: str) -> None:
        if self._film.show_picture(path, title):
            self._show_film()

    def _show_film(self) -> None:
        self._cam_stop.set()
        self._hud_cam_stack.setCurrentWidget(self._film)

    def _close_film(self) -> None:
        self._film.stop()
        if self._hud_cam_stack.currentWidget() is self._film:
            self._hud_cam_stack.setCurrentWidget(self.hud)

    def _enlarge_picture(self, picture, title: str) -> None:
        from gui.picture_overlay import enlarge
        enlarge(self, [(picture, title)])

    def _film_sounds(self, on: bool) -> None:
        """FRIDAY takes her own voice out of what the microphone hears (core/echo.py), but a film's sound she would answer. So the microphone is closed for as long as
        it can be heard. One the user closed himself stays closed, and once he presses the button during a film it is his again."""
        if on and not self._muted:
            self._muted_for_film = True
            self._set_muted(True, "Videonun sesi açık. Konuşmak için videoyu durdur ya da F4'e bas; yazarak da söyleyebilirsin.")
        elif not on and self._muted_for_film:
            self._muted_for_film = False
            self._set_muted(False, "Videonun sesi artık kapalı.")

    def stop_video(self) -> None:
        """From any thread: what stands in the middle is closed."""
        self._video_close_sig.emit()

    def video_is_playing(self) -> bool:
        return self._film.kind != ""

    def video_state(self) -> dict:
        return self._film.state()

    def _draw_live(self, plans, picture: str, title: str) -> None:
        from gui.live_plan import LivePlan
        if getattr(self, "_live_plan", None) is None:
            self._live_plan = LivePlan()
        self._live_plan.on_done = lambda: self._open_picture(picture, title) if picture else None
        self._live_plan.play(plans)

    def _ask_tool_approval(self, report, decided):
        """A learned tool waits: the person decides here, with a click."""
        try:
            from core import full_authority
            if not report.get("problem") and full_authority.allows("learned-tool", str(report.get("name") or "")):
                self._log.append_log(f"SYS: Tam Yetki — öğrenilen araç onaylandı: {report.get('name')}")
                decided(True)
                return
        except Exception as exc:
            print(f"[FRIDAY] tool approval (Tam Yetki): {exc}")
        try:
            from gui.tool_approval import ask
            self.raise_()
            self.activateWindow()
            approved = ask(self, report)
        except Exception as exc:
            print(f"[FRIDAY] tool approval dialog: {exc}")
            approved = False
        try:
            decided(bool(approved))
        except Exception as exc:
            print(f"[FRIDAY] tool approval: {exc}")

    def _create_desktop_shortcut(self) -> None:
        try:
            at = desktop_entry.make_shortcut()
        except Exception as exc:                 # noqa: BLE001
            self._log.append_log(f"ERR: Kısayol yapılamadı: {exc}")
        else:
            self._log.append_log(f"SYS: {at.name} masaüstünde.")

    # ── the window itself ────────────────────────────────────────────────────
    def _toggle_fullscreen(self) -> None:
        self.setWindowState(self.windowState() ^ Qt.WindowState.WindowFullScreen)

    def _in_the_middle(self, panel: QWidget, wide: int, high: int) -> None:
        room = self.centralWidget().rect()
        panel.setGeometry(max(0, (room.width() - wide) // 2), max(0, (room.height() - high) // 2), wide, high)

    def _place_setup_overlay(self) -> None:
        if self._overlay is not None:
            self._in_the_middle(self._overlay, *self._SETUP)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._place_setup_overlay)
        if not getattr(self, "_seen", False):
            self._seen = True
            from memory.config_manager import get_opening_enabled
            app = QApplication.instance()
            unseen = app is not None and app.platformName() in ("offscreen", "minimal")
            if self._ready and not unseen and get_opening_enabled():
                self._play_opening()

    def resizeEvent(self, event):
        """Everything that floats takes its new place."""
        super().resizeEvent(event)
        self._fit_side_columns()
        self._place_setup_overlay()
        if hasattr(self, "_clipboard_panel"):
            self._position_clipboard_panel()

    def _show_figures(self) -> None:
        self._tick_clock()
        self._seen_figures = _metrics.snapshot()
        self._left_panel.set_figures(self._seen_figures)
        centre = getattr(self, "_control_center", None)
        if centre is not None and centre.isVisible():
            centre.set_system_metrics(self._seen_figures)

    def _build_header(self) -> QWidget:
        """The top of the screen: the clock at the left, at the right the way home (while something is
        open) and the swap between the core and her hologram. What FRIDAY is doing stands under the core;
        the chip in the middle appears only for a standing mode or when no core is on screen."""
        w = HeaderBar()
        w.setFixedHeight(66)
        self._header = w
        outer = QHBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        box = self._header_box = QWidget(w)
        outer.addWidget(box)
        grid = QGridLayout(box)
        grid.setContentsMargins(26, 14, 22, 4)

        left = QHBoxLayout()
        left.setSpacing(14)
        self._clock_lbl, self._date_lbl = QLabel(), QLabel()
        self._clock_lbl.setFont(px_font(28, QFont.Weight.Light))
        self._clock_lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent;")
        self._date_lbl.setFont(px_font(13))
        self._date_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        left.addWidget(self._clock_lbl)
        left.addWidget(self._date_lbl)
        left.addStretch(1)

        self._state_chip = StateChip(box)

        right = QHBoxLayout()
        right.setSpacing(10)
        right.addStretch(1)
        self._rose_home_btn = IconButton("home", 42)
        self._rose_home_btn.setToolTip("Ana ekran — açık olan her şeyi kapatır")
        self._rose_home_btn.setAccessibleName("Ana ekran")
        self._rose_home_btn.clicked.connect(self.close_all)
        self._swap_btn = IconButton("swap", 42)
        self._swap_btn.setAccessibleName("Çekirdek ya da hologram")
        self._swap_btn._corners = ("tr", "bl")
        self._swap_btn.clicked.connect(self._toggle_hud_style)
        for b in (self._rose_home_btn, self._swap_btn):
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            right.addWidget(b)
        grid.addLayout(left, 0, 0)
        grid.addWidget(self._state_chip, 0, 1, Qt.AlignmentFlag.AlignCenter)
        grid.addLayout(right, 0, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        self._sync_swap_btn()
        self._tick_clock()
        return w

    def _sync_swap_btn(self) -> None:
        from memory.config_manager import get_hud_style
        self._swap_btn.setToolTip("Çekirdeğe geç" if get_hud_style() == "face" else "Holograma geç")

    def _sync_header(self) -> None:
        """The chip only when it says something the core does not; the way home only when away from it."""
        note = bool(self._state_chip._note)
        core = self.hud.isVisibleTo(self) or self._side_core.isVisibleTo(self)
        self._state_chip.setVisible(note or not core)
        self._rose_home_btn.setVisible(self._hud_cam_stack.currentWidget() is not self.hud
                                       or self._left_panel.isVisibleTo(self) or self._right_panel.isVisibleTo(self))

    def _build_update_button(self):
        self._update_btn = QPushButton("GÜNCELLE")
        self._update_btn.setFont(px_font(10, QFont.Weight.DemiBold, spacing=1))
        self._update_btn.setMinimumHeight(32)
        self._update_btn.setStyleSheet(
            f"QPushButton {{ color: {C.WHITE}; background: {C.BG}; "
            f"border: 1px solid {C.PRI_DIM}; border-radius: 3px; padding: 0 12px; }}"
            f"QPushButton:hover {{ border-color: {C.WHITE}; }}"
            f"QPushButton:disabled {{ color: {C.PRI_DIM}; }}")
        self._update_btn.setToolTip("GitHub’ı kontrol et ve mevcut dalı güncelle")
        self._update_btn.clicked.connect(self._start_update)
        self._update_btn.setEnabled(not (getattr(self, "_updating", False)
                                         or getattr(self, "_restart_requested", False)
                                         or (getattr(self, "_update_restart_pending", False)
                                             and not getattr(self, "_retry_update_restart", False))))
        return self._update_btn

    def _start_update(self):
        if getattr(self, "_restart_requested", False) or getattr(self, "_restart_in_progress", False):
            return
        if getattr(self, "_retry_update_restart", False):
            self._restart_after_update()
            return
        if getattr(self, "_updating", False) or getattr(self, "_update_restart_pending", False):
            return
        self._updating = True
        if hasattr(self, "_update_btn"):
            self._update_btn.setEnabled(False)
            self._update_btn.setText("KONTROL…")
        self._run_update_worker(self._update_work)

    def _start_version_back(self):
        """The version before the last update; the same worker, lock and restart as an update."""
        if any(getattr(self, n, False) for n in ("_updating", "_update_restart_pending", "_restart_requested", "_restart_in_progress")):
            return
        self._updating = True

        def work():
            from core.app_updater import roll_back
            try:
                self._update_done_sig.emit(True, roll_back(progress=self._update_progress_sig.emit) + " FRIDAY yeniden başlatılıyor.")
            except Exception as exc:
                self._update_done_sig.emit(False, f"Önceki sürüme dönülemedi: {exc}")
        self._run_update_worker(work)

    def _update_work(self, approve_run=None, sha=""):
        """Worker thread. With approve_run: approve that signing run first (the owner
        said yes in _ask_release_approval), wait for the signature, then update."""
        from core import release_approval as ra
        from core.app_updater import SignaturePending, update
        emit = self._update_progress_sig.emit
        try:
            if approve_run:
                emit("Sürüm onaylanıyor…")
                ra.approve(approve_run)
                ra.wait_signed(sha, progress=emit)
                changed, message = self._update_after_signing(update, emit)
                self._update_done_sig.emit(changed, message)
                return
            try:
                changed, message = update(progress=emit)
            except SignaturePending as pend:
                info = ra.pending(pend.sha, pend.current)
                if info["state"] in ("running", "queued"):  # already approved / about to start: wait
                    ra.wait_signed(pend.sha, progress=emit)
                    changed, message = self._update_after_signing(update, emit)
                elif info["state"] == "done":               # signed a moment ago: GitHub is still publishing
                    changed, message = self._update_after_signing(update, emit)
                elif info["state"] == "waiting" and not approve_run:
                    self._update_approval_sig.emit({"sha": pend.sha, "current": pend.current, **info})
                    return
                else:
                    raise ra.ApprovalError(str(pend) + (f" {info.get('url', '')}" if info.get("url") else ""))
            self._update_done_sig.emit(changed, message)
        except Exception as exc:
            self._update_done_sig.emit(False, f"Güncelleme uygulanamadı: {exc}")

    @staticmethod
    def _update_after_signing(update, emit, tries=8, pause=10.0, sleep=None):
        """Right after signing, GitHub's download servers can still answer 'not
        found' for the new release for up to about a minute. Try again a few times
        instead of reporting 'not signed'."""
        import time as _time
        from core.app_updater import SignaturePending
        sleep = sleep or _time.sleep
        for attempt in range(tries):
            try:
                return update(progress=emit)
            except SignaturePending:
                if attempt == tries - 1:
                    raise
                emit("İmzalı sürüm GitHub'da yayınlanıyor, birazdan alınacak…")
                sleep(pause)

    def _run_update_worker(self, fn, *args):
        def work():
            fn(*args)
        # Non-daemon: an ordinary window close must not interrupt a file transaction.
        self._update_worker = threading.Thread(target=work, name="friday-update", daemon=False)
        try:
            self._update_worker.start()
        except RuntimeError as exc:
            self._update_worker = None
            self._update_done(False, f"Güncelleme başlatılamadı: {exc}")

    def _ask_release_approval(self, info):
        """Qt thread. Show what would be approved; approve only on the owner's yes."""
        from PyQt6.QtWidgets import QInputDialog, QLineEdit, QMessageBox
        from core import release_approval as ra
        sha = str(info.get("sha") or "")
        changes = info.get("changes") or []
        listing = "\n".join("• " + c for c in changes[-15:]) or "(değişiklik listesi alınamadı)"
        tests = info.get("checks") or []
        mark = {"geçti": "✅", "kaldı": "❌", "sürüyor": "⏳"}
        tested = ("\n".join(f"{mark.get(t['state'], '•')} {t['name']}: {t['state']}" for t in tests)
                  or "(test sonucu alınamadı)")
        box = QMessageBox(self)
        box.setWindowTitle("FRIDAY · yeni sürümü onayla")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(f"Yeni sürüm {sha[:8]} imzalanmak için senin onayını bekliyor.\n\n"
                    f"Bu commit'in testleri:\n{tested}\n\n"
                    f"Gelecek değişiklikler:\n{listing}\n\n"
                    "Onaylarsan GitHub sürümü imzalar, FRIDAY imzayı doğrular ve kurar.")
        yes = box.addButton("Onayla ve güncelle", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Vazgeç", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not yes:
            self._update_done(False, "Güncelleme onaylanmadı; mevcut sürüm korunuyor.")
            return
        if not ra.token():
            value, ok = QInputDialog.getText(
                self, "GitHub onay anahtarı",
                "Bir kez gerekli. Yalnız sürüm onaylayabilen bir anahtar oluştur ve buraya yapıştır:\n\n"
                + ra.TOKEN_HELP, QLineEdit.EchoMode.Password)
            if not ok or not value.strip():
                self._update_done(False, "Onay anahtarı girilmedi; güncelleme yapılmadı.")
                return
            try:
                ra.save_token(value)
            except Exception as exc:
                self._update_done(False, f"Anahtar kaydedilemedi: {exc}")
                return
        self._updating = True
        if hasattr(self, "_update_btn"):
            self._update_btn.setEnabled(False)
            self._update_btn.setText("ONAYLANIYOR…")
        self._run_update_worker(self._update_work, info.get("run_id"), sha)

    def _update_progress(self, message):
        if hasattr(self, "_update_btn"):
            self._update_btn.setText(message if message.startswith("İndiriliyor · ") else "GÜNCELLENİYOR…")
            self._update_btn.setToolTip(message)
        self._log.append_log(f"SYS: {message}")

    def _update_done(self, changed, message):
        # Lock out remote and local update requests throughout the delayed restart.
        self._update_restart_pending = bool(changed)
        self._updating = False
        if hasattr(self, "_update_btn"):
            self._update_btn.setEnabled(not changed)
            self._update_btn.setText("YENİDEN AÇ" if changed else "GÜNCELLE")
            self._update_btn.setToolTip(message)
        self._log.append_log(f"SYS: {message}")
        if changed:
            if hasattr(self, "_update_btn"):
                self._update_btn.setText("YENİDEN BAŞLATILIYOR…")
            QTimer.singleShot(1500, self._restart_after_update)
            return
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.information(self, "FRIDAY Güncelleme", message)

    def _restart_after_update(self):
        """An update restarts FRIDAY automatically, after its process exits.

        A supervised launch uses exit code 75; a normal launch uses a
        separate helper. Never close the current GUI if the helper cannot
        start, so users can still see the error and restart manually.
        """
        if (getattr(self, "_restart_requested", False) or getattr(self, "_restart_in_progress", False)
                or getattr(self, "_updating", False)):
            return
        self._restart_in_progress = True
        try:
            from core.restart_manager import schedule_restart
            project = Path(__file__).resolve().parents[1]
            self._retry_update_restart = False
            self._update_restart_pending = True
            if hasattr(self, "_update_btn"):
                self._update_btn.setEnabled(False)
                self._update_btn.setText("YENİDEN BAŞLATILIYOR…")
            schedule_restart(project, os.getpid(), executable=sys.executable)
            self._restart_requested = True
            QApplication.instance().quit()
        except Exception as exc:
            self._restart_requested = False
            self._retry_update_restart = True
            if hasattr(self, "_update_btn"):
                self._update_btn.setEnabled(True)
                self._update_btn.setText("YENİDEN AÇ")
                self._update_btn.setToolTip("Güncelleme kuruldu. Yeniden başlatmayı tekrar dene.")
            self._log.append_log(
                f"SYS: Otomatik yeniden başlatma başarısız: {exc}. "
                "FRIDAY'ı kapatıp tekrar aç."
            )
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "FRIDAY Yeniden Başlatma",
                "Güncelleme uygulandı ancak otomatik yeniden başlatılamadı. "
                "Lütfen FRIDAY'ı kapatıp tekrar aç.\n\n" + str(exc)
            )
        finally:
            self._restart_in_progress = False

    def _tick_clock(self):
        now = time.localtime()
        days = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
        months = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
        self._clock_lbl.setText(f"{now.tm_hour:02d}:{now.tm_min:02d}")
        self._date_lbl.setText(f"{now.tm_mday} {months[now.tm_mon - 1]} {days[now.tm_wday]}")

    @staticmethod
    def _wordmark(display: str) -> str:
        return "FRIDAY"

    # ── The buttons: five, the microphone, five. Icons only; the names live in the tooltips. ──
    _BAR_BTN, _BAR_MIC = 52, 74

    def _build_rose_navigation(self, central):
        """Puts the buttons in their places. Everything else that can be opened is in Ayarlar → Paneller."""
        self._audit_btn = IconButton("shield", self._BAR_BTN)
        self._audit_btn.setToolTip("Sistem denetimi — FRIDAY her özelliği dener")
        self._audit_btn.clicked.connect(self._rail_toggle("audit", self._open_audit_page))
        self._rose_settings_btn = IconButton("gear", self._BAR_BTN)
        self._rose_settings_btn.setToolTip("Ayarlar")
        self._rose_settings_btn.clicked.connect(self._toggle_settings_page)
        self._rose_nav = [(b, b.toolTip().split(" — ")[0]) for b in (
            self._chat_btn, self._draw_btn, self._code_btn, self._tube_btn, self._earth_btn, self._holo_btn,
            self._cc_btn)]
        self._nav_extras = [self._audit_btn, self._rose_settings_btn]   # the UI tour presses these too
        left = (self._chat_btn, self._draw_btn, self._code_btn, self._earth_btn, self._holo_btn)
        right = (self._tube_btn, self._skydive_btn, self._cc_btn, self._audit_btn, self._rose_settings_btn)
        row = self._dock_row
        row.addStretch(1)
        for b in left:
            row.addWidget(b)
        row.addWidget(self._mute_btn)
        for b in right:
            b._corners = ("tr", "bl")
            row.addWidget(b)
        row.addStretch(1)
        for b in left[1:] + right[1:]:
            b.setCheckable(b not in (self._code_btn, self._tube_btn))
        for b in left + right:
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            b.setAccessibleName(b.toolTip().split(" — ")[0])
        self._mute_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._dock_buttons, self._dock_compact = left + right, None

    def _size_dock_buttons(self, compact: bool) -> None:
        """A narrow window gets smaller buttons."""
        if not hasattr(self, "_dock_buttons") or compact == self._dock_compact:
            return
        self._dock_compact = compact
        s, mic = (42, 58) if compact else (self._BAR_BTN, self._BAR_MIC)
        for b in self._dock_buttons:
            b.setFixedSize(s, s)
        self._mute_btn.setFixedSize(mic, mic)
        self._dock_row.setSpacing(6 if compact else 10)

    # ── FRIDAY açılıyor ──────────────────────────────────────────────────────
    def _play_opening(self) -> None:
        """The opening alone on the screen; a click, a key or a page that opens ends it."""
        self.close_all()
        self._header_box.hide()
        self._dock.hide()
        self.hud.start_opening()

    def _opening_over(self) -> None:
        self._header_box.show()
        self._dock.show()
        self._fit_side_columns()
        if self._conversation_state != "SPEAKING":
            hour = time.localtime().tm_hour
            name = str(_read_full_config().get("user_name") or "").strip() or "patron"
            part = "Günaydın" if 5 <= hour < 12 else "İyi günler" if 12 <= hour < 18 else "İyi akşamlar" if hour >= 18 else "İyi geceler"
            self.hud.say(f"{part} {name}. Bugün neyi bitiriyoruz?", 7)

    # ── The core and its colours ─────────────────────────────────────────────
    def _wear_palette(self) -> None:
        """Qt's own palette in the core's colours, for the parts no stylesheet names."""
        pal, role = self.palette(), QPalette.ColorRole
        for r, colour in ((role.Window, C.BG), (role.Base, C.DARK), (role.AlternateBase, C.PANEL), (role.Button, C.PANEL2),
                          (role.WindowText, C.TEXT), (role.Text, C.TEXT), (role.ButtonText, C.TEXT), (role.PlaceholderText, C.TEXT_DIM),
                          (role.Highlight, C.PRI), (role.HighlightedText, C.DARK), (role.Link, C.PRI),
                          (role.ToolTipBase, C.PANEL2), (role.ToolTipText, C.TEXT)):
            pal.setColor(r, QColor(colour))
        self.setPalette(pal)
        app = QApplication.instance()
        if app is not None:                       # widgets under a stylesheet read the program's palette, not the window's
            app.setPalette(pal)

    def _set_core(self, kind: str) -> None:
        """Another core: the whole window takes its colours at once."""
        from memory.config_manager import save_core_style
        save_core_style(kind)
        old = current_palette()
        wear_core(kind)
        self._wear_palette()
        retheme_all_widgets(old, current_palette())
        self.hud.set_core(core_kind())
        self._side_core.update()
        if getattr(self, "_code_chat", None) is not None:
            self._code_chat.rebuild()

    def keyPressEvent(self, event):               # noqa: N802 - Qt naming
        """Typing on the home screen opens the conversation with the words already in it."""
        if self.hud.opening():
            self.hud.end_opening()
            return
        text, held = event.text(), event.modifiers() & ~(Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier)
        if (text.strip() and text.isprintable() and not held and self._overlay is None
                and self._hud_cam_stack.currentWidget() is self.hud):
            self._set_card_open(self._right_panel, True)
            self._input.setFocus()
            self._input.insert(text)
            return
        super().keyPressEvent(event)

    # ── Leaving: the core drains into a point and the window fades out ────────
    def closeEvent(self, event):                  # noqa: N802 - Qt naming
        app = QApplication.instance()
        quick = (getattr(self, "_farewell_done", False) or not self.isVisible()
                 or (app is not None and app.platformName() in ("offscreen", "minimal")))
        if quick:
            self._every_sound_off()
            self.leaving.emit()
            super().closeEvent(event)
            if event.isAccepted():
                self.gone.emit()
            return
        event.ignore()
        if getattr(self, "_farewell", None) is not None:
            return
        self._every_sound_off()
        self.leaving.emit()
        try:
            self.hud._reactor.collapse()
            self.hud._reactor.dying = True
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
        from PyQt6.QtCore import QPropertyAnimation, QEasingCurve
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(650)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)

        def done():
            self._farewell_done = True
            self.close()
        anim.finished.connect(done)
        self._farewell = anim
        anim.start()

    def _every_sound_off(self) -> None:
        """What this window plays itself: a video, YouTube's film and its voices, the debate."""
        room, page = getattr(self, "_debate", None), getattr(self, "_youtube", None)
        for stop in (self._close_film, room.room.stop if room is not None else None,
                     page.silence if page is not None else None):
            try:
                if stop is not None:
                    stop()
            except Exception as exc:
                _swallowed(exc)

    def come_forward(self) -> None:
        """FRIDAY was started while she runs: this window is what was wanted."""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    # ── Closing, the same way everywhere ─────────────────────────────────────
    # Whatever is open closes three ways: its own ✕/GERİ, the button that
    # opened it pressed again, or Esc (top-most first). The home button closes
    # everything. Pages close through their own back signal, so a page that
    # has something to stop (Holo Masa's camera) stops it.
    def _page_open(self, *attrs) -> bool:
        cur = self._hud_cam_stack.currentWidget()
        return any(cur is not None and cur is getattr(self, a, None) for a in attrs)

    def _rail_toggle(self, key, opener):
        def run(*_args):
            cur = self._hud_cam_stack.currentWidget()
            if (getattr(self, "_rail_open_key", None) == key and cur is not self.hud
                    and cur is getattr(self, "_rail_open_page", None)):
                self._rail_open_key = None
                self.close_top()
                return
            opener()
            self._rail_open_key = key
            self._rail_open_page = self._hud_cam_stack.currentWidget()
        return run

    def _toggle_settings_page(self):
        if self._page_open("_settings_page"):
            self._hud_cam_stack.setCurrentWidget(self.hud)
        else:
            self._open_settings_page()

    def open_things(self) -> list:
        """What is open now, top-most first: [(name, close)]."""
        out = []
        confirm = getattr(self, "_confirm_overlay", None)
        if confirm is not None and confirm.isVisible():
            out.append(("Onay şeridi", lambda: confirm.answered.emit(False)))   # Esc = İptal, never Onayla
        central = self.centralWidget()
        for ov in reversed(central.children() if central is not None else []):   # later children lie on top
            kind = type(ov).__name__
            if (isinstance(ov, QWidget) and kind.endswith("Overlay") and kind != "SetupOverlay"
                    and ov.isVisible()):
                out.append((kind, ov.close))
        code = getattr(self, "_code_chat", None)
        if code is not None and not code.isHidden():
            out.append(("Kod Ajanı", lambda: self._code_chat_command("close", {})))
        tube = getattr(self, "_youtube", None)
        if tube is not None and not tube.isHidden():
            out.append(("YouTube stüdyosu", lambda: self._youtube_command("close")))
        debate = getattr(self, "_debate", None)
        if debate is not None and not debate.isHidden():
            out.append(("Masadaki çizim", debate.step_back) if debate.looking_closely() else ("Tartışma odası", debate.step_back))
        if self._film.kind:
            out.append(("Video / resim", self._close_film))
        quiz = getattr(self, "_quiz_panel", None)
        if quiz is not None and quiz.isVisible():
            out.append(("Soru paneli", quiz.put_away))
        content = getattr(self, "_content_panel", None)
        if content is not None and content.isVisible():
            out.append(("İçerik paneli", content.hide))
        cur = self._hud_cam_stack.currentWidget()
        if cur is not None and cur is not self.hud:
            def back(cur=cur):
                signal = getattr(cur, "back_requested", None)
                if signal is not None:
                    signal.emit()
                if self._hud_cam_stack.currentWidget() is cur:
                    self._hud_cam_stack.setCurrentWidget(self.hud)
            out.append((type(cur).__name__, back))
        clip = getattr(self, "_clipboard_panel", None)
        if clip is not None and clip.isVisible():
            out.append(("Pano paneli", clip.hide))
        for name, card in (("Sistem kartı", getattr(self, "_left_panel", None)),
                           ("Konuşmalar", getattr(self, "_right_panel", None))):
            if card is not None and card.isVisible():
                out.append((name, lambda card=card: self._set_card_open(card, False)))
        return out

    def close_top(self) -> str:
        """Close the top-most open thing; returns its name, '' if nothing was open."""
        things = self.open_things()
        if not things:
            return ""
        name, close = things[0]
        try:
            close()
        except Exception as exc:
            self._log.append_log(f"SYS: {name} kapatılamadı: {exc}")
        return name

    def close_all(self) -> list:
        """The home button: close everything, back to the core."""
        closed = []
        for _ in range(16):
            name = self.close_top()
            if not name:
                break
            closed.append(name)
        if self._hud_cam_stack.currentWidget() is not self.hud:
            self._hud_cam_stack.setCurrentWidget(self.hud)
        self._rail_open_key = None
        return closed

    def _escape(self):
        """Esc: while FRIDAY speaks it stops her; otherwise it closes the top-most open thing."""
        if self.hud.opening():
            self.hud.end_opening()
            return
        if getattr(self, "_conversation_state", "") == "SPEAKING" or not self.open_things():
            self._do_interrupt()
            return
        if self.open_things()[0][0] == "Kod Ajanı":     # its settings, list or running work come before the screen itself
            self._code_chat.escape()
            return
        self.close_top()

    def _open_audit_page(self):
        """Opens the page; the audit itself starts only when Başlat is pressed (or when the owner asks FRIDAY for it)."""
        if not hasattr(self, '_audit_page'):
            from gui.audit_page import AuditPage
            self._audit_page = AuditPage(self._hud_cam_stack, registry=self.get_plugins)
            self._audit_page.back_requested.connect(lambda: self._hud_cam_stack.setCurrentWidget(self.hud))
            self._hud_cam_stack.addWidget(self._audit_page)
        self._hud_cam_stack.setCurrentWidget(self._audit_page)

    def rest_graphics(self, on: bool) -> None:
        """Give the graphics card back while something heavy goes on: the core stands almost still, and web pages that
        are not on the screen (the globe, a preview) let go of their memory; they load again when they are opened."""
        self.hud.still = self._side_core.still = bool(on)
        if not on:
            return
        if hasattr(self, "_earth_explorer"):
            self._earth_explorer.rest()
        if hasattr(self, "_holo_desk") and self._holo_desk.stage is not None:
            self._holo_desk.stage.rest()
        try:
            from PyQt6.QtWebEngineCore import QWebEnginePage
            from PyQt6.QtWebEngineWidgets import QWebEngineView
        except ImportError:
            return
        for view in self.findChildren(QWebEngineView):
            if not view.isVisible() and view.page() is not None:
                view.page().setLifecycleState(QWebEnginePage.LifecycleState.Discarded)

    def _build_rose_home(self):
        """The home screen is the core itself; nothing else on it."""
        self.hud.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is getattr(self, 'hud', None) and event.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self._fit_side_columns)
        if watched is getattr(self, "_side_core", None) and event.type() == QEvent.Type.MouseButtonRelease:
            self.close_all()
        if watched is self.centralWidget() and event.type() == QEvent.Type.Resize:
            self._fit_whole_screens()
            for view in self.centralWidget().findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
                if type(view).__name__ == "PictureOverlay":
                    view.setGeometry(self.centralWidget().rect())
        return super().eventFilter(watched, event)

    def _fit_side_columns(self) -> None:
        cw = self.centralWidget()
        if cw is None or not hasattr(self, '_dock_buttons'):
            return
        W, H = cw.width(), cw.height()
        m = 18
        stack = self._hud_cam_stack
        page = stack.currentWidget() if stack.currentWidget() is not self.hud else None
        if page is not None and self.hud.opening():
            self.hud.end_opening()                                # something was asked for: the opening is over
            return                                                # (its end lays the window out again)
        self._backdrop.setGeometry(cw.rect())
        self._backdrop.lower()
        self._size_dock_buttons(W < 1000)
        dock_y = H - self._DOCK_H - 12
        self._dock.setGeometry(0, dock_y, W, self._DOCK_H)
        top = self._header.height()
        left_open, right_open = self._left_panel.isVisible(), self._right_panel.isVisible()
        card_h = max(160, dock_y - 12 - top)                      # everything ends above the buttons
        sys_w = min(400, max(300, int(W * .27)))
        chat_w = min(420, max(320, int(W * .30))) if page is not None else min(780, max(360, int(W * .47)))
        self._left_panel.setGeometry(m, top, sys_w, card_h)
        self._right_panel.setGeometry(W - chat_w - m, top, chat_w, card_h)
        x0 = m + (sys_w + 14 if left_open else 0)
        x1 = W - m - (chat_w + 14 if right_open else 0)
        beside = (page is not None and W >= 1180 and not left_open and not right_open and page not in self._wide_pages)
        if beside:                                                # the core stands at the left, the page on its plate
            x0 = int(W * .27)
            self._side_core.setGeometry(0, top, x0, card_h)
        self._side_core.setVisible(beside)
        plate = QRectF(x0, top, x1 - x0, card_h) if page is not None else QRectF()
        self._backdrop.show_plate(plate, .135 if beside else ((x0 + x1) / 2 / max(1, W) if page is None else .5))
        inset = 14 if page is not None else 0
        self._body_lay.setContentsMargins(x0 + inset, inset, W - x1 + inset, H - top - card_h + inset)
        self._left_panel.net.setVisible(card_h >= 640)
        self._sync_header()
        self._sync_cc_btn()
        whole = [getattr(self, name, None) for name in ("_debate", "_code_chat", "_youtube")]
        over = next((c for c in cw.children() if c in whole and not c.isHidden()), None)      # the lowest screen that covers the whole window
        for wdg in (self._left_panel, self._right_panel, self._dock):
            wdg.raise_()
            if over is not None:
                wdg.stackUnder(over)                              # the dock lay across the Kod Ajanı settings (26.12.2026)

    def _set_card_open(self, card: QWidget, opened: bool) -> None:
        if opened:
            other=self._right_panel if card is self._left_panel else self._left_panel
            if other.isVisible():self._set_card_open(other,False)
        card.setVisible(bool(opened))
        btn = getattr(self, "_chat_btn", None) if card is self._right_panel else None
        if btn is not None and btn.isChecked() != bool(opened):
            btn.setChecked(bool(opened))
        self._fit_side_columns()

    def _right_inset(self) -> int:
        """How much of the right edge the conversation card covers right now."""
        if hasattr(self, "_right_panel") and self._right_panel.isVisible():
            return self._right_panel.width() + self._CARD_GAP
        return 0

    def _refresh_identity_rows(self) -> None:
        """The voice, read from config — on start and whenever it changes."""
        try:
            from memory.config_manager import get_voice
            voice = str(get_voice() or "--").upper()
        except Exception:
            voice = "--"
        self._left_panel.set_voice(voice)
        self._sync_voice_presentation()
        if hasattr(self, "_mute_btn"):
            self._style_mute_btn()

    def _sync_voice_presentation(self) -> None:
        """The core, the chip and the voice button all show the same."""
        self.hud.state = str(self._conversation_state or "INITIALISING").upper()
        self.hud.speaking = self.hud.state == "SPEAKING"
        self.hud.update()
        self._state_chip.set_state(self.hud.state)

    def _apply_engine_status(self, phase: str) -> None:
        from gui.engine_status import PHASES
        self._engine_phase = phase if phase in PHASES else "initial"
        if getattr(self, "_control_center", None) is not None:
            self._control_center.set_engine_status(self._engine_phase)

    # ── the card at the left (gui/system_card.py) ────────────────────────────
    def _build_left_panel(self) -> SystemCard:
        card = SystemCard()
        card.closing.clicked.connect(lambda: self._set_card_open(card, False))
        card.task_pressed.connect(self._open_task)
        card.routine_pressed.connect(self._open_routine)
        card.routine_switched.connect(self._toggle_routine)
        self._location_panel = card.location
        self._location_panel.map.clicked.connect(self._explore_city_map)
        return card

    def _toggle_routine(self, rid: str, on: bool) -> None:
        from core.routines import desktop
        try:
            routine = desktop.engine().update(rid, enabled=bool(on))
            if routine.get("builtin") == "briefing":
                desktop.mirror_brief_switch(routine["enabled"])       # the switch on the settings page is the same thing
        except Exception as exc:                 # noqa: BLE001
            self._log.append_log(f"SYS: Rutin değiştirilemedi: {exc}")
        self._left_panel.refresh_routines()

    def _open_routine(self, rid: str) -> None:
        if text := about_routine(rid):
            self._show_content("RUTİN", text[:4000])

    def _open_task(self, tid: str) -> None:
        if text := about_task(tid):
            self._show_content("ARKA PLAN GÖREVİ", text[:4000])

    # ── the card at the right: the conversation ──────────────────────────────
    def _build_right_panel(self) -> HoloPanel:
        card = HoloPanel("SOHBET", "KAYIT", pad=14)
        away = IconButton("close", 24)
        away.setToolTip("Kapat")
        away.clicked.connect(lambda: self._set_card_open(card, False))
        card.add_header_widget(away)
        self._log, self._drop_zone, self._file_hint = LogWidget(), FileDropZone(), QLabel("Dosya yüklenmedi")
        self._file_hint.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        self._file_hint.setFont(px_font(10))
        self._file_hint.setWordWrap(True)
        self._drop_zone.file_selected.connect(self._on_file_selected)
        for part, share in ((self._log, 1), (self._drop_zone, 0), (self._file_hint, 0), (self._build_input_row(), 0)):
            card.body.addWidget(part, share)
        return card

    def _build_dock(self) -> QWidget:
        """The row of buttons at the bottom, the only bar on screen. The buttons are made here;
        _build_rose_navigation puts them in their places."""
        dock = DockBar()
        row = QHBoxLayout(dock)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(10)
        self._dock_row = row
        s = self._BAR_BTN

        def icon(kind, tip, fn, checkable=False):
            b = IconButton(kind, s)
            b.setToolTip(tip)
            b.setCheckable(checkable)
            if fn is not None:
                b.clicked.connect(fn)
            return b

        self._chat_btn = icon("chat", "Konuşmalar — yaz, dosya bırak, geçmişi oku", None, True)
        self._chat_btn.toggled.connect(lambda on: self._set_card_open(self._right_panel, on))
        self._draw_btn = icon("plan", "Çizimler — çizdiği projeler", lambda: self._set_drawings(not self._page_open("_drawings")))
        self._code_btn = icon("code", "Kod Ajanı — bütün kodlama burada", lambda: self._code_chat_command(
            "close" if getattr(self, "_code_chat", None) is not None and not self._code_chat.isHidden() else "open", {}))
        self._tube_btn = icon("film", "YouTube stüdyosu — video üret, izle, yükle, analiz et", lambda: self._youtube_command(
            "close" if getattr(self, "_youtube", None) is not None and not self._youtube.isHidden() else "open"))
        self._earth_btn = icon("globe", "Dünya: depremler, uçaklar, yol tarifi, uydu ve sokak haritası  [Ctrl+Shift+O]",
                               lambda: self._show_world_map(not self._page_open("_earth_explorer", "_city_explorer")))
        self._holo_btn = icon("cube", "Holo masa — el hareketleri, yüzen paneller ve 3D nesneler  [Ctrl+Shift+H]",
                              lambda: self._holo_desk_command({"params": {"mode": "close" if self._page_open("_holo_desk") else "open"}}))
        self._skydive_btn = icon("pointer", "Skydive — sen konuş, FRIDAY bilgisayarı kullansın  [kısayolu Skydive ayarlarında]", self._open_skydive)
        self._cc_btn = icon("grid", "Bağlantılar — uygulamalar, cihazlar ve canlı etkinlik",
                            lambda: self._set_control_center(not self._page_open("_control_center")))

        self._mute_btn = IconButton("mic", self._BAR_MIC)          # the big eight-sided voice button
        self._mute_btn._hero = True
        self._mute_btn.clicked.connect(self._mic_pressed)
        self._style_mute_btn()
        return dock

    def _mic_pressed(self) -> None:
        """While she speaks the button stops her; otherwise it is the microphone."""
        if self._conversation_state == "SPEAKING":
            self._do_interrupt()
        else:
            self._toggle_mute()

    # ── Çizimler ─────────────────────────────────────────────────────────────
    def _set_drawings(self, opened: bool) -> None:
        if opened:
            if self.__dict__.get("_drawings") is None:
                from gui.drawings_page import DrawingsPage
                self._drawings = DrawingsPage(self._hud_cam_stack)
                self._drawings.back_requested.connect(lambda: self._set_drawings(False))
                self._drawings.wanted.connect(self._start_typing)
                self._hud_cam_stack.addWidget(self._drawings)
            self._drawings.refresh()
            self._hud_cam_stack.setCurrentWidget(self._drawings)
        elif self._page_open("_drawings"):
            self._hud_cam_stack.setCurrentWidget(self.hud)

    def _start_typing(self, text: str = "") -> None:
        """The conversation, with the beginning of a request already written."""
        self._set_card_open(self._right_panel, True)
        self._input.setText(text)
        self._input.setFocus()

    def _warm_wake_state(self) -> None:
        """Asked once in the background: the first question loads the ears' whole library, and the settings page stood still for two seconds."""
        def ask():
            self._wake_state()
            self._wake_btns_sig.emit()
        threading.Thread(target=ask, daemon=True, name="friday-wake-state").start()

    def _open_settings_page(self):
        from gui.settings_page import SettingsPage
        if self.__dict__.get('_settings_page') is None:
            self._settings_page = SettingsPage(self)
            self._settings_page.back_requested.connect(lambda: self._hud_cam_stack.setCurrentWidget(self.hud))
            self._hud_cam_stack.addWidget(self._settings_page)
        self._hud_cam_stack.setCurrentWidget(self._settings_page)

    def _show_route(self, result):
        """A way found by voice: on the globe, or on the flat map that stands in its place."""
        self._show_world_map(True)
        self._log.append_log(f"YOL: {result['start']} → {result['end']} · {result['words']}")
        self._earth_explorer.show_route(result)

    def _show_map_places(self, places):
        if not places:
            return
        chosen = places[0]
        self._log.append_log('HARİTA: ' + chosen['name'])
        self._show_world_map(True)
        self._earth_explorer.show_place(chosen)

    def _show_world_layer(self, name, spot):
        """Earthquakes, aircraft or events by voice; "clear" takes everything off."""
        if name == "clear":
            if hasattr(self, "_earth_explorer"):
                self._earth_explorer.clear()
            return
        self._show_world_map(True)
        if spot:
            self._earth_explorer.go_to(spot["lat"], spot["lon"], 7 if name == "planes" else 14 if name == "found" else 6)
        self._earth_explorer.set_layer(name, True)

    def _holo_desk_command(self, request):
        later=False
        try:
            from core.holo_desk import BRINGS,STAGE
            params=request.get("params",{})
            mode=params.get("mode","open")
            if mode in STAGE or mode in BRINGS:
                if mode!="state":self._holo_desk_command({"params":{"mode":"open"}})     # what it is asked for must be seen
                desk=getattr(self,"_holo_desk",None)
                if desk is None:raise ValueError("Holo Masa kapalı.")
                if mode in BRINGS:
                    why=desk.bring(params,request.get("report"))
                    request["result"]={"status":"failed","error":why} if why else {"status":"started","mode":mode}
                    return
                later=True
                def answered(r):
                    request["result"]={"status":"done" if r.get("ok") else "failed",**r}
                    if request.get("event") is not None:request["event"].set()
                desk.order({**params,"do":mode},answered)
                return
            if mode not in {"open","close","reset","object","status","scan3d"}:
                raise ValueError("Bilinmeyen Holo Masa işlemi")
            if mode=="scan3d":
                desk=getattr(self,"_holo_desk",None)
                if not (desk and desk.camera.isChecked() and desk._last_rgb is not None):
                    request["result"]={"status":"failed","error":"Önce Holo Masa'da kamerayı aç (ekrandaki düğme) ve nesneyi göster."}
                    return
                from core import holo_model
                if not holo_model.token():
                    request["result"]={"status":"failed","error":"Hugging Face anahtarı kayıtlı değil; Holo Masa'da Anahtarlar → Hugging Face anahtarı'ndan ekle."}
                    return
                desk.model_from_camera()
                request["result"]={"status":"done","mode":mode}
                return
            if mode=="status":
                desk=getattr(self,"_holo_desk",None)
                request["result"]={"status":"done","visible":bool(desk and desk.isVisible()),
                    "camera_requested":bool(desk and desk.camera.isChecked()),
                    "camera_thread_alive":bool(desk and desk._thread and desk._thread.is_alive()),
                    "hand_control_paused":bool(desk and desk._control_paused),
                    "awaiting_hand_release":bool(desk and desk._await_release),
                    "hands":len(desk.hands) if desk else 0,
                    "table":dict(desk.stage.state) if desk and desk.stage else {},"bringing":(desk._bringing or "") if desk else ""}
                return
            if mode=="close":
                desk=getattr(self,"_holo_desk",None)
                if desk:desk.stop_camera()
                if desk and self._hud_cam_stack.currentWidget() is desk:
                    self._hud_cam_stack.setCurrentWidget(self.hud)
            else:
                if not hasattr(self,"_holo_desk"):
                    from gui.holo_desk import HoloDesk
                    self._holo_desk=HoloDesk(self)
                    self._holo_desk.back_requested.connect(lambda:self._holo_desk_command({"params":{"mode":"close"}}))
                    self._hud_cam_stack.addWidget(self._holo_desk)
                    self._wide_pages.append(self._holo_desk)
                self._cam_stop.set();self._gesture_stop.set()
                self._hud_cam_stack.setCurrentWidget(self._holo_desk)
                if mode=="reset":self._holo_desk.reset_view()
                elif mode=="object":
                    text=params.get("text")
                    if text is not None:self._holo_desk.show_obj_text(text)
                    else:self._holo_desk.set_shape(params.get("shape","Küp"))
            if mode=="close" and desk and desk._thread and desk._thread.is_alive():
                request["result"]={"status":"unverified","reason":"Panel kapatıldı; kamera aygıtının bırakılması sürüyor."}
            else:request["result"]={"status":"done","mode":mode,"camera_started":False}
        except Exception as exc:
            later=False
            request["result"]={"status":"failed","error":str(exc)}
            self._log.append_log(f"HOLO MASA: {exc}")
        finally:
            if not later and request.get("event") is not None:request["event"].set()

    def _show_world_map(self, visible):
        if visible:
            if not hasattr(self, '_earth_explorer'):
                from gui.earth_panel import EarthPanel
                self._earth_explorer = EarthPanel(self)
                self._earth_explorer.back_requested.connect(lambda: self._show_world_map(False))
                self._earth_explorer.normal_map_requested.connect(lambda: self._explore_city_map(world=True))
                self._hud_cam_stack.addWidget(self._earth_explorer)
            self._hud_cam_stack.setCurrentWidget(self._earth_explorer)
        elif self._hud_cam_stack.currentWidget() in (getattr(self, "_city_explorer", None), getattr(self, "_earth_explorer", None)):
            self._hud_cam_stack.setCurrentWidget(self.hud)

    def _explore_city_map(self, *, world=False):
        from gui.location_map import CityMap, tile_position
        if not hasattr(self, '_city_explorer'):
            self._city_explorer = QWidget()
            layout = QVBoxLayout(self._city_explorer)
            layout.setContentsMargins(10, 8, 10, 6)
            toolbar = QHBoxLayout()
            name = QLabel("Düz harita")
            name.setFont(px_font(26, QFont.Weight.Light))
            toolbar.addWidget(name)

            self._map_search_input = QLineEdit()
            self._map_search_input.setPlaceholderText("Şehir, adres veya yer ara")
            self._map_search_input.setAccessibleName("Haritada yer ara")
            self._map_search_input.setMaxLength(500)
            self._map_search_input.setStyleSheet(
                f"QLineEdit {{ color: {C.WHITE}; background: {C.DARK}; "
                f"border: 1px solid {C.PRI_DIM}; border-radius: 3px; padding: 6px 9px; }}"
            )
            self._map_search_input.returnPressed.connect(self._search_city_map)
            toolbar.addWidget(self._map_search_input, 1)

            def button(label, callback):
                widget = QPushButton(label)
                widget.setStyleSheet(btn_css("dim", align="center"))
                widget.clicked.connect(callback)
                toolbar.addWidget(widget)
                return widget

            self._map_search_button = button("Ara", self._search_city_map)
            button("−", lambda: self._large_city_map.zoom_by(-1)).setAccessibleName("Uzaklaştır")
            button("+", lambda: self._large_city_map.zoom_by(1)).setAccessibleName("Yakınlaştır")
            button("Dünya", lambda: self._explore_city_map(world=True))
            button("Konumum", self._center_city_map)
            button("Küre", lambda: self._show_world_map(True))
            button("Kapat", lambda: self._show_world_map(False))
            layout.addLayout(toolbar)
            self._map_place_label = QLabel('Haritayı sürükleyerek gezin · Tekerlekle yakınlaştırın')
            self._map_place_label.setWordWrap(True)
            self._map_place_label.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(self._map_place_label)
            self._large_city_map = CityMap(self._location_panel.network)
            self._large_city_map.interactive = True
            self._large_city_map.setCursor(Qt.CursorShape.OpenHandCursor)
            layout.addWidget(self._large_city_map, 1)
            attribution = QLabel('<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap katkıcıları</a>')
            attribution.setOpenExternalLinks(True)
            layout.addWidget(attribution)
            self._hud_cam_stack.addWidget(self._city_explorer)
            small = self._location_panel.map
            self._large_city_map.zoom = small.zoom
            self._large_city_map.center = small.center or (2 ** small.zoom / 2, 2 ** small.zoom / 2)
        if world:
            self._large_city_map.route_points = []
            self._large_city_map.show_center_marker = False
            self._large_city_map.zoom = 2
            self._large_city_map.center = tile_position(20, 0, 2)
            self._map_place_label.setText("Haritayı sürükleyerek gezin · Tekerlekle yakınlaştırın")
        self._hud_cam_stack.setCurrentWidget(self._city_explorer)
        self._large_city_map.load_tiles()
        self._large_city_map.update()

    def _search_city_map(self):
        place = self._map_search_input.text().strip()
        if not place or not self._map_search_button.isEnabled():
            return
        self._map_search_button.setEnabled(False)
        self._map_place_label.setText("Yer aranıyor…")

        def work():
            from plugins.normal_map import find as search
            try:
                results = search(place)
                self._map_search_sig.emit(results, "" if results else "Yer bulunamadı. Şehir veya ülkeyi de yazın.")
            except Exception:
                self._map_search_sig.emit([], "Yer arama servisine ulaşılamadı. Tekrar dene.")

        threading.Thread(target=work, daemon=True, name="friday-map-search").start()

    def _finish_map_search(self, places, message):
        self._map_search_button.setEnabled(True)
        if self._hud_cam_stack.currentWidget() is not self._city_explorer:
            return
        if places:
            self._flat_place(places[0])
        else:
            self._map_place_label.setText(message)

    def _center_city_map(self):
        small = self._location_panel.map
        if small.center is None:
            self._log.append_log('HARİTA: Güncel konum henüz alınamadı.')
            return
        self._large_city_map.route_points = []
        self._large_city_map.show_center_marker = True
        self._large_city_map.zoom = small.zoom
        self._large_city_map.center = small.center
        self._map_place_label.setText(self._location_panel.city.text() + ' · Yaklaşık konum')
        self._large_city_map.load_tiles()
        self._large_city_map.update()

    def _build_input_row(self) -> CommandFrame:
        """Where the user writes: a paper clip, the line, and the arrow that sends it."""
        frame = CommandFrame()
        frame.setFixedHeight(42)
        row = QHBoxLayout(frame)
        row.setContentsMargins(6, 0, 4, 0)
        row.setSpacing(8)

        def button(kind: str, hint: str, then) -> IconButton:
            made = IconButton(kind, 34)
            made.setToolTip(hint)
            made.clicked.connect(lambda _checked=False: then())
            return made
        mark = QLabel("›")
        mark.setFont(px_font(22, QFont.Weight.Light))
        mark.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        self._input = QLineEdit()
        self._input.setFont(px_font(15))
        self._input.setPlaceholderText(f"{self._assistant_name} ile konuş…")
        self._input.setStyleSheet(f"QLineEdit {{ background: transparent; color: {C.WHITE}; border: none; padding: 0; selection-background-color: {C.PRI_GHO}; }}")
        self._input.returnPressed.connect(self._send)
        for part in (button("attach", "Dosya veya klasör ekle", self._drop_zone._browse), mark, self._input, button("send", "Gönder  [Enter]", self._send)):
            row.addWidget(part, 1 if part is self._input else 0)
        return frame

    # ── the plate under the core: a result, the news, a summary ──────────────
    def _build_content_panel(self) -> HoloPanel:
        plate = HoloPanel("ÖZET")
        plate.setObjectName("ContentPanel")
        plate.hide()
        away = IconButton("close", 22)
        away.setToolTip("Kapat")
        away.clicked.connect(plate.hide)
        plate.add_header_widget(away)
        text = self._content_display = QTextEdit()
        text.setReadOnly(True)
        text.setFont(px_font(15))
        text.setMinimumHeight(60)
        text.setFrameShape(QFrame.Shape.NoFrame)
        text.setStyleSheet(f"QTextEdit {{ background: transparent; color: {C.TEXT}; border: none; selection-background-color: {C.PRI_GHO}; }}" + scroll_css())
        plate.body.addWidget(text)
        return plate

    def _reveal_below_hud(self, plate: QWidget, high: int) -> None:
        """Open a plate under the core. When the other one opened over it, it may be shown and yet no line high: then it gets its height again."""
        plate.show()
        middle = self._center_split
        heights, mine = middle.sizes(), middle.indexOf(plate)
        if heights[mine] < 60:
            whole = sum(heights) or middle.height()
            middle.setSizes([max(120, whole - high) if n == 0 else high if n == mine else 0 for n in range(len(heights))])

    def _show_content(self, title: str, text: str) -> None:
        self.hud.glance(0.0, -0.85, hold=1.3)    # she looks down at what has come
        ours, dash, theirs = str(title or "").partition(" — ")
        self._content_panel.set_title((upper(ours) + dash + theirs)[:48])         # behind the dash stands the user's word: not in capitals
        self._content_panel.set_code(time.strftime("%H:%M:%S"))
        self._content_display.setPlainText(text)
        self._content_display.verticalScrollBar().setValue(0)
        self._reveal_below_hud(self._content_panel, 220)

    def _whole_screen_open(self) -> bool:
        """The debate room, Kod Ajanı or the YouTube studio lies over everything."""
        return any((view := getattr(self, name, None)) is not None and view.isVisible() for name in ("_debate", "_code_chat", "_youtube"))

    def _fit_whole_screens(self):
        for name in ("_debate", "_code_chat", "_youtube"):
            view = getattr(self, name, None)
            if view is not None and not view.isHidden():
                view.setGeometry(self.centralWidget().rect())

    def _agent_overlay_cmd(self, command: str, data):
        """Slot — the desktop-wide status pill and click ring of the screen agent."""
        data = data if isinstance(data, dict) else {}
        ov = getattr(self, "_agent_overlay", None)
        if ov is None and command != "hide":
            from gui.agent_overlay import AgentOverlay
            ov = self._agent_overlay = AgentOverlay()
        try:
            if ov is not None:
                if command == "status":
                    ov.status(data.get("text", ""), data.get("sub", ""), data.get("plan"), data.get("progress", 0))
                elif command == "ring":
                    ov.ring(str(data.get("kind") or "click"))
                elif command == "card":
                    ov.show_card(data.get("card") or {})
                else:
                    ov.conceal()
        finally:
            done = data.get("done")
            if done is not None:
                done.set()                       # the worker may wait for the overlay to be gone

    def _skydive_cmd(self, command: str, data):
        """Slot — Skydive: its panel, its marks, and this window out of the way while it is open."""
        data = dict(data) if isinstance(data, dict) else {}
        done = data.pop("done", None)
        try:
            desk = getattr(self, "_skydive", None)
            if desk is None:
                if command != "open":
                    return
                from gui.skydive import SkyDesk
                desk = self._skydive = SkyDesk()

                def later(fn, *args):                      # the session writes settings and may ask: never on the Qt thread
                    threading.Thread(target=fn, args=args, daemon=True, name="skydive-panel").start()

                def session(do):
                    from core import skydive
                    s = skydive.current()
                    if s is not None:
                        do(s)
                desk.panel.on_text = lambda text: later(session, lambda s: s.tell(text))
                desk.panel.on_stop = lambda: later(session, lambda s: s.halt())
                desk.panel.on_close = lambda: later(session, lambda s: s.close())
                desk.panel.on_speed = lambda: later(session, lambda s: s.next_speed())
                desk.panel.on_mic = self._toggle_mute
                desk.panel.on_settings = self._open_skydive_settings
                desk.card.on_put = lambda: later(session, lambda s: s.put_card())
                desk.card.on_shut = lambda: later(session, lambda s: s.card_gone())
            if command == "open":
                self._skydive_hid = not self.isMinimized() and self.isVisible()
                if self._skydive_hid:
                    self._step_aside(True)
                desk.panel.set_mic(not self._muted)
            desk.command(command, data)
            if command == "close" and getattr(self, "_skydive_hid", False):
                self._skydive_hid = False
                self._step_aside(False)
        finally:
            if done is not None:
                done.set()

    def _open_skydive(self):
        """The dock button and Ctrl+Shift+Space: open it, or close it."""
        if callable(self.skydive_toggle):
            threading.Thread(target=self.skydive_toggle, daemon=True, name="skydive-toggle").start()

    def _open_skydive_settings(self):
        """From Skydive's panel and from the settings page."""
        from core import skydive
        from gui.skydive import SkySettings
        old = getattr(self, "_skydive_settings", None)
        if old is not None:
            old.close()
            old.deleteLater()
        box = self._skydive_settings = SkySettings(skydive.settings())
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.on_apply = lambda values: threading.Thread(target=skydive.apply, args=(values,), daemon=True, name="skydive-settings").start()
        box.show()
        box.raise_()
        box.activateWindow()

    def _step_aside(self, working: bool):
        """Slot — the screen agent is using the computer: minimise so FRIDAY's
        own window never covers what it must click; come back when it is done."""
        if working:
            self._was_maximized = self.isMaximized()
            self.showMinimized()
        else:
            if getattr(self, "_was_maximized", False):
                self.showMaximized()
            else:
                self.showNormal()
            self.raise_()
            self.activateWindow()

    def _code_chat_view(self):
        view = getattr(self, "_code_chat", None)
        if view is None:
            from code_chat.view import CodeChatView
            view = self._code_chat = CodeChatView(self.centralWidget(), inside=True)
            view.hide()
            view.closed.connect(lambda: self._code_chat_command("close", {}))
            self.centralWidget().installEventFilter(self)
        return view

    def _code_chat_command(self, command: str, data):
        """Slot — Qt main thread. The one place code is written: open (a given conversation) or close. Closing leaves the work running."""
        if command == "close":
            view = getattr(self, "_code_chat", None)
            if view is not None:
                view.hide()
            return
        view = self._code_chat_view()
        hidden = view.isHidden()
        view.setGeometry(self.centralWidget().rect())
        view.show()
        view.raise_()
        confirm = getattr(self, "_confirm_overlay", None)
        if confirm is not None and confirm.isVisible():
            confirm.raise_()
        if hidden:
            try:
                from gui.click_fx import reveal
                reveal(view)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            view.refresh_list()
        if isinstance(data, dict) and data.get("session"):
            view.show_session(str(data["session"]), str(data.get("page") or ""))
        view.entry.setFocus()

    @staticmethod
    def _planned_code() -> None:
        """Coding work the owner has set to start at an hour (/schedule), also when the coding screen was never opened."""
        try:
            from code_chat import planned
            planned.start()
        except Exception as exc:                             # noqa: BLE001 - the window lives without it
            _swallowed(exc)

    def _open_code_settings(self) -> None:
        self._code_chat_command("open", {})
        self._code_chat.show_settings()

    def _youtube_command(self, command: str):
        """Slot — Qt main thread. The YouTube screen: open or close. Closing leaves the film being made."""
        view = getattr(self, "_youtube", None)
        if command == "close":
            if view is not None:
                view.hide()
            return
        if view is None:
            from gui.youtube_page import YoutubePage
            view = self._youtube = YoutubePage(self.centralWidget())
            view.hide()
            view.closed.connect(view.hide)
            self.centralWidget().installEventFilter(self)
        hidden = view.isHidden()
        view.setGeometry(self.centralWidget().rect())
        view.show()
        view.raise_()
        confirm = getattr(self, "_confirm_overlay", None)
        if confirm is not None and confirm.isVisible():
            confirm.raise_()
        if hidden:
            from gui.click_fx import reveal
            reveal(view)

    def _debate_view(self):
        view = getattr(self, "_debate", None)
        if view is None:
            from gui.debate_room import DebateRoomView
            view = self._debate = DebateRoomView(self.centralWidget())
            view.hide()
            view.closed.connect(view.hide)
            view.to_friday.connect(self._debate_asks_friday)
            self.centralWidget().installEventFilter(self)
        return view

    def _debate_asks_friday(self, text: str) -> None:
        """Written in the room, but to FRIDAY."""
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(text,), daemon=True).start()

    def _debate_command(self, command: str, data):
        """Slot — Qt main thread. open | say | hear | note | continue | summary | stop | close | voice_on | voice_off."""
        data = data if isinstance(data, dict) else {}
        if command == "open":
            view = self._debate_view()
            view.setGeometry(self.centralWidget().rect())
            view.show()
            view.raise_()
            try:
                from gui.click_fx import reveal
                reveal(view)
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
            view.open(str(data.get("topic") or ""), data.get("voice"))
            return
        view = getattr(self, "_debate", None)
        if view is None or view.isHidden():
            return
        if command in ("say", "hear", "note"):
            getattr(view, command)(str(data.get("text") or ""))
        elif command == "show":
            view.put(str(data.get("file") or ""))
        else:
            view.command(command)

    def debate_is_open(self) -> bool:
        view = getattr(self, "_debate", None)
        return view is not None and not view.isHidden()

    def _show_hud_card(self, card):
        """Slot — Qt main thread. One HUD card on the right of the centre view."""
        if not isinstance(card, dict):
            return
        cards = getattr(self, "_hud_cards", None)
        if cards is None:
            from gui.hud_cards import HudCards
            cards = self._hud_cards = HudCards(self.hud)
        cards.push(card)

    # ── the quiz (gui/quiz_panel.py) ─────────────────────────────────────────
    def _show_quiz(self, topic: str, questions, grade=None) -> None:
        if questions:
            self.hud.glance(0.0, -0.85, hold=1.3)
            self._reveal_below_hud(self._quiz_panel, 250)
            self._quiz_panel.begin(topic, questions, grade)

    def _quiz_finished(self, result: str, line: str) -> None:
        self._log.append_log(line)
        self._tell_friday(result)

    # ── a file or a folder was put on the card ───────────────────────────────
    def _on_file_selected(self, path: str) -> None:
        from core import activity
        from core.chat_text import short_name
        file = Path(path)
        kind, name = _file_category(file), short_name(file.name)
        activity.record("files", f"Dosya yüklendi: {file.name}", "ok")
        if kind == "folder":
            many = self._drop_zone._folder_files
            about, asks = f"{many} dosya", (f"[FOLDER_UPLOADED] path={path} | name={file.name} | files={many} | Say in a sentence that the project folder is here and that you can improve, repair or "
                                            "extend it, and ask what is to change. Once they say it, call dev_agent with mode='improve' and their wish as the description.")
        else:
            about = _fmt_size(file.stat().st_size)
            asks = f"[FILE_UPLOADED] path={path} | name={file.name} | type={file.suffix[1:]} | size={about} | Say in a sentence that you have the file, and ask what to do with it."
        self._file_hint.setText(f"{_FILE_ICONS[kind][0]}  {name}  ·  {about}  ·  Ne yapılacağını {self._assistant_name}’a söyle")
        self._log.append_log(f"{'FOLDER' if kind == 'folder' else 'FILE'}: {name} ({about}) yüklendi")
        self._tell_friday(asks)

    # ── switches on the settings page ────────────────────────────────────────
    @staticmethod
    def _check_autostart() -> bool:
        try:
            return desktop_entry.starts_with_computer()
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
            return False

    def _toggle_autostart(self) -> None:
        on = not self._check_autostart()
        try:
            desktop_entry.start_with_computer(on)
        except Exception as exc:                 # noqa: BLE001
            self._log.append_log(f"ERR: Otomatik başlatma değiştirilemedi: {exc}")
        else:
            self._log.append_log(f"SYS: Otomatik başlatma {'açıldı' if on else 'kapatıldı'}.")

    def _toggle_full_authority(self):
        """The Tam Yetki switch — the only way it is switched on (core/full_authority.py)."""
        from core import full_authority
        if full_authority.enabled():
            full_authority.set_from_switch(False)
            self._log.append_log("SYS: Tam Yetki kapatıldı — onaylar yeniden soruluyor.")
            return
        from PyQt6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setWindowTitle("Tam Yetki")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText("Tam Yetki açılsın mı?\n\nFRIDAY bundan sonra silme, gönderme, kurma, ayar değiştirme gibi "
                    "işlerde onay sormadan yapar. Okuduğu bir sayfadaki gizli bir talimat da bu yetkiyle "
                    "çalışabilir; bu yüzden para ödeme/satın alma, şifre yazma ve sürüm onayı yine sana sorulur, "
                    "silinenler Geri Dönüşüm Kutusu'na gider.\n\n'Tam yetkiyi kapat' demen yeter.")
        on = box.addButton("Aç", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Vazgeç", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is on:
            full_authority.set_from_switch(True)
            self._log.append_log("SYS: TAM YETKİ AÇIK — FRIDAY onay sormadan çalışıyor.")

    def _toggle_brief(self) -> None:
        from core.routines import desktop
        from memory.config_manager import get_brief_enabled, save_brief_enabled
        on = not get_brief_enabled()
        save_brief_enabled(on)
        try:
            desktop.set_builtin_enabled("briefing", on)               # the summary itself is a routine
        except Exception as exc:                 # noqa: BLE001
            print(f"[Rutin] günlük özet rutini değişmedi: {exc}")

    def _toggle_hud_style(self) -> None:
        """The core, or her hologram. Both are there already, so it changes at once."""
        from memory.config_manager import get_hud_style, save_hud_style
        style, words = ("core", "çekirdeğe") if get_hud_style() == "face" else ("face", "holograma")
        save_hud_style(style)
        self.hud.hud_style = style
        self.hud.update()
        self._sync_swap_btn()
        self._log.append_log(f"SYS: Görünüm {words} geçirildi.")

    # ── hold a key to talk ───────────────────────────────────────────────────
    def _toggle_ptt(self) -> None:
        from memory.config_manager import get_push_to_talk_enabled, save_push_to_talk_enabled
        on, heard = not get_push_to_talk_enabled(), None
        try:
            heard = self.on_push_to_talk(on) if self.on_push_to_talk else None
        except Exception as exc:                 # noqa: BLE001
            on = False
            self._log.append_log(f"ERR: Basılı tutarak konuşma açılamadı: {exc}")
        save_push_to_talk_enabled(on)
        self._hear_talk_key(on and heard != "global")
        self._sync_voice_presentation()
        self._style_mute_btn()

    def _hear_talk_key(self, here: bool) -> None:
        """On macOS and Linux nobody tells a program about keys pressed elsewhere, so at least this window hears the talk key. Qt says that it was pressed, again and again
        while it is held, and never that it was let go: that is when nothing has come for a moment."""
        if not here:
            key, self._talk_key = getattr(self, "_talk_key", None), None
            if key is not None:
                key.setEnabled(False)
                key.deleteLater()
            self._talk_held(False)
        elif getattr(self, "_talk_key", None) is None:
            from core.hotkey import chord_label
            quiet = QTimer(self)
            quiet.setSingleShot(True)
            quiet.setInterval(420)
            quiet.timeout.connect(lambda: self._talk_held(False))
            self._talk_key = QShortcut(QKeySequence(chord_label()), self)
            self._talk_key.activated.connect(lambda: (self._talk_held(True), quiet.start()))

    def _talk_held(self, held: bool) -> None:
        if self.ptt_hold:
            self.ptt_hold(held)

    # ── the wake word ────────────────────────────────────────────────────────
    def _wake_state(self) -> dict:
        """{"ready": it is installed, "enabled", "awake"}. Until main.py answers, from what is on the disk."""
        try:
            if self.wake_get_state:
                state = self.wake_get_state()
            else:
                from core.wake_word import is_ready
                from memory.config_manager import get_wake_word_enabled
                state = {"ready": is_ready(), "enabled": get_wake_word_enabled(), "awake": True}
        except Exception as exc:                 # noqa: BLE001
            _swallowed(exc)
            state = {"awake": True}
        return {name: bool(state.get(name)) for name in ("ready", "enabled", "awake")}

    def _refresh_wake_btns(self) -> None:
        if (page := self.__dict__.get("_settings_page")) is not None:
            page.refresh()

    def _toggle_wake_word(self):
        if self._wake_busy:
            return
        st = self._wake_state()
        enable = not st["enabled"]
        install = enable and not st["ready"]
        self._wake_busy = True
        self._wake_feedback = ("Ses modeli kuruluyor…" if install else
                               "Algılayıcı açılıyor…" if enable else "Kapatılıyor…")
        self._refresh_wake_btns()

        def work():
            try:
                if install:
                    from core.wake_word import install_and_download
                    ok, msg = install_and_download(logger=lambda m: self._log_sig.emit(f"SYS: {m}"))
                    if not ok:
                        self._wake_dl_sig.emit(False, msg)
                        return
                if self.on_wake_toggle is None:
                    raise RuntimeError("Ses oturumu henüz hazır değil.")
                status = self.on_wake_toggle(enable)
                if status != ("enabled" if enable else "disabled"):
                    raise RuntimeError("Uyandırma ayarı uygulanamadı. Ses modelini kontrol edip tekrar dene.")
                self._wake_dl_sig.emit(True, "Hey FRIDAY açık." if enable else "Hey FRIDAY kapalı.")
            except Exception as exc:
                self._wake_dl_sig.emit(False, str(exc))

        threading.Thread(target=work, daemon=True).start()

    def _on_wake_install_done(self, ok: bool, msg: str):
        self._wake_busy = False
        self._wake_feedback = "" if ok else msg
        self._log_sig.emit(f"SYS: {msg}")
        self._refresh_wake_btns()

    def _tap_wake_manual(self) -> None:
        """The button that wakes her, or sends her to sleep."""
        if (tapped := self.on_wake_manual) is not None:
            tapped()
        self._refresh_wake_btns()

    def _save_user_name(self, name: str) -> None:
        """How FRIDAY addresses the user; an empty name goes back to 'patron'."""
        from memory.config_manager import update_config
        update_config(user_name=str(name or "").strip())
        self._log.append_log("SYS: Hitap kaydedildi." if str(name or "").strip() else "SYS: Hitap: patron.")

    def _only_the_last(self, kind) -> None:
        """Panels of this kind closed earlier are let go of, all but the last one, whose own background test may still answer it.
        Every opening used to leave a whole hidden panel behind until FRIDAY was restarted."""
        closed = [o for o in self.centralWidget().findChildren(kind, options=Qt.FindChildOption.FindDirectChildrenOnly) if not o.isVisible()]
        for old in closed[:-1]:
            old.deleteLater()

    # ── plates that open over the window ─────────────────────────────────────
    def _over_it_all(self, plate: QWidget, wide: int = 0, high: int = 0) -> QWidget:
        """In the middle, in the size it wants or the one that is said."""
        if not wide:
            plate.adjustSize()
        self._in_the_middle(plate, wide or plate.width(), high or plate.height())
        plate.show()
        plate.raise_()
        return plate

    def _open_audio_devices(self) -> None:
        self._only_the_last(AudioDeviceOverlay)
        plate = AudioDeviceOverlay(parent=self.centralWidget())
        plate.picked.connect(self._on_audio_devices_applied)
        self._over_it_all(plate)

    def _on_audio_devices_applied(self) -> None:
        self._log.append_log("SYS: Mikrofon ve hoparlör değişti.")
        if self.on_audio_device_change:
            self.on_audio_device_change()

    def _open_plugin_manager(self) -> None:
        self._only_the_last(PluginManagerOverlay)
        room = self.centralWidget()
        self._over_it_all(PluginManagerOverlay(self.get_plugins() if self.get_plugins else [], parent=room), room.width(), room.height())

    def _open_plugin_settings(self) -> None:
        self._only_the_last(PluginSettingsOverlay)
        room = self.centralWidget()
        forms = self.get_plugin_settings() if self.get_plugin_settings else []
        self._over_it_all(PluginSettingsOverlay(forms, parent=room), PluginSettingsOverlay._OW, min(560, room.height() - 16))

    def _open_brains(self):
        """Ayarlar → Zekâ: which services think for FRIDAY, in which order."""
        self._open_settings_page()
        self._settings_page.show_category('Zekâ')

    # ── Memory panel ─────────────────────────────────────────────────────────

    def _open_memory_panel(self):
        """The memory now has its own page in Settings (gui/memory_view.py):
        the old small overlay showed only the facts, and nobody found it."""
        self._open_settings_page()
        self._settings_page.show_category('Hafıza')

    # ── "shall I?" (core/confirm.py) ─────────────────────────────────────────
    def _show_confirm_banner(self, title: str, detail: str, token: str) -> None:
        self._hide_confirm_banner()
        self._confirm_overlay = ConfirmBanner(title, detail, parent=self.centralWidget())
        self._confirm_overlay.answered.connect(partial(self._on_confirm_answered, token))
        self._over_it_all(self._confirm_overlay)

    def _hide_confirm_banner(self) -> None:
        shown, self._confirm_overlay = self._confirm_overlay, None
        if shown is not None:
            shown.hide()
            shown.deleteLater()

    def _on_confirm_answered(self, token: str, yes: bool) -> None:
        from core.confirm import resolve
        self._hide_confirm_banner()              # first: the answer may switch the computer off
        try:
            resolve(bool(yes), token)
        except Exception as exc:                 # noqa: BLE001
            self._log.append_log(f"ERR: Onay iletilemedi: {exc}")

    # ── what was copied ──────────────────────────────────────────────────────
    def _on_clipboard_changed(self) -> None:
        try:
            copied = QApplication.clipboard().text().strip()
        except Exception as exc:                 # noqa: BLE001 - another program holds it
            _swallowed(exc)
            return
        if len(copied) >= 10:
            self._clipboard_sig.emit(copied)

    def _show_clipboard_panel(self, text: str) -> None:
        self._clipboard_panel.show_clipboard(text)
        self._position_clipboard_panel()

    def _position_clipboard_panel(self) -> None:
        """Above the buttons, in the middle."""
        panel, room = self._clipboard_panel, self.centralWidget().rect()
        high = panel.sizeHint().height()
        panel.setGeometry((room.width() - panel.width()) // 2, room.height() - self._DOCK_H - 32 - high, panel.width(), high)
        panel.raise_()

    # ── the voice ────────────────────────────────────────────────────────────
    def _do_interrupt(self) -> None:
        if self.on_interrupt:
            self.on_interrupt()

    def _toggle_mute(self) -> None:
        self._muted_for_film = False             # the user decided: no film opens or closes it any more
        self._set_muted(not self._muted)

    def _set_muted(self, muted: bool, why: str = "") -> None:
        if bool(muted) == self._muted:
            return
        self._muted = self.hud.muted = bool(muted)
        if getattr(self, "_skydive", None) is not None:
            self._skydive.panel.set_mic(not self._muted)
        self._apply_state("MUTED" if self._muted else "LISTENING")
        self._log.append_log(f"SYS: Mikrofon {'kapandı' if self._muted else 'açıldı'}. {why}".rstrip())

    def _style_mute_btn(self) -> None:
        look, hint = (("mic_off", "MİKROFON KAPALI", "MUTED_C"), "Mikrofonu aç  [F4]") if self._muted else (
            (("stop", "SUSTUR"), "FRIDAY'i sustur  [Esc]") if self._conversation_state == "SPEAKING" else (("mic", "MİKROFON AÇIK", "GREEN"), "Mikrofonu kapat  [F4]"))
        self._mute_btn._hero_off = self._muted
        self._mute_btn.set_look(*look)
        self._mute_btn.setToolTip(hint)

    def _send(self):
        """What was written goes its way: into the log, and to her unless it is an order for the window itself."""
        txt = self._input.text().strip()
        if not txt:
            self._input.clear()
            return
        self._input.clear()
        from core.camera_scan import is_scan_command
        from plugins.normal_map import map_command_for_text

        self._log.append_log(f"You: {txt}")

        if txt.rstrip(".!?").casefold() in {"kitabı araştır", "bu kitabı araştır", "kitabı yansıt"}:
            self._research_scan("", True)
            return
        if is_scan_command(txt):
            self._start_camera_scan()
            return
        map_command = map_command_for_text(txt)
        if map_command is not None:
            self._show_world_map(map_command)
            return
        self._tell_friday(txt)

    def _apply_mode_note(self, note: str):
        self._state_chip.set_note(note)
        self._sync_header()

    def _apply_state(self, state: str):
        self._conversation_state = state
        if state == "SPEAKING" and self.hud.opening():
            self.hud.end_opening()                    # she has something to say: the opening does not hold her up
        self._sync_voice_presentation()
        self._style_mute_btn()
        if getattr(self, "_control_center", None) is not None:
            self._control_center.set_state(self.hud.state, state == "SPEAKING", self._muted)

    # ── Control Centre ─────────────────────────────────────────────────────────
    def _set_control_center(self, opened: bool) -> None:
        """Show the Control Centre (network + live activity) where the core
        sits, or give the centre back to the core."""
        if opened:
            if getattr(self, "_control_center", None) is None:
                from gui.control_center import ControlCenter
                cc = self._control_center = ControlCenter(self._hud_cam_stack)
                cc.back_requested.connect(lambda: self._set_control_center(False))
                cc.talk_requested.connect(self._talk_from_control_center)
                cc.settings_requested.connect(self._settings_for_apps)
                self._hud_cam_stack.addWidget(cc)
            self._control_center.set_state(self.hud.state, self.hud.speaking, self._muted)
            self._control_center.set_system_metrics(self._seen_figures)
            self._control_center.set_engine_status(self._engine_phase)
            self._hud_cam_stack.setCurrentWidget(self._control_center)
        elif self._hud_cam_stack.currentWidget() is getattr(self, "_control_center", None):
            self._hud_cam_stack.setCurrentWidget(self.hud)
        self._sync_cc_btn()

    def _sync_cc_btn(self, *_a) -> None:
        """The button of the open page is lit."""
        for name, pages in (("_cc_btn", ("_control_center",)), ("_draw_btn", ("_drawings",)),
                            ("_earth_btn", ("_earth_explorer", "_city_explorer")), ("_holo_btn", ("_holo_desk",)),
                            ("_audit_btn", ("_audit_page",)), ("_rose_settings_btn", ("_settings_page",))):
            btn = self.__dict__.get(name)
            if btn is not None:
                btn.setChecked(self._page_open(*pages))

    def _settings_for_apps(self, message: str) -> None:
        self._log.append_log(f"SYS: {message}")
        self._open_settings_page()
        page = getattr(self, "_settings_page", None)
        if page is not None and hasattr(page, "show_category"):
            page.show_category("Bağlantılar")

    def _talk_from_control_center(self) -> None:
        if self._muted:
            self._toggle_mute()
        self._log.append_log("SYS: Dinliyorum — konuşabilirsin.")

    # ── the first start: a key for Gemini, and which system this is ──────────
    @staticmethod
    def _check_config() -> bool:
        kept = _read_full_config()
        return all(kept.get(name) for name in ("gemini_api_key", "os_system"))

    def _show_setup(self) -> None:
        self._close_setup()
        panel = self._overlay = SetupOverlay(self.centralWidget())
        panel.done.connect(self._on_setup_done)
        panel.cancelled.connect(self._close_setup)
        panel.cancel_btn.setVisible(self._ready)                      # the first time there is nothing to go back to
        self._over_it_all(panel, *self._SETUP)

    def _close_setup(self) -> None:
        panel, self._overlay = self._overlay, None
        if panel is not None:
            panel.hide()
            panel.deleteLater()

    def _on_setup_done(self, key: str, system: str) -> None:
        from core import gemini
        from memory.config_manager import update_config
        update_config(gemini_api_key=key, os_system=system)           # beside what is set already, never instead of it
        gemini.api_key(refresh=True)
        if self._ready and self.on_audio_device_change:
            self.on_audio_device_change()                             # the voice connects again, with the new key
        self._ready = True
        self._close_setup()
        self._apply_state("LISTENING")
        self._log.append_log(f"SYS: Hazırım ({system}).")
