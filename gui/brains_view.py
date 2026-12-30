"""Ayarlar → Zekâ: FRIDAY's brains as one line, in the order they are asked.

At the top the voice (Gemini Live), under it the free services that think in the background, first to last, and at the end
Gemini's own text models, which answer when the others cannot. A row opens for its key, a try and its place in the line.
"""
from __future__ import annotations

import threading
import webbrowser

from PyQt6.QtCore import QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPainter, QPen
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from core import brains
from core.swallowed import note as _swallowed
from gui.style import px_font, with_alpha
from gui.theme import C, qcol

GUTTER = 44                                   # the line's own column


def _quiet(text: str, size: int = 13, color: str = "", wrap: bool = True) -> QLabel:
    w = QLabel(text)
    w.setFont(px_font(size))
    w.setWordWrap(wrap)
    w.setStyleSheet(f"color: {color or C.TEXT_DIM};")
    return w


class Node(QWidget):
    """One stop on the line: its light, its name, what it is for, how it stands."""

    def __init__(self, name: str, about: str, first=False, last=False):
        super().__init__()
        self.lit, self.first, self.last = False, first, last
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(GUTTER, 12, 0, 12)
        self.box.setSpacing(10)
        self.head = QHBoxLayout()
        self.head.setSpacing(12)
        words = QVBoxLayout()
        words.setSpacing(3)
        self.name = QLabel(name)
        self.name.setFont(px_font(16, QFont.Weight.Medium))
        words.addWidget(self.name)
        words.addWidget(_quiet(about))
        self.head.addLayout(words, 1)
        self.state = _quiet("", wrap=False)
        self.head.addWidget(self.state)
        self.box.addLayout(self.head)

    def stand(self, lit: bool, text: str) -> None:
        self.lit = lit
        self.state.setText(text)
        self.state.setStyleSheet(f"color: {C.PRI if lit else C.TEXT_DIM};")
        self.name.setStyleSheet(f"color: {C.TEXT if lit else C.TEXT_MED};")
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x, y, h = 17.0, 28.0, float(self.height())
        p.setPen(QPen(qcol(C.BORDER_A), 1.4))
        if not self.first:
            p.drawLine(QPointF(x, 0), QPointF(x, y - 11))
        if not self.last:
            p.drawLine(QPointF(x, y + 11), QPointF(x, h))
        p.setPen(QPen(qcol(C.PRI if self.lit else C.TEXT_DIM), 1.6))
        p.setBrush(with_alpha(C.PRI, .16) if self.lit else qcol(C.DARK))
        p.drawEllipse(QPointF(x, y), 8.5, 8.5)
        if self.lit:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcol(C.PRI))
            p.drawEllipse(QPointF(x, y), 3.6, 3.6)


class ServiceNode(Node):
    """A free service: click to open, paste its key, try it, move it up or down, switch it off."""

    moved = pyqtSignal(str, int)
    _tried = pyqtSignal(bool, str)
    _going = pyqtSignal(str)

    def __init__(self, service: brains.Service, toggle):
        super().__init__(service.name, service.about)
        self.service = service
        self.switch = toggle(service.name)
        self.switch.clicked.connect(self._flip)
        self.head.addWidget(self.switch)
        self.open_btn = QPushButton()
        self.open_btn.setMinimumWidth(92)
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(lambda: self.unfold(not self.sheet.isVisibleTo(self)))
        self.head.addWidget(self.open_btn)
        self.sheet = QWidget()
        inside = QVBoxLayout(self.sheet)
        inside.setContentsMargins(0, 0, 0, 4)
        inside.setSpacing(10)
        fields = QHBoxLayout()
        fields.setSpacing(8)
        self.key_edit = self.account_edit = self.model_box = None
        if service.id == "yerel":
            fields.addStretch(1)
        elif service.id == "ollama":
            self.model_box = QComboBox()
            self.model_box.setAccessibleName("Ollama modeli")
            fields.addWidget(self.model_box, 1)
        else:
            self.key_edit = QLineEdit()
            self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self.key_edit.setPlaceholderText(f"Anahtar  ({service.key_start}…)" if service.key_start else "Anahtar")
            self.key_edit.setAccessibleName(f"{service.name} anahtarı")
            self.key_edit.returnPressed.connect(self.save)
            fields.addWidget(self.key_edit, 3)
        if service.id == "cloudflare":
            self.account_edit = QLineEdit()
            self.account_edit.setPlaceholderText("Hesap kimliği")
            self.account_edit.setAccessibleName("Cloudflare hesap kimliği")
            self.account_edit.returnPressed.connect(self.save)
            fields.addWidget(self.account_edit, 2)
        inside.addLayout(fields)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.save_btn = self._button("Kur ve aç" if service.id == "yerel" else "Kaydet ve dene", self.set_up if service.id == "yerel" else self.save)
        self.get_btn = self._button("Programı indir" if service.local or service.id == "freellmapi" else "Ücretsiz anahtar al",
                                    lambda: webbrowser.open(service.key_page))
        self.up_btn = self._button("Öne al", lambda: self.moved.emit(service.id, -1))
        self.down_btn = self._button("Arkaya al", lambda: self.moved.emit(service.id, 1))
        self.drop_btn = self._button("Anahtarı sil", self.forget)
        for b in (self.save_btn, self.get_btn, self.up_btn, self.down_btn, self.drop_btn):
            row.addWidget(b)
        row.addStretch(1)
        inside.addLayout(row)
        self.note = _quiet("")
        inside.addWidget(self.note)
        self.box.addWidget(self.sheet)
        self.sheet.setVisible(False)
        self._tried.connect(self._said)
        self._going.connect(self._tell)
        self.sync()

    @staticmethod
    def _button(text, then):
        b = QPushButton(text)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: then())
        return b

    def unfold(self, on: bool) -> None:
        if on and self.model_box is not None:
            now = str(brains.saved("ollama").get("model") or "")
            names = brains.ollama_models()
            self.model_box.clear()
            for name in dict.fromkeys([n for n in [now] if n] + names):
                self.model_box.addItem(name, name)
            self.note.setText("" if names else "Ollama açık değil ya da içinde model yok. Programı aç, bir model indir, sonra burayı yeniden aç.")
        self._tell(self.note.text())
        self.sheet.setVisible(on)
        self.sync()

    def _tell(self, text: str, color: str = "") -> None:
        self.note.setText(text)
        self.note.setStyleSheet(f"color: {color or C.TEXT_MED};")
        self.note.setVisible(bool(text))

    def sync(self) -> None:
        sid = self.service.id
        has, on = brains.connected(sid), brains.is_on(sid)
        used = brains.used_today(sid)
        self.stand(on, (f"bugün {used['requests']} iş" if used else "hazır") if on else "kapalı" if has else "bağlı değil")
        self.switch.setVisible(has)
        self.switch.setChecked(on)
        self.open_btn.setText("Kapat" if self.sheet.isVisibleTo(self) else "Ayarla" if has else "Bağla")
        self.drop_btn.setVisible(has and self.key_edit is not None)
        for b in (self.up_btn, self.down_btn):
            b.setVisible(has)
        if self.key_edit is not None and not self.key_edit.hasFocus():
            self.key_edit.setText(brains.key(sid))
        if self.account_edit is not None and not self.account_edit.hasFocus():
            self.account_edit.setText(str(brains.saved(sid).get("base_url") or "").removeprefix(
                "https://api.cloudflare.com/client/v4/accounts/").removesuffix("/ai/v1"))

    def _flip(self, on: bool) -> None:
        brains.save(self.service.id, off=not on)
        self.sync()

    def set_up(self) -> None:
        """The model on this computer: installed, downloaded and opened once, while the page stays usable."""
        self.save_btn.setEnabled(False)
        self._tell("Başlıyor…")

        def work():
            from core import local_brain
            try:
                self._tried.emit(*local_brain.setup(self._going.emit))
            except RuntimeError as exc:
                _swallowed(exc)                                        # the page was closed meanwhile
            except Exception as exc:                                   # noqa: BLE001 - said on the page
                _swallowed(exc)
                self._tried.emit(False, f"Kurulamadı: {type(exc).__name__}")
        threading.Thread(target=work, daemon=True, name="local-brain-setup").start()

    def save(self) -> None:
        values = {"off": False}
        if self.key_edit is not None:
            key = self.key_edit.text().strip()
            if not key:
                self._tell("Önce anahtarı yapıştır.")
                return
            values["api_key"] = key
        if self.account_edit is not None:
            values["account"] = self.account_edit.text()
            if not values["account"].strip():
                self._tell("Hesap kimliği de gerekli: Cloudflare sayfasının adresinde yazan 32 karakter.")
                return
        if self.model_box is not None:
            if not self.model_box.currentData():
                self._tell("Önce Ollama'da bir model indir.")
                return
            values["model"] = self.model_box.currentData()
        try:
            brains.save(self.service.id, **values)
        except (OSError, ValueError, RuntimeError) as exc:
            self._tell(str(exc) if isinstance(exc, ValueError) else "Kaydedilemedi; ayar dosyası şu an yazılamıyor.")
            return
        self.sync()
        self._tell("Kaydedildi. Deneniyor…")
        self.save_btn.setEnabled(False)

        def work():
            try:
                self._tried.emit(*brains.check(self.service.id))
            except RuntimeError as exc:
                _swallowed(exc)                                        # the page was closed meanwhile
        threading.Thread(target=work, daemon=True, name="brain-check").start()

    def _said(self, ok: bool, text: str) -> None:
        self.save_btn.setEnabled(True)
        self._tell(text, C.GREEN if ok else C.ACC)
        self.sync()

    def forget(self) -> None:
        if self.key_edit is None:                           # Ollama has none
            return
        brains.save(self.service.id, api_key="")
        self.key_edit.clear()
        self._tell("Anahtar silindi.")
        self.sync()


class BrainsView(QWidget):
    """The whole line. `toggle` makes the settings page's own switch; `reconnect` restarts the voice after a new Gemini key."""

    def __init__(self, toggle, change_key):
        super().__init__()
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(0, 0, 0, 16)
        self.col.setSpacing(0)
        self.voice = Node("Gemini Live", "Seni duyar, seninle konuşur, ekranı ve kamerayı görür.", first=True)
        b = QPushButton("Anahtarı değiştir")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: change_key())
        self.voice.head.addWidget(b)
        self.col.addWidget(self.voice)
        self.nodes = {s.id: ServiceNode(s, toggle) for s in brains.SERVICES}
        for node in self.nodes.values():
            node.moved.connect(self._move)
        self.last = Node("Gemini", "Öndekiler yanıt vermezse yazılı işleri de Gemini yapar. Google hesabının ücretsiz hakkını kullanır.", last=True)
        self._place()
        self.sync()

    def _place(self) -> None:
        for node in (*self.nodes.values(), self.last):
            self.col.removeWidget(node)
        for service in brains.order():
            self.col.addWidget(self.nodes[service])
        self.col.addWidget(self.last)

    def _move(self, service: str, by: int) -> None:
        brains.move(service, by)
        self._place()

    def sync(self) -> None:
        from core import gemini
        has = bool(gemini.api_key())
        self.voice.stand(has, "ses · kulak · göz" if has else "anahtar gerekli")
        self.last.stand(has, "yedek" if has else "anahtar gerekli")
        for node in self.nodes.values():
            node.sync()
