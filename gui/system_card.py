"""The card at the left: how the computer is, and under it three things in turn: the background jobs, the routines, and where the user is on the map."""
from __future__ import annotations

import time

import psutil
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from core.swallowed import note as _swallowed
from gui.location_map import LocationPanel
from gui.style import at_least, btn_css, px_font, scroll_css
from gui.theme import _OS, C
from gui.widgets import DataRow, HoloPanel, IconButton, RingGauge, RoutineRow, Sparkline, TaskRow

_WAITS = ("running", "waiting_quota", "queued", "scheduled")


def _engine(which: str):
    """The engine of the background jobs ("tasks") or of the routines, None while it is not there."""
    try:
        from core.routines import desktop as routines
        from core.tasks import desktop as tasks
        return {"tasks": tasks, "routines": routines}[which].engine()
    except Exception as exc:                     # noqa: BLE001
        _swallowed(exc)
        return None


def _stamp(at, shape: str = "%d.%m.%Y %H:%M") -> str:
    return time.strftime(shape, time.localtime(at))


# ── what stands on the plate when a row is pressed ───────────────────────────
def about_routine(rid: str) -> str:
    engine = _engine("routines")
    routine = engine.get(rid) if engine else None
    if not routine:
        return ""
    lines = [routine["name"], "", f"Zaman: {engine.describe(routine)}"]
    if routine["trigger"]["type"] == "time" and routine.get("next_ts") and routine.get("enabled"):
        lines.append(f"Sonraki çalışma: {_stamp(routine['next_ts'])}")
    does = {"say": "Söylüyor", "prompt": "Uyguluyor", "task": "Arka plan görevi"}.get(routine["kind"])
    if does and routine.get("text"):
        lines.append(f"{does}: {routine['text']}")
    for name, value in (routine.get("options") or {}).items():
        if isinstance(value, list):
            lines += [f"{name}:", *(f"  · {item}" for item in value)]
        elif value not in ("", None):
            lines.append(f"{name}: {value}")
    lines.append(f"Durum: {'açık' if routine.get('enabled') else 'kapalı'}{' · sessiz saatlerde bekliyor' if routine.get('quiet') else ''} · {int(routine.get('runs') or 0)} kez çalıştı")
    if routine.get("last_run"):
        lines.append(f"Son çalışma: {_stamp(routine['last_run'])} — {routine.get('last_result') or ''}")
    return "\n".join([*lines, "", "Sesle değiştirebilirsin: “Sabah özetini 08.30’a al”, “hatırlatıcıyı kapat”, “her cuma 17.00’de hatırlat”."])


def about_task(tid: str) -> str:
    engine = _engine("tasks")
    task = engine.get(tid) if engine else None
    if not task:
        return ""
    if task["status"] == "done":
        return f"{task['title']}\n\n{(task.get('result') or '').strip()}" + (f"\n\n— Raporun tamamı: {task['report']}" if task.get("report") else "")
    used = f"{TaskRow._SHOWN.get(task['status'], ('',))[0] or 'SÜRÜYOR'} · {task['used']['seconds'] / 60:.1f}/{task['budget']['minutes']} dakika · {task['used']['rounds']} tur"
    told = [f"· {event['text']}" for event in (task.get("events") or [])[-14:] if event.get("kind") in ("progress", "tool", "note", "state", "finding")]
    return "\n".join(filter(None, (task["title"], "", used, task.get("error"), "", *told)))


class SystemCard(HoloPanel):
    task_pressed = pyqtSignal(str)
    routine_pressed = pyqtSignal(str)
    routine_switched = pyqtSignal(str, bool)
    PAGES = (("GÖREVLER", "Rutinler"), ("RUTİNLER", "Harita"), ("KONUM", "Görevler"))        # (its title, where its button leads)

    def __init__(self, parent=None):
        super().__init__("SİSTEM", "CANLI", parent, pad=14)
        self.body.setSpacing(12)
        self.closing = IconButton("close", 24)
        self.closing.setToolTip("Kapat")
        self.add_header_widget(self.closing)
        # how the computer is
        self._rings = {name: RingGauge(label) for name, label in (("cpu", "CPU"), ("mem", "BELLEK"), ("gpu", "GPU"), ("tmp", "SICAKLIK"))}
        rings, row = QWidget(), QHBoxLayout()
        rings.setLayout(row)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(10)
        for ring in self._rings.values():
            row.addWidget(ring)
        self._part("DONANIM").body.addWidget(rings)
        self.net, self._line = self._part("AĞ", "--"), Sparkline()
        self.net.body.addWidget(self._line)
        self._rows = {name: DataRow(label, value, colour) for name, label, value, colour in (
            ("up", "ÇALIŞMA SÜRESİ", "--:--", "GREEN"), ("processes", "SÜREÇLER", "--", None), ("net", "Ağ", "--", None),
            ("os", "SİSTEM", {"Darwin": "MACOS"}.get(_OS, _OS.upper()), None), ("engine", "MOTOR", "GEMINI LIVE", "PRI"), ("voice", "Ses", "--", None))}
        state = self._part("DURUM")
        for line in self._rows.values():
            state.body.addWidget(line)
        # the three pages
        self._below = self._part("KONUM", stretch=1)
        self._tasks = [TaskRow() for _ in range(6)]
        self._routines = [RoutineRow() for _ in range(12)]
        for line in self._tasks:
            line.clicked.connect(self.task_pressed)
        for line in self._routines:
            line.clicked.connect(self.routine_pressed)
            line.toggled.connect(self.routine_switched)
        self.location = LocationPanel()
        self.location.map.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pages = QStackedWidget()
        self._pages.setStyleSheet("background: transparent;")
        task_page, self._no_task = self._list(self._tasks, "Henüz arka plan görevi yok.")
        routine_page, self._no_routine = self._list(self._routines, "Henüz rutin yok. Sesle oluşturabilirsin: “Her hafta içi 08.30’da hava durumunu söyle”.")
        for page in (task_page, routine_page, self.location):
            self._pages.addWidget(page)
        self._below.body.addWidget(self._pages)
        self._turn = QPushButton()
        self._turn.setFont(px_font(11, QFont.Weight.DemiBold))
        self._turn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._turn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._turn.setStyleSheet(btn_css("dim", align="center"))
        self._turn.clicked.connect(lambda _checked=False: self._show_page((self._pages.currentIndex() + 1) % 3))
        self._below.add_header_widget(self._turn)
        self._show_page(2)
        self._look = QTimer(self)
        self._look.timeout.connect(self.refresh)
        self._look.start(2000)

    def _part(self, title: str, code: str = "", stretch: int = 0) -> HoloPanel:
        part = HoloPanel(title, code, flat=True)
        self.body.addWidget(part, stretch)
        return part

    @staticmethod
    def _list(rows: list, nothing: str) -> tuple[QScrollArea, QLabel]:
        """The rows in a list that scrolls: in a low window it must not press the rings together."""
        inside, empty = QWidget(), QLabel(nothing)
        empty.setWordWrap(True)
        empty.setFont(px_font(10))
        empty.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 0, 4, 0)
        column.setSpacing(6)
        for row in rows:
            row.hide()
            column.addWidget(row)
        column.addWidget(empty)
        column.addStretch()
        area = QScrollArea()
        area.setWidget(inside)
        area.setWidgetResizable(True)
        area.setMinimumHeight(24)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea { background: transparent; border: none; }" + scroll_css())
        area.viewport().setStyleSheet("background: transparent;")
        return area, empty

    def _show_page(self, page: int) -> None:
        self._pages.setCurrentIndex(page)
        self._below.set_title(self.PAGES[page][0])
        self._below.set_code("")
        self._turn.setText(self.PAGES[page][1])
        at_least(self._turn, 84, 24)
        self.refresh()

    # ── figures ──────────────────────────────────────────────────────────────
    def set_figures(self, seen: dict) -> None:
        """What gui/metrics.py measured."""
        for name, ring in self._rings.items():
            value = seen[name]
            ring.set_value(min(100.0, max(0.0, value)), "N/A" if value < 0 else f"{value:.0f}{'°' if name == 'tmp' else '%'}")
        net = seen["net"]
        rate = f"{net:.1f} MB/s" if net >= 1 else f"{net * 1024:.0f} KB/s"
        self._line.push(net)
        self.net.set_code(rate)
        self._rows["net"].set_value(rate)
        minutes = int(time.time() - psutil.boot_time()) // 60
        self._rows["up"].set_value(f"{minutes // 60:02d}:{minutes % 60:02d}", "GREEN")
        self._rows["processes"].set_value(str(len(psutil.pids())))

    def set_voice(self, name: str) -> None:
        self._rows["voice"].set_value(name)

    # ── jobs and routines ────────────────────────────────────────────────────
    def refresh(self) -> None:
        """Read the page that is shown again; both engines answer from memory."""
        (self._refresh_tasks, self.refresh_routines, lambda: None)[self._pages.currentIndex()]()

    @staticmethod
    def _fill(rows: list, things: list, give, empty: QLabel) -> None:
        for n, row in enumerate(rows):
            thing = things[n] if n < len(things) else None
            give(row, thing)
            row.setVisible(thing is not None)
        empty.setVisible(not things)

    def _refresh_tasks(self) -> None:
        engine = _engine("tasks")
        tasks = engine.list(12) if engine else []
        tasks.sort(key=lambda task: task["status"] not in _WAITS)         # what still goes on stands first, the rest as it was
        self._fill(self._tasks, tasks, lambda row, task: row.set_task(task), self._no_task)
        busy = sum(task["status"] in _WAITS for task in tasks)
        self._below.set_code(f"{busy} sürüyor" if busy else "")

    def refresh_routines(self) -> None:
        engine = _engine("routines")
        routines = engine.list() if engine else []

        def next_time(routine: dict) -> float:
            return float(routine.get("next_ts") or 0) if routine["trigger"]["type"] == "time" else 0.0

        def when(routine: dict) -> str:
            text = engine.describe(routine)
            return f"sırada {_stamp(next_time(routine), '%d.%m %H:%M')} · {text}" if next_time(routine) and routine.get("enabled") else text
        routines = sorted(routines, key=lambda routine: (not routine.get("enabled"), next_time(routine)))
        self._fill(self._routines, [{**routine, "_when": when(routine)} for routine in routines], lambda row, routine: row.set_routine(routine), self._no_routine)
        self._below.set_code(f"{sum(bool(routine.get('enabled')) for routine in routines)} açık" if routines else "")
