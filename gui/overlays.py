"""The plates that open over the window: the first key, the plugins and their settings, the sound devices, the question before something that cannot be taken back,
and what may be done with copied words.
"""
from __future__ import annotations

import math
import threading
from pathlib import Path

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider, QTextEdit, QVBoxLayout, QWidget)

from core import open_page
from core.swallowed import note as _swallowed
from core.turkish import upper
from gui.style import at_least, blend, chamfer, hud_font, with_alpha
from gui.theme import _OS, C

BOLD, PLAIN = QFont.Weight.Bold, QFont.Weight.Normal


# ── what they are made of ────────────────────────────────────────────────────
def _words(text: str, size: float = 9, colour: str = "", bold: bool = False, middle: bool = False) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setFont(hud_font(size, BOLD if bold else PLAIN))
    if middle:
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    _ink(label, colour or C.PRI)
    return label


def _ink(label: QWidget, colour: str) -> None:
    label.setStyleSheet(f"color: {colour}; background: transparent;")


def _line() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    _ink(line, C.BORDER)
    return line


def _frame_css(kind: str, ink: str, edge: str, over: str, ground: str = "transparent") -> str:
    return f"{kind} {{ background: {ground}; color: {ink}; border: 1px solid {edge}; border-radius: 3px; }} {kind}:hover {{ {over} }} {kind}:disabled {{ color: {C.TEXT_DIM}; }}"


def _button(text: str, then=None, main: bool = False, tall: int = 32, size: float = 9) -> QPushButton:
    """`main`: the one that is meant to be pressed."""
    button = QPushButton(text)
    button.setFixedHeight(tall)
    button.setFont(hud_font(size, BOLD if main else PLAIN))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet(_frame_css("QPushButton", C.PRI, C.PRI_DIM, f"background: {C.PRI_GHO}; border-color: {C.PRI};") if main
                         else _frame_css("QPushButton", C.TEXT_MED, C.BORDER, f"color: {C.TEXT}; border-color: {C.BORDER_B};"))
    if then is not None:
        button.clicked.connect(lambda _checked=False: then())
    return button


def _switch(button: QPushButton, on: bool) -> None:
    button.setText("AÇIK" if on else "KAPALI")
    button.setStyleSheet(_frame_css("QPushButton", C.GREEN, C.GREEN_D, f"border-color: {C.GREEN};", C.DARK) if on
                         else _frame_css("QPushButton", C.TEXT_DIM, C.BORDER, f"color: {C.TEXT}; border-color: {C.BORDER_B};"))


def _field(text: str = "", hidden: bool = False, hint: str = "") -> QLineEdit:
    field = QLineEdit(text)
    field.setFixedHeight(32)
    field.setFont(hud_font(10))
    field.setPlaceholderText(hint)
    field.setEchoMode(QLineEdit.EchoMode.Password if hidden else QLineEdit.EchoMode.Normal)
    field.setStyleSheet(f"QLineEdit {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px; }} QLineEdit:focus {{ border-color: {C.PRI}; }}")
    return field


def _choice(rows, chosen) -> QComboBox:
    """A list to choose one from; rows are (what is shown, what it stands for)."""
    box = QComboBox()
    box.setFixedHeight(30)
    box.setFont(hud_font(9))
    box.setStyleSheet(f"QComboBox {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 3px; padding: 3px 8px; }} QComboBox:hover {{ border-color: {C.BORDER_B}; }} "
                      f"QComboBox QAbstractItemView {{ background: {C.DARK}; color: {C.TEXT}; border: 1px solid {C.BORDER}; selection-background-color: {C.PRI_GHO}; }}")
    for shown, value in rows:
        box.addItem(shown, value)
    box.setCurrentIndex(max(0, box.findData(chosen)))
    return box


def _side_by_side(*widgets, space: int = 8) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(space)
    for widget in widgets:
        row.addWidget(widget)
    return row


def _plate(r: QRectF, cut: float) -> QPainterPath:
    path = QPainterPath()
    path.addPolygon(chamfer(r, cut))
    path.closeSubpath()
    return path


class HudFramed:
    """For a plate that opens over the window: dark glass with two corners cut, a glowing edge, bright marks at the corners and a line of light near the top. It
    stands FIRST among a class's bases."""

    CUT = 16.0

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        path = _plate(r, self.CUT)
        glass = QLinearGradient(r.topLeft(), r.bottomLeft())
        for at, colour in ((0.0, with_alpha(C.PANEL2, 0.94)), (0.35, with_alpha(C.BG, 0.97)), (1.0, with_alpha(C.BG, 0.97))):
            glass.setColorAt(at, colour)
        p.fillPath(path, glass)
        for colour, wide in ((with_alpha(C.PRI, 0.235), 5), (QColor(C.BORDER_B), 1.2)):
            p.setPen(QPen(colour, wide))
            p.drawPath(path)
        arm = min(28.0, r.width() / 6, r.height() / 6)
        p.setPen(QPen(QColor(C.PRI), 2.2))
        for corner, across, down in ((r.topRight(), -arm, arm), (r.bottomLeft(), arm, -arm)):
            p.drawLine(corner, corner + QPointF(across, 0))
            p.drawLine(corner, corner + QPointF(0, down))
        for start, across in ((r.topLeft() + QPointF(self.CUT, 0), arm), (r.bottomRight() - QPointF(self.CUT, 0), -arm)):
            p.drawLine(start, start + QPointF(across, 0))
        light = QLinearGradient(r.topLeft(), r.topRight())
        for at, strength in ((0.0, 0.0), (0.5, 0.55), (1.0, 0.0)):
            light.setColorAt(at, with_alpha(C.PRI, strength))
        p.fillRect(QRectF(r.left() + self.CUT, r.top() + 4, r.width() - 2 * self.CUT, 1.2), light)
        p.end()


class _HudOverlay(QWidget):
    """For a plate that is put in its place by hand. It stands in no layout, so Qt does not know that something else has to be drawn where it was, and its last
    picture would stay on the screen."""

    def _uncover(self) -> None:
        if (under := self.parentWidget()) is not None:
            under.update(self.geometry())

    def hideEvent(self, e):
        self._uncover()
        super().hideEvent(e)

    def closeEvent(self, e):
        self._uncover()
        super().closeEvent(e)


def _column(widget: QWidget, edges=(20, 16, 20, 16), space: int = 6) -> QVBoxLayout:
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    widget.setStyleSheet(f"{type(widget).__name__} {{ background: transparent; border: none; }}")
    column = QVBoxLayout(widget)
    column.setContentsMargins(*edges)
    column.setSpacing(space)
    return column


def _scroll(inside: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setStyleSheet("QScrollArea { background: transparent; }")
    area.setWidget(inside)
    return area


# ── the first key ────────────────────────────────────────────────────────────
class SetupOverlay(HudFramed, QWidget):
    done = pyqtSignal(str, str)                  # the key, the system
    cancelled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        column = _column(self, (30, 22, 30, 22), 8)
        column.addWidget(_words("Gemini anahtarı", 15, bold=True, middle=True))
        column.addWidget(_words("FRIDAY seninle bu anahtarla konuşur. Ücretsizdir.", 9, C.TEXT_MED, middle=True))
        column.addSpacing(6)
        column.addWidget(_line())
        column.addSpacing(4)
        column.addWidget(_words("Anahtarı buraya yapıştır", 9, C.TEXT_DIM))
        self._key_input = _field(hidden=True, hint="AIza…")
        column.addWidget(self._key_input)
        column.addSpacing(12)
        column.addWidget(_button("Kaydet ve başla", self._submit, main=True, tall=36, size=10))
        self.cancel_btn = _button("Vazgeç", self.cancelled.emit, tall=30)
        column.addLayout(_side_by_side(_button("Ücretsiz anahtar al", lambda: open_page.page_soon("https://aistudio.google.com/apikey"), tall=30), self.cancel_btn, space=6))

    def _submit(self):
        key = self._key_input.text().strip()
        if key:
            self.done.emit(key, {"darwin": "mac", "windows": "windows"}.get(_OS.lower(), "linux"))
        else:
            self._key_input.setStyleSheet(f"{self._key_input.styleSheet()} QLineEdit {{ border-color: {C.RED}; }}")


# ── the plugins ──────────────────────────────────────────────────────────────
class PluginManagerOverlay(HudFramed, QWidget):
    """All plugins as cards over the whole window, each with its switch; the user's own ones are approved and taken away here."""

    def __init__(self, plugins: list[dict], parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._reserved_plugins = {plugin["name"] for plugin in plugins if not plugin.get("external")}
        column = _column(self)
        column.addWidget(_words("EKLENTİLER" if plugins else "EKLENTİLER — eklenti bulunamadı", 12, bold=True))
        column.addWidget(_line())
        inside = QWidget()
        inside.setObjectName("pluginGrid")
        inside.setStyleSheet(f"QWidget#pluginGrid {{ background: {C.PANEL}; }}")
        self._grid = QGridLayout(inside)
        self._grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(10)
        self._cards, self._columns = [self._card(plugin) for plugin in plugins], 0
        self._scroll = _scroll(inside)
        column.addWidget(self._scroll, 1)
        for watched in (self._scroll.viewport(), parent):
            if watched is not None:
                watched.installEventFilter(self)
        self._reflow()
        column.addSpacing(4)
        column.addWidget(_button("+ PYTHON EKLENTİSİ ONAYLA", self._approve_local_plugin))
        column.addLayout(_side_by_side(_button("ONAYI GERİ ÇEK", lambda: self._manage_local_plugin(False)), _button("KULLANICI EKLENTİSİNİ KALDIR", lambda: self._manage_local_plugin(True))))
        column.addWidget(_button("KAPAT", self.close, tall=30))        # Esc belongs to the window: it closes whatever is on top; a second one here kept both from working

    def _card(self, plugin: dict) -> QFrame:
        card, fine = QFrame(), plugin["valid"]
        card.setObjectName("pluginCard")
        card.setStyleSheet(f"QFrame#pluginCard {{ background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 4px; }}")
        name = _words(plugin["name"] if fine else f"{plugin['name']}  (⚠ {plugin['file']})", 8, C.TEXT if fine else C.TEXT_DIM)
        waits = " — yeniden başlatma/onay gerekli" if plugin.get("external") and not plugin.get("loaded") else ""
        name.setToolTip(plugin["description"] + waits if fine else plugin["error"])
        name.setWordWrap(False)
        name.setMinimumWidth(0)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        switch = _button("HATALI", tall=24, size=7)
        switch.setFixedWidth(72)
        switch.setEnabled(fine)
        if fine:
            _switch(switch, plugin["enabled"])
            switch.clicked.connect(lambda _checked=False: self._toggle(plugin["name"], switch))
        row = QHBoxLayout(card)
        row.setContentsMargins(12, 8, 12, 8)
        row.addWidget(name, 1)
        row.addWidget(switch)
        return card

    @staticmethod
    def _toggle(name: str, switch: QPushButton):
        from memory.config_manager import get_plugin_enabled, save_plugin_enabled
        on = not get_plugin_enabled(name)
        save_plugin_enabled(name, on)
        _switch(switch, on)

    def _approve_local_plugin(self):
        from PyQt6.QtWidgets import QMessageBox

        from core.user_plugin_approval import read_source
        from core.sandbox import manager

        selected, _ = QFileDialog.getOpenFileName(self, "Python eklentisi seç", "", "Python (*.py)")
        if not selected:
            return
        try:
            raw = read_source(Path(selected))
            report = manager.inspect(raw)
            name, digest = report["name"], report["sha256"]
            if name.casefold() in {n.casefold() for n in self._reserved_plugins}:
                raise ValueError("Yerleşik eklenti adı.")
            if report["problem"]:
                QMessageBox.warning(self, "Eklenti onaylanamaz", f"{name}: {report['problem']}")
                return
            isolated, how = report["isolation"]
            if not isolated:
                QMessageBox.warning(self, "Eklenti yalıtımı yok",
                                    f"Bu bilgisayarda eklentiler güvenle yalıtılamıyor ({how}).\n"
                                    "FRIDAY yalıtımsız eklenti çalıştırmaz.")
                return
            from core.sandbox import learned
            report.update({"agent": "kullanıcı (dosyadan)", "summary": learned.analyze(raw)["summary"],
                           "risks": sorted(set(learned.analyze(raw)["risks"]) | set(report.get("flags", []))),
                           "description": str(learned.analyze(raw)["meta"].get("description", ""))[:300]})
            from gui.tool_approval import ask
            if not ask(self, report):
                return
            manager.install(selected)
            manager.approve(name, digest, self._reserved_plugins)
            QMessageBox.information(self, "Onay kaydedildi", "FRIDAY'i yeniden başlat.")
        except Exception as exc:
            QMessageBox.warning(self, "Eklenti eklenemedi", f"Dosya onaylanmadı ({type(exc).__name__}: {str(exc)[:160]}).")

    def _manage_local_plugin(self, delete_source: bool):
        from PyQt6.QtWidgets import QInputDialog, QMessageBox
        from core.user_plugin_approval import directory, installed_names
        from core.sandbox import manager

        try:
            root = directory()
            names = installed_names(root)
            if not names:
                QMessageBox.information(self, "Kullanıcı eklentileri", "Yönetilecek kullanıcı eklentisi yok.")
                return
            name, accepted = QInputDialog.getItem(
                self, "Kullanıcı eklentisi", "Eklenti seç:", names, 0, False
            )
            if not accepted:
                return
            if not delete_source:
                from core.user_plugin_approval import approved_source
                try:
                    approved_source(root, name)
                except ValueError:                     # waiting (a learned tool, a changed one): approve it
                    from core.sandbox import learned
                    from gui.tool_approval import ask
                    info = learned.report(name)
                    if ask(self, info):
                        manager.approve(name, info["sha256"], self._reserved_plugins)
                        QMessageBox.information(self, "Onay kaydedildi", "FRIDAY'i yeniden başlat.")
                    return
            verb = "kaldırmak" if delete_source else "onayını geri çekmek"
            dialog = QMessageBox(self)
            dialog.setIcon(QMessageBox.Icon.Warning)
            dialog.setWindowTitle("Eklenti yönetimi")
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            details = ("Yalnızca FRIDAY kullanıcı klasöründeki Python dosyası silinir; ayarlar korunur."
                       if delete_source else "Python dosyası ve ayarları korunur.")
            dialog.setText(
                f"{name} eklentisini {verb} istiyor musun?\n\n{details}\n"
                "Çalışan eklenti süreci hemen durdurulur ve yeni çağrılar engellenir."
            )
            dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            dialog.setDefaultButton(QMessageBox.StandardButton.No)
            if dialog.exec() != int(QMessageBox.StandardButton.Yes):
                return
            (manager.uninstall if delete_source else manager.revoke)(name)
            QMessageBox.information(self, "İşlem tamamlandı", "FRIDAY'i yeniden başlat.")
            self.close()
        except Exception as exc:
            QMessageBox.warning(
                self, "Eklenti yönetimi", f"İşlem tamamlanamadı ({type(exc).__name__}). "
                "Dosya durumu yeniden kontrol edilmeli."
            )

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize:
            if watched is self.parentWidget():
                self.setGeometry(watched.rect())
            elif watched is self._scroll.viewport():
                self._reflow()
        return super().eventFilter(watched, event)

    def _reflow(self):
        columns = max(1, min(len(self._cards), (self._scroll.viewport().width() + 10) // 290))
        if columns == self._columns:
            return
        while self._grid.count():
            self._grid.takeAt(0)
        for col in range(max(columns, self._columns)):
            self._grid.setColumnStretch(col, int(col < columns))
        for index, card in enumerate(self._cards):
            self._grid.addWidget(card, *divmod(index, columns))
        self._columns = columns


class PluginSettingsOverlay(HudFramed, QWidget):
    """A form for every plugin that has settings of its own (its PLUGIN_SETTINGS). It knows none of them: what it shows is what they say."""

    _OW = 460
    _tried = pyqtSignal(str, bool, str)          # whose, did it work, what it said

    def __init__(self, sections: list[dict], parent=None):
        super().__init__(parent)
        self._sections = {section.get("namespace") or section.get("plugin") or "plugin": section for section in sections or []}
        self._read: dict[str, dict] = {}         # whose -> {field: what gives its value}
        self._status_labels: dict[str, QLabel] = {}
        self._tried.connect(self._tell)
        column = _column(self, (22, 16, 22, 16), 8)
        column.addWidget(_words("⚙  EKLENTİ AYARLARI", 12, bold=True))
        column.addWidget(_line())
        if not self._sections:
            column.addWidget(_words("Ayarı olan bir eklenti kurulu değil. Eklenti klasörüne öyle bir eklenti koyduğunda burada görünür.", 9, C.TEXT_DIM))
            column.addWidget(_button("KAPAT", self.hide, tall=34))
            return
        inside = QWidget()
        inside.setStyleSheet("background: transparent;")
        form = QVBoxLayout(inside)
        form.setContentsMargins(0, 0, 6, 0)
        form.setSpacing(6)
        for whose, section in self._sections.items():
            self._add(form, whose, section)
        form.addStretch(1)
        column.addWidget(_scroll(inside), 1)
        column.addLayout(_side_by_side(_button("▸  KAYDET", self._save_all, main=True, tall=34), _button("KAPAT", self.hide, tall=34)))

    def _add(self, form: QVBoxLayout, whose: str, section: dict) -> None:
        form.addSpacing(4)
        form.addWidget(_words(section.get("title") or whose, 10, bold=True))
        saved, self._read[whose] = section.get("values") or {}, {}
        for field in section.get("fields") or []:
            if isinstance(field, dict) and (key := field.get("key")):
                form.addWidget(_words(upper(field.get("label") or key), 8, C.TEXT_DIM))
                widget, self._read[whose][key] = self._input(field, saved.get(key, field.get("default")))
                form.addWidget(widget)
        action = section.get("action")
        if isinstance(action, dict) and callable(action.get("run")):
            form.addSpacing(2)
            form.addWidget(_button(str(action.get("label") or "TEST ET"), lambda: self._run_action(whose), main=True, tall=30, size=8))
        self._status_labels[whose] = _words("", 8, C.TEXT_DIM)
        form.addWidget(self._status_labels[whose])
        form.addWidget(_line())

    @staticmethod
    def _input(field: dict, value):
        """(what is shown, what gives its value)"""
        kind = str(field.get("type") or "text").lower()
        if kind == "choice":
            box = _choice([(str(option), str(option)) for option in field.get("options", [])], str(value))
            return box, box.currentText
        if kind == "toggle":
            switch = _button("", tall=28, size=8)
            switch.setCheckable(True)
            switch.setChecked(bool(value))
            _switch(switch, switch.isChecked())
            switch.toggled.connect(lambda on: _switch(switch, on))
            return switch, switch.isChecked
        text = _field("" if value is None else str(value), kind == "password", str(field.get("placeholder") or ""))
        return text, lambda: text.text().strip()

    def _say(self, whose: str, text: str, colour: str) -> None:
        if (label := self._status_labels.get(whose)) is not None:
            label.setText(text)
            _ink(label, colour)

    def _save(self, whose: str) -> dict:
        from memory.config_manager import save_plugin_config
        values = {key: read() for key, read in self._read[whose].items()}
        save_plugin_config(whose, values)
        return values

    def _save_all(self):
        for whose in self._sections:
            self._save(whose)
            self._say(whose, "Kaydedildi ✓", C.PRI)

    def _run_action(self, whose: str):
        """The plugin's own try, with what stands in the fields now, off the window's thread."""
        run, values = self._sections[whose]["action"]["run"], self._save(whose)
        self._say(whose, "Test ediliyor…", C.TEXT_DIM)

        def work():
            try:
                said = run(values)
                fine, words = said if isinstance(said, tuple) and len(said) == 2 else (said, said)
            except Exception as exc:             # noqa: BLE001 - shown under the button
                fine, words = False, exc
            self._tried.emit(whose, bool(fine), str(words))
        threading.Thread(target=work, name="friday-plugin-try", daemon=True).start()

    def _tell(self, whose: str, fine: bool, words: str):
        self._say(whose, words, C.PRI if fine else C.RED)


# ── before what cannot be taken back ─────────────────────────────────────────
class ConfirmBanner(_HudOverlay):
    """The question itself (core/confirm.py), in the colour of warning, with a slow glow. The answer comes from the user's finger, and nothing waits for it."""

    answered = pyqtSignal(bool)
    WIDE, CUT = 430, 14.0

    def __init__(self, title: str, detail: str, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(self.WIDE)
        self._glow = 0.0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(50)
        self._pulse_timer.timeout.connect(self._breathe)
        self._pulse_timer.start()
        column = QVBoxLayout(self)
        column.setContentsMargins(22, 26, 22, 18)
        column.setSpacing(8)
        column.addWidget(_words("⚠  ONAY", 11, C.ACC, bold=True))
        question = _words("", 10, C.TEXT, bold=True)
        question.setTextFormat(Qt.TextFormat.PlainText)        # what is asked about may be a file's name with < in it
        question.setText(title)
        column.addWidget(question)
        if detail:
            column.addWidget(self._details(detail))
        yes, no = _button("▸  ONAYLA", lambda: self.answered.emit(True), main=True), _button("İPTAL", lambda: self.answered.emit(False))
        yes.setStyleSheet(_frame_css("QPushButton", C.ACC, C.ACC, f"background: {C.PANEL2};"))
        column.addLayout(_side_by_side(yes, no))
        no.setDefault(True)                      # whoever presses Enter without reading has said no
        no.setFocus()

    def _details(self, text: str) -> QTextEdit:
        """As tall as its words, and with a bar at the side when they are many."""
        box = QTextEdit()
        box.setReadOnly(True)
        box.setFrameShape(QFrame.Shape.NoFrame)
        box.setFont(hud_font(8))
        box.setPlainText(text)
        _ink(box, C.TEXT_MED)
        box.document().setTextWidth(self.WIDE - 50)
        box.setFixedHeight(min(120, max(28, int(box.document().size().height()) + 8)))
        return box

    def _breathe(self):
        self._glow = (self._glow + 0.05) % 1.0
        self.update()

    def hideEvent(self, e):
        self._pulse_timer.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        path = _plate(r, self.CUT)
        p.fillPath(path, blend(C.ACC, 0.06))
        p.save()
        p.setClipPath(path)
        p.setPen(QPen(with_alpha(C.ACC, 0.6), 5))
        for x in range(int(r.left()) - 20, int(r.right()) + 20, 16):          # the slanted stripes of a warning along the top
            p.drawLine(QPointF(x, r.top() + 10), QPointF(x + 10, r.top()))
        p.restore()
        for colour, wide in ((with_alpha(C.ACC, 0.40 + 0.15 * math.sin(self._glow * math.tau)), 5), (QColor(C.ACC), 1.4)):
            p.setPen(QPen(colour, wide))
            p.drawPath(path)
        p.end()


# ── microphone and speaker ───────────────────────────────────────────────────
class AudioDeviceOverlay(HudFramed, _HudOverlay):
    """Which microphone FRIDAY hears and which speaker she uses, each with a try of its own: whether a microphone is muted or its slider down, only somebody who
    speaks into it can tell. What the threads find comes back by signals, since a timer made on such a thread never rings."""

    picked = pyqtSignal()                        # another device was chosen
    _level_seen = pyqtSignal(int)                # 0-100, while it listens
    _test_result = pyqtSignal(str, bool)         # what came out, was it good

    def __init__(self, parent=None):
        super().__init__(parent)
        from memory.config_manager import get_input_device, get_output_device
        self.setFixedWidth(460)
        self._active = None                      # the row that is being tried: (its button, its words, its meter)
        self._level_seen.connect(self._on_level)
        self._test_result.connect(self._on_result)
        column = self._column = _column(self)
        column.addWidget(_words("🎧  SES CİHAZLARI", 12, bold=True))
        column.addWidget(_line())
        self._in_box = self._device("MİKROFON — FRIDAY’ın seni dinlediği cihaz", "input", get_input_device())
        column.addSpacing(4)
        self._out_box = self._device("HOPARLÖR — FRIDAY’ın ses verdiği cihaz", "output", get_output_device())
        self._add_volume()
        column.addSpacing(6)
        column.addWidget(_words("Uygulandığında bağlantı yenilenir; sohbetin korunur.", 7, C.TEXT_DIM))
        column.addLayout(_side_by_side(_button("▸  UYGULA", self._apply, main=True), _button("KAPAT", self.hide)))

    def _device(self, title: str, kind: str, chosen: str) -> QComboBox:
        from core.audio_devices import DEFAULT_LABEL, list_devices
        self._column.addWidget(_words(title, 8, C.TEXT_DIM))
        rows = [(DEFAULT_LABEL, ""), *((name, name) for name in list_devices(kind))]
        if chosen and chosen not in dict(rows).values():       # it is not plugged in now; that is no reason to forget it
            rows.append((f"{chosen}  (bağlı değil)", chosen))
        box, test, meter, said = _choice(rows, chosen), _button("TEST ET", size=8), QProgressBar(), _words("", 7, C.TEXT_DIM)
        at_least(test, 64, 30)
        line = _side_by_side(box, test, space=6)
        line.setStretch(0, 1)
        self._column.addLayout(line)
        meter.setRange(0, 100)
        meter.setTextVisible(False)
        meter.setFixedHeight(6)
        meter.setStyleSheet(f"QProgressBar {{ background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 3px; }} QProgressBar::chunk {{ background: {C.PRI}; border-radius: 2px; }}")
        meter.hide()
        self._column.addWidget(meter)
        self._column.addWidget(said)
        test.clicked.connect(lambda _checked=False: self._run_test(kind, box.currentData() or "", test, said, meter))
        return box

    # how loud
    def _loudness(self) -> int | None:
        """Of the chosen speaker, which need not be the one everything else uses."""
        try:
            from core.audio_devices import get_output_volume
            now = get_output_volume(self._out_box.currentData() or "")
            return None if now is None else int(now)
        except Exception as exc:                 # noqa: BLE001 - then there is no slider
            _swallowed(exc)
            return None

    def _add_volume(self) -> None:
        self._vol, now = None, self._loudness()
        if now is None:
            return
        self._column.addSpacing(4)
        self._column.addWidget(_words("ÇIKIŞ SES DÜZEYİ", 8, C.TEXT_DIM))
        self._vol, shown = QSlider(Qt.Orientation.Horizontal), _words(f"{now}%", 8, C.TEXT)
        self._vol.setRange(0, 100)
        self._vol.setValue(now)
        self._vol.setFixedHeight(22)
        self._vol.setStyleSheet(f"QSlider::groove:horizontal {{ height: 4px; background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 2px; }} QSlider::sub-page:horizontal {{ background: {C.PRI_DIM}; "
                                f"border-radius: 2px; }} QSlider::handle:horizontal {{ width: 10px; margin: -5px 0; background: {C.PRI}; border-radius: 3px; }}")
        shown.setFixedWidth(40)
        self._column.addLayout(_side_by_side(self._vol, shown))
        self._vol.valueChanged.connect(lambda value: shown.setText(f"{value}%"))
        self._vol.sliderReleased.connect(self._apply_volume)   # once, when it is let go, and not at every step of the way
        self._out_box.currentIndexChanged.connect(lambda _row: self._volume_follows_device())

    def _volume_follows_device(self):
        if self._vol is not None and (now := self._loudness()) is not None:
            self._vol.setValue(now)

    def _apply_volume(self):
        value, device = self._vol.value(), self._out_box.currentData() or ""

        def work():                              # Windows may take its time over it
            from core import audio_devices
            if not audio_devices.set_output_volume(value, device):
                print(f"[Ses] '{device}' cihazının sesi %{value} yapılamadı")
        threading.Thread(target=work, name="friday-volume", daemon=True).start()

    # the try
    def _run_test(self, kind: str, device: str, button: QPushButton, said: QLabel, meter: QProgressBar):
        self._active = button, said, meter
        button.setEnabled(False)
        _ink(said, C.TEXT_DIM)
        said.setText("Şimdi konuşun…" if kind == "input" else "Test sesi çalınıyor…")
        meter.setValue(0)
        meter.setVisible(kind == "input")

        def work():
            from core import audio_devices
            try:
                if kind == "input":
                    got = audio_devices.measure_input(device, on_level=lambda level: self._level_seen.emit(int(100 * level)))
                    words = f"En yüksek seviye: {got['peak']}  —  {got['verdict']}"
                else:
                    got = audio_devices.play_tone(device)
                    words = got["verdict"]
                self._test_result.emit(words, bool(got.get("ok")))
            except Exception as exc:             # noqa: BLE001 - shown under the device
                self._test_result.emit(f"Ses testi başarısız: {exc}", False)
        threading.Thread(target=work, name=f"friday-sound-try-{kind}", daemon=True).start()

    def _on_level(self, level: int):
        if self._active:
            self._active[2].setValue(max(0, min(100, level)))

    def _on_result(self, words: str, good: bool):
        if self._active:
            (button, said, meter), self._active = self._active, None
            button.setEnabled(True)
            meter.hide()
            _ink(said, C.PRI if good else C.TEXT_DIM)
            said.setText(words)

    def _apply(self):
        from memory import config_manager as cm
        chosen = self._in_box.currentData() or "", self._out_box.currentData() or ""
        changed = chosen != (cm.get_input_device(), cm.get_output_device())
        cm.save_input_device(chosen[0])
        cm.save_output_device(chosen[1])
        self.hide()
        if changed:                              # the voice connection is made anew only for this
            self.picked.emit()


# ── copied words ─────────────────────────────────────────────────────────────
class ClipboardPanel(QWidget):
    """Comes up for eight seconds when something was copied, and offers to do something with it."""

    action_requested = pyqtSignal(str)
    _W, _H = 326, 112
    _OFFERS = (("ÇEVİR", "Aşağıdaki metni doğal Türkçeye çevir. Yalnızca çeviriyi yaz: "), ("ÖZETLE", "Aşağıdaki metni Türkçe ve kısa biçimde özetle: "),
               ("AÇIKLA", "Aşağıdaki metni Türkçe açıkla: "), ("DÜZELT", "Aşağıdaki metnin yazım ve dil bilgisi hatalarını düzelt; anlamını koru ve yalnızca düzeltilmiş metni yaz: "))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(self._W)
        self._copied = ""
        column = _column(self, (8, 6, 8, 7), 4)
        self.setStyleSheet(f"ClipboardPanel {{ background: {C.DARK}; border: 1px solid {C.BORDER_B}; border-radius: 3px; }}")
        away = QPushButton("✕")
        away.setFixedSize(16, 16)
        away.setFont(hud_font(8))
        away.setCursor(Qt.CursorShape.PointingHandCursor)
        away.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        away.clicked.connect(self.hide)
        top = _side_by_side(_words("◈  PANODAKİ METİN ALGILANDI", 7, C.ACC2, bold=True), away, space=4)
        top.setStretch(0, 1)
        column.addLayout(top)
        self._shown = _words("", 8, C.TEXT)
        self._shown.setWordWrap(False)
        self._shown.setTextFormat(Qt.TextFormat.PlainText)
        self._shown.setFixedHeight(28)
        self._shown.setStyleSheet(f"color: {C.TEXT}; background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 6px;")
        column.addWidget(self._shown)
        column.addLayout(_side_by_side(*(_button(name, lambda order=order: self._ask(order), tall=22, size=7) for name, order in self._OFFERS), space=4))
        self._goes = QTimer(self)
        self._goes.setSingleShot(True)
        self._goes.setInterval(8000)
        self._goes.timeout.connect(self.hide)
        self.hide()

    def _ask(self, order: str):
        if self._copied:
            self.action_requested.emit(order + self._copied[:800])
        self.hide()

    def show_clipboard(self, text: str):
        self._copied, line = text, " ".join(text[:58].split())
        self._shown.setText(f'"{line}{"…" if len(text) > 58 else ""}"')
        self.show()
        self.raise_()
        self._goes.start()
