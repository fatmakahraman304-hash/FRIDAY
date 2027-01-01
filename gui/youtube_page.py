"""YouTube stüdyosu — the screen: write a topic, press one button, watch every step, watch the film, and send it when it is liked.

Üret        the wishes on the left, the running steps and the finished film on the right
Analiz      any YouTube address: FRIDAY watches the film and shows what is said, what is seen and why it works
Kütüphane   every film, and every drawing FRIDAY keeps
Kanalım     the channel's numbers and what FRIDAY reads in them
Kurulum     what is still missing, each with its button

The work itself is the tool's (plugins/youtube_studio.py), the same one the voice uses: a film begun by voice is seen here too, and
closing the screen leaves it running. Nothing here waits: slow things run on a thread and come back by a signal.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSizeF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

from core.swallowed import note as _swallowed
from gui.style import btn_css, px_font, scroll_css
from gui.theme import HAVE_VIDEO, C, QAudioOutput, QGraphicsVideoItem, QMediaPlayer

PRIVACY = (("Herkese açık", "public"), ("Liste dışı", "unlisted"), ("Gizli", "private"))
TONES = (("Bilgilendirici", "bilgilendirici"), ("Eğlenceli", "eglenceli"), ("Dramatik", "dramatik"))
SHAPES = (("Shorts (dik)", True), ("Yatay", False))


def _label(text: str = "", size: int = 13, colour: str = "", bold: bool = False, wrap: bool = False) -> QLabel:
    w = QLabel(text)
    w.setFont(px_font(size, QFont.Weight.Bold if bold else QFont.Weight.Normal))
    w.setStyleSheet(f"color: {colour or C.TEXT}; background: transparent; border: none;")
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.TextFormat.PlainText)
    return w


def _button(text: str, kind: str = "dim", fn=None, height: int = 38) -> QPushButton:
    b = QPushButton(text)
    b.setFont(px_font(13, QFont.Weight.DemiBold))
    b.setMinimumHeight(height)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setStyleSheet(btn_css(kind, "center"))
    if fn is not None:
        b.clicked.connect(lambda *_: fn())
    return b


def _card() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    f.setStyleSheet(f"QFrame#card {{ background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 6px; }}")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(10)
    return f, lay


def _field_css() -> str:
    return (f"background: {C.BG}; color: {C.TEXT}; border: 1px solid {C.BORDER}; border-radius: 4px; padding: 7px 10px; selection-background-color: {C.BORDER_A};")


def _scroll(inner: QWidget) -> QScrollArea:
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.Shape.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    s.setStyleSheet("QScrollArea { background: transparent; border: none; }" + scroll_css())
    inner.setObjectName("plain")
    inner.setStyleSheet("QWidget#plain { background: transparent; }")
    s.setWidget(inner)
    s.viewport().setAutoFillBackground(False)
    return s


_CHANNEL_JOBS = ("youtube-delete", "youtube-all", "youtube-design", "youtube-open", "youtube-brand", "youtube-connect", "youtube-accounts")      # told on the card "Yeni kanal aç"


class Tick(QCheckBox):
    """A check box whose tick is drawn: a stylesheet alone leaves a full square that says nothing."""

    def paintEvent(self, e):                                           # noqa: N802
        super().paintEvent(e)
        if self.isChecked():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(C.DARK), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            y = self.height() / 2
            p.drawPolyline(QPolygonF([QPointF(5.5, y), QPointF(8.8, y + 3.6), QPointF(14.6, y - 3.8)]))
            p.end()


class Combo(QComboBox):
    def paintEvent(self, e):                                           # noqa: N802
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(C.TEXT_MED), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        x, y = self.width() - 18, self.height() / 2
        p.drawPolyline(QPolygonF([QPointF(x - 4.5, y - 2), QPointF(x, y + 2.5), QPointF(x + 4.5, y - 2)]))
        p.end()

    def wheelEvent(self, e):                                           # noqa: N802
        e.ignore()                                                     # turning the wheel moves the page, not the choice under it


class Choice(QWidget):
    """Two or three words side by side, one of them chosen."""

    changed = pyqtSignal()

    def __init__(self, options, chosen=0):
        super().__init__()
        self._values = [v for _t, v in options]
        self._group = QButtonGroup(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for i, (text, _v) in enumerate(options):
            b = _button(text, "dim", height=34)
            b.setCheckable(True)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.setStyleSheet(btn_css("dim", "center").replace("padding: 0 10px", "padding: 0 4px") + f"QPushButton:checked {{ background: {C.PRI_GHO}; color: {C.WHITE}; border: 1px solid {C.PRI}; }}")
            self._group.addButton(b, i)
            row.addWidget(b)
        self._group.button(chosen).setChecked(True)
        self._group.idClicked.connect(lambda _i: self.changed.emit())

    def value(self):
        return self._values[max(0, self._group.checkedId())]

    def set_value(self, v) -> None:
        if v in self._values:
            self._group.button(self._values.index(v)).setChecked(True)


class Player(QWidget):
    """The finished film with its sound; FRIDAY's microphone does not listen to it (core/youtube_sound.py: on_air)."""

    def __init__(self):
        super().__init__()
        self._path = ""
        self._player = None
        self._cover = QPixmap()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self._scene = QGraphicsScene(self)
        self._view = QGraphicsView(self._scene)
        self._view.setFrameShape(QFrame.Shape.NoFrame)
        self._view.setStyleSheet(f"background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 6px;")
        self._view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._view.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._view.setMinimumSize(220, 220)
        self._pic = self._scene.addPixmap(QPixmap())
        self._video = None
        lay.addWidget(self._view, 1)
        row = QHBoxLayout()
        self.play = _button("▶  Oynat", "primary", self.toggle, 36)
        self.bar = QSlider(Qt.Orientation.Horizontal)
        self.bar.setStyleSheet(_slider_css())
        self.bar.sliderMoved.connect(lambda v: self._player.setPosition(v) if self._player else None)
        self.time = _label("0:00", 12, C.TEXT_DIM)
        row.addWidget(self.play)
        row.addWidget(self.bar, 1)
        row.addWidget(self.time)
        lay.addLayout(row)

    def load(self, film: Path, cover: Path | None) -> None:
        self.stop()
        self._path = str(film) if film.is_file() else ""
        self._cover = QPixmap(str(cover)) if cover and cover.is_file() else QPixmap()
        self._pic.setPixmap(self._cover)
        self._pic.setVisible(True)
        if self._video is not None:
            self._video.setVisible(False)
        self.play.setEnabled(bool(self._path) and HAVE_VIDEO)
        if not HAVE_VIDEO:
            self.play.setToolTip("Bu kurulumda Qt video oynatıcısı yok; dosyayı klasörden açabilirsin.")
        self.bar.setValue(0)
        self._fit()

    def _make(self) -> None:
        self._video = QGraphicsVideoItem()
        self._scene.addItem(self._video)
        self._out = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setVideoOutput(self._video)
        self._player.setAudioOutput(self._out)
        self._video.nativeSizeChanged.connect(lambda _s: self._fit())
        self._player.durationChanged.connect(lambda v: self.bar.setRange(0, int(v)))
        self._player.positionChanged.connect(self._at)
        self._player.playbackStateChanged.connect(self._state)

    def _at(self, ms: int) -> None:
        if not self.bar.isSliderDown():
            self.bar.setValue(int(ms))
        self.time.setText(f"{ms // 60000}:{ms // 1000 % 60:02d}")

    def _state(self, state) -> None:
        from core import youtube_sound
        on = state == QMediaPlayer.PlaybackState.PlayingState
        (youtube_sound.on_air.set if on else youtube_sound.on_air.clear)()
        self.play.setText("❚❚  Duraklat" if on else "▶  Oynat")

    def toggle(self) -> None:
        if not self._path:
            return
        if self._player is None:
            self._make()
        if self._player.source() != QUrl.fromLocalFile(self._path):
            self._player.setSource(QUrl.fromLocalFile(self._path))
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
            return
        self._pic.setVisible(False)
        self._video.setVisible(True)
        self._player.play()
        self._fit()

    def stop(self) -> None:
        if self._player is not None:
            self._player.stop()
            self._player.setSource(QUrl())                             # Windows keeps an open film's folder locked

    def _fit(self) -> None:
        if self._video is not None and self._video.isVisible():
            size = self._video.nativeSize()
            if size.isValid() and size.width() > 0:
                self._video.setSize(QSizeF(size))
                rect = QRectF(0, 0, size.width(), size.height())
            else:
                return
        else:
            rect = QRectF(self._cover.rect()) if not self._cover.isNull() else QRectF(0, 0, 160, 90)
        self._scene.setSceneRect(rect)
        self._view.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, e):                                          # noqa: N802
        super().resizeEvent(e)
        self._fit()

    def showEvent(self, e):                                            # noqa: N802
        super().showEvent(e)
        QTimer.singleShot(0, self._fit)


def _slider_css() -> str:
    return (f"QSlider::groove:horizontal {{ height: 6px; background: {C.BAR_BG}; border-radius: 3px; }} QSlider::sub-page:horizontal {{ background: {C.PRI}; border-radius: 3px; }}"
            f"QSlider::handle:horizontal {{ background: {C.WHITE}; border: 3px solid {C.PRI}; width: 12px; margin: -6px 0; border-radius: 9px; }}")


class StepRow(QFrame):
    """One step: its mark, name, what it does now, how long; pressed, it shows its notes."""

    def __init__(self, key: str, title: str, number: int):
        super().__init__()
        self.key, self._open, self._lines = key, False, None
        self.setObjectName("step")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.mark = _label(str(number), 13, bold=True)
        self.mark.setFixedSize(28, 28)
        self.mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.name = _label(title, 14, bold=True)
        self.now = _label("", 12, C.TEXT_DIM)
        self.now.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        words.addWidget(self.name)
        words.addWidget(self.now)
        self.took = _label("—", 12, C.TEXT_DIM)
        row.addWidget(self.mark)
        row.addLayout(words, 1)
        row.addWidget(self.took)
        lay.addLayout(row)
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setFont(px_font(12, mono=True))
        self.notes.setFixedHeight(116)
        self.notes.setStyleSheet(f"QPlainTextEdit {{ background: {C.DARK}; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 4px; padding: 6px; }}" + scroll_css())
        self.notes.hide()
        lay.addWidget(self.notes)
        self._number = number
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_state(None)

    def mouseReleaseEvent(self, _e):                                   # noqa: N802
        self._open = not self._open
        self.notes.setVisible(self._open and bool(self._lines))

    def set_state(self, row: dict | None) -> None:
        state = row["state"] if row else "wait"
        text, back, fore = {"ok": ("✓", C.GREEN_D, C.WHITE), "running": (str(self._number), C.PRI, C.DARK), "fail": ("✕", C.RED, C.DARK)}.get(state, (str(self._number), C.PANEL2, C.TEXT_DIM))
        self.mark.setText(text)
        self.mark.setStyleSheet(f"color: {fore}; background: {back}; border: none; border-radius: 14px;")
        self.setStyleSheet(f"QFrame#step {{ background: {C.PANEL2 if state == 'running' else C.PANEL}; border: 1px solid {C.PRI if state == 'running' else C.BORDER}; border-radius: 6px; }}")
        self.now.setText(row["now"] if row else "")
        self.now.setVisible(bool(row and row["now"]))
        spent = int((row["end"] or time.time()) - row["start"]) if row else 0
        self.took.setText("—" if not row else f"{spent // 60} dk {spent % 60:02d} sn" if spent >= 60 else f"{spent} sn")
        lines = row["lines"] if row else []
        if lines != self._lines:
            self._lines = list(lines)
            self.notes.setPlainText("\n".join(lines))
            self.notes.verticalScrollBar().setValue(self.notes.verticalScrollBar().maximum())
        self.notes.setVisible(bool(lines) and (self._open or state in ("running", "fail")))


class YoutubePage(QWidget):
    closed = pyqtSignal()
    _back = pyqtSignal(object, object)                 # (what to do with it, the result): from a worker to the Qt thread

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("youtube")
        self.setStyleSheet(f"QWidget#youtube {{ background: {C.BG}; }}")
        self._film: dict | None = None
        self._seen = ("", "")
        self._sample = None
        self._back.connect(lambda fn, got: fn(got))
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addWidget(self._head())
        self.pages = QStackedWidget()
        whole.addWidget(self.pages, 1)
        for make in (self._make_page, self._watch_page, self._library_page, self._reading_page, self._setup_page):
            self.pages.addWidget(make())
        self._timer = QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._tick)
        self.go(0)

    # ── the head ────────────────────────────────────────────────────────────
    def _head(self) -> QWidget:
        head = QFrame()
        head.setObjectName("head")
        head.setFixedHeight(66)
        head.setStyleSheet(f"QFrame#head {{ background: {C.PANEL}; border: none; border-bottom: 1px solid {C.BORDER}; }}")
        row = QHBoxLayout(head)
        row.setContentsMargins(22, 0, 16, 0)
        row.setSpacing(8)
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addStretch(1)
        words.addWidget(_label("YouTube stüdyosu", 18, C.WHITE, True))
        self.channel = _label("", 12, C.TEXT_DIM)
        words.addWidget(self.channel)
        words.addStretch(1)
        row.addLayout(words)
        row.addStretch(1)
        self.tabs = QButtonGroup(self)
        for i, text in enumerate(("Üret", "Analiz", "Kütüphane", "Kanalım", "Kurulum")):
            b = _button(text, "dim", height=36)
            b.setCheckable(True)
            b.setMinimumWidth(94)
            b.setStyleSheet(btn_css("dim", "center") + f"QPushButton:checked {{ background: {C.PRI}; color: {C.DARK}; border-color: {C.PRI}; }}")
            self.tabs.addButton(b, i)
            row.addWidget(b)
        self.tabs.idClicked.connect(self.go)
        row.addSpacing(10)
        self.close_btn = _button("✕", "dim", self.closed.emit, 36)
        self.close_btn.setFixedWidth(40)
        self.close_btn.setToolTip("Kapat — süren iş devam eder")
        self.close_btn.setAccessibleName("Kapat")
        row.addWidget(self.close_btn)
        return head

    def go(self, i: int) -> None:
        self.tabs.button(i).setChecked(True)
        self.pages.setCurrentIndex(i)
        if i != 0:
            self.player.stop()
        if i == 1:
            self._fill_watched()
            self.link.setFocus()
        elif i == 2:
            self._fill_library()
        elif i == 3:
            self._show_report()
        elif i == 4:
            self._check_setup()

    # ── Üret ────────────────────────────────────────────────────────────────
    def _make_page(self) -> QWidget:
        from core import youtube_voices as yv
        from plugins import youtube_studio as ys
        from core import youtube_film as yf
        page = QWidget()
        self._cols = QHBoxLayout(page)
        self._cols.setContentsMargins(22, 18, 22, 18)
        self._cols.setSpacing(18)
        form, lay = _card()
        lay.setSpacing(8)
        lay.addWidget(_label("Yeni video", 17, C.WHITE, True))
        lay.addWidget(_label("Konuyu yaz; senaryo, ses, çizim ve müzik kendiliğinden yapılır.", 12, C.TEXT_DIM, wrap=True))

        def title(text):
            lay.addSpacing(4)
            lay.addWidget(_label(text, 12, C.TEXT_MED, True))
        title("Konu ya da istediğin şey")
        self.topic = QTextEdit()
        self.topic.setAcceptRichText(False)
        self.topic.setPlaceholderText("Dinozorlar nasıl yok oldu?")
        self.topic.setFont(px_font(14))
        self.topic.setFixedHeight(84)
        self.topic.setStyleSheet(f"QTextEdit {{ {_field_css()} }} QTextEdit:focus {{ border-color: {C.PRI}; }}" + scroll_css())
        lay.addWidget(self.topic)
        self.like = ""
        self.like_box = QWidget()
        row = QHBoxLayout(self.like_box)
        row.setContentsMargins(0, 0, 0, 0)
        self.like_text = _label("", 12, C.PRI, wrap=True)
        row.addWidget(self.like_text, 1)
        off = _button("✕", "dim", lambda: self._set_like("", ""), 28)
        off.setFixedWidth(34)
        off.setAccessibleName("Bu tarzı bırak")
        row.addWidget(off)
        self.like_box.hide()
        lay.addWidget(self.like_box)
        self.learn_btn = _button("En iyi Shorts'ları izle, fikir çıkar", "choice", lambda: self._learn(False), 38)
        self.learn_btn.setToolTip("Bu konuda (boşsa genel) en çok izlenen Shorts'ları bulur, üçünü izler, nasıl yapıldıklarını öğrenir ve yeni fikirler getirir.")
        lay.addWidget(self.learn_btn)
        self.auto_btn = _button("Kendisi bulsun, yazsın ve üretsin", "choice", lambda: self._learn(True), 38)
        self.auto_btn.setToolTip("En iyi Shorts'ları izler, en iyi fikri kendi seçer ve videoyu sonuna kadar yapar. Yüklemeden önce sen izlersin.")
        lay.addWidget(self.auto_btn)
        self.cut_btn = _button("Uzun videomdan Shorts çıkar", "choice", self._cut, 38)
        self.cut_btn.setToolTip("Bilgisayarındaki uzun bir videonu dinler, en iyi anlarını seçer ve altyazılı Shorts'lara böler. Kendi görüntün ve kendi sesin kalır.")
        lay.addWidget(self.cut_btn)
        self.text_on = self._check("Metnim hazır, olduğu gibi okunsun", False, "Yukarıya yazdığın metin tek kelimesi değişmeden seslendirilir; görüntüleri FRIDAY seçer.")
        self.text_on.toggled.connect(self._text_mode)
        lay.addWidget(self.text_on)
        title("Tür")
        self.format = self._combo([(f["name"], k) for k, f in yf.FORMATS.items()], "cocuk_bilgi")
        self.format.currentIndexChanged.connect(self._format_changed)
        lay.addWidget(self.format)
        self.source = QWidget()
        row = QHBoxLayout(self.source)
        row.setContentsMargins(0, 0, 0, 0)
        self.own_folder = ""
        self.source_text = _label("Görüntüler: ücretsiz stok (Pexels, Pixabay)", 12, C.TEXT_DIM, wrap=True)
        self.source_btn = _button("Kendi klasörüm", "dim", self._pick_folder, 30)
        row.addWidget(self.source_text, 1)
        row.addWidget(self.source_btn)
        lay.addWidget(self.source)
        self.shape = Choice(SHAPES, 0)
        lay.addWidget(self.shape)
        title("Süre")
        row = QHBoxLayout()
        self.seconds = QSlider(Qt.Orientation.Horizontal)
        self.seconds.setRange(4, yf.LONGEST // 5)
        self.seconds.setStyleSheet(_slider_css())
        self.seconds_text = _label("", 13, C.WHITE, True)
        self.seconds_text.setFixedWidth(74)
        self.seconds_text.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.seconds.valueChanged.connect(self._seconds_changed)
        self.shape.changed.connect(self._seconds_changed)
        row.addWidget(self.seconds, 1)
        row.addWidget(self.seconds_text)
        lay.addLayout(row)
        title("Kaç farklı video")
        self.count = Choice([(str(n), n) for n in (1, 2, 3, 5)], 0)
        self.count.setToolTip("Aynı konuda birbirinden farklı videolar, art arda. Her biri ayrı ses hakkı harcar.")
        lay.addWidget(self.count)
        title("Anlatıcının sesi")
        row = QHBoxLayout()
        self.voice = self._combo([(yv.label(k), k) for k in yv.catalog()], yv.known(ys._book()["narrator"]) or "Aoede")
        self.voice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.voice.setMinimumContentsLength(12)
        self.voice.setMaxVisibleItems(16)
        self.voice.setToolTip("Karakterler kendi seslerini alır; bu, anlatıcının sesi.")
        self.listen = _button("▶  Dinle", "choice", self._listen, 36)
        row.addWidget(self.voice, 1)
        row.addWidget(self.listen)
        lay.addLayout(row)
        title("Ton")
        self.tone = Choice(TONES, 1)
        lay.addWidget(self.tone)
        title("Kime")
        self.kids = Choice((("Çocuklar için", True), ("Herkes için", False)), 0)
        self.kids.setToolTip("YouTube bunu kanal sahibinden yasal olarak ister. Çocuk videosunda yorumlar ve kişisel reklam kapanır.")
        lay.addWidget(self.kids)
        lay.addSpacing(4)
        self.drawn = self._check("Konuya özel el çizimi", True, "Dinozor, eski pazar, uzay gemisi… Konu ne istiyorsa çizer ve kütüphanesine ekler; biraz daha uzun sürer.")
        self.big = self._check("Büyük altyazı", True, "Shorts'lardaki gibi iri kelimeler")
        lay.addWidget(self.drawn)
        lay.addWidget(self.big)
        title("Köşedeki kanal adı")
        self.mark = QLineEdit()
        self.mark.setPlaceholderText("@kanalım (boş kalabilir)")
        self.mark.setFont(px_font(13))
        self.mark.setMaxLength(30)
        self.mark.setStyleSheet(f"QLineEdit {{ {_field_css()} }} QLineEdit:focus {{ border-color: {C.PRI}; }}")
        lay.addWidget(self.mark)
        lay.addStretch(1)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(form)
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(_scroll(holder), 1)
        self.make_btn = _button("Videoyu üret", "primary", self._create, 46)
        left.addWidget(self.make_btn)
        self._left = QWidget()
        self._left.setLayout(left)
        left.setContentsMargins(0, 0, 0, 0)
        self._left.setFixedWidth(400)
        self._cols.addWidget(self._left)

        inner = QWidget()
        right = QVBoxLayout(inner)
        right.setContentsMargins(0, 0, 6, 0)
        right.setSpacing(12)
        top, tl = _card()
        row = QHBoxLayout()
        self.job_title = _label("Henüz bir video başlamadı", 17, C.WHITE, True, True)
        self.stop_btn = _button("Durdur", "dim", lambda: self._run({"action": "stop"}, self._say), 34)
        self.resume_btn = _button("Yarım kalana devam et", "choice", lambda: self._run({"action": "resume"}, self._say), 34)
        row.addWidget(self.job_title, 1)
        row.addWidget(self.resume_btn)
        row.addWidget(self.stop_btn)
        tl.addLayout(row)
        self.job_note = _label("Soldan konuyu yaz ve Videoyu üret'e bas. Adımlar ve sonuç burada görünür.", 13, C.TEXT_MED, wrap=True)
        tl.addWidget(self.job_note)
        right.addWidget(top)

        self.result, rl = _card()
        self._result_row = QHBoxLayout()
        self._result_row.setSpacing(18)
        self.player = Player()
        self.player.setMinimumHeight(430)
        self._result_row.addWidget(self.player, 5)
        words = QVBoxLayout()
        words.setSpacing(8)
        self.film_title = _label("", 16, C.WHITE, True, True)
        self.film_title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        words.addWidget(self.film_title)
        self.script = self._text_block(words, "Senaryo")
        self.about = self._text_block(words, "Açıklama ve etiketler")
        self._result_row.addLayout(words, 6)
        rl.addLayout(self._result_row)
        row = QHBoxLayout()
        self.privacy = self._combo(list(PRIVACY), "public")
        self.privacy.setFixedWidth(150)
        self.upload_btn = _button("Beğendim, YouTube'a yükle", "primary", self._upload, 42)
        row.addWidget(self.upload_btn, 1)
        row.addWidget(self.privacy)
        row.addWidget(_button("Klasörü aç", "dim", self._folder, 42))
        rl.addLayout(row)
        self.upload_note = _label("", 12, C.TEXT_DIM, wrap=True)
        rl.addWidget(self.upload_note)
        row = QHBoxLayout()
        self.change = QLineEdit()
        self.change.setPlaceholderText("Beğenmediğin yeri yaz: sonu daha komik olsun, dinozor mor olsun…")
        self.change.setFont(px_font(13))
        self.change.setStyleSheet(self.mark.styleSheet())
        self.change.returnPressed.connect(self._change)
        row.addWidget(self.change, 1)
        self.change_btn = _button("Değiştir", "choice", self._change, 38)
        row.addWidget(self.change_btn)
        rl.addLayout(row)
        self.result.hide()
        right.addWidget(self.result)

        self.lesson, ll = _card()
        ll.addWidget(_label("En iyi Shorts'lardan çıkanlar", 14, C.WHITE, True))
        self.lesson_text = _label("", 13, C.TEXT_MED, wrap=True)
        self.lesson_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ll.addWidget(self.lesson_text)
        self.lesson_ideas = QVBoxLayout()
        self.lesson_ideas.setSpacing(8)
        ll.addLayout(self.lesson_ideas)
        self.lesson.hide()
        right.addWidget(self.lesson)

        from plugins import youtube_studio as ys
        self.steps_title = _label("Adımlar", 14, C.TEXT_MED, True)
        right.addWidget(self.steps_title)
        self.steps = {}
        for i, (key, name) in enumerate(ys.STEPS):
            self.steps[key] = StepRow(key, name, i - 1 if i > 1 else "▶")              # the first two belong to other jobs than a film
            right.addWidget(self.steps[key])
        right.addStretch(1)
        self._cols.addWidget(_scroll(inner), 1)
        self._format_changed()
        return page

    def _combo(self, rows, value) -> QComboBox:
        c = Combo()
        for text, v in rows:
            c.addItem(text, v)
        c.setCurrentIndex(max(0, c.findData(value)))
        c.setFont(px_font(13))
        c.setMinimumHeight(36)
        c.setStyleSheet(f"QComboBox {{ {_field_css()} }} QComboBox:focus {{ border-color: {C.PRI}; }} QComboBox::drop-down {{ border: none; width: 24px; }}"
                        f"QComboBox QAbstractItemView {{ background: {C.PANEL2}; color: {C.TEXT}; selection-background-color: {C.BORDER_A}; border: 1px solid {C.BORDER}; }}")
        return c

    def _check(self, text: str, on: bool, tip: str) -> QCheckBox:
        c = Tick(text)
        c.setChecked(on)
        c.setToolTip(tip)
        c.setFont(px_font(13))
        c.setStyleSheet(f"QCheckBox {{ color: {C.TEXT}; spacing: 10px; background: transparent; }} QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {C.BORDER_A}; border-radius: 4px; background: {C.BG}; }}"
                        f"QCheckBox::indicator:checked {{ background: {C.PRI}; border-color: {C.PRI}; }}")
        return c

    def _text_block(self, into: QVBoxLayout, title: str) -> QPlainTextEdit:
        row = QHBoxLayout()
        row.addWidget(_label(title, 12, C.TEXT_MED, True), 1)
        box = QPlainTextEdit()
        copy = _button("Kopyala", "dim", lambda: QGuiApplication.clipboard().setText(box.toPlainText()), 28)
        row.addWidget(copy)
        into.addLayout(row)
        box.setReadOnly(True)
        box.setFont(px_font(13))
        box.setMinimumHeight(110)
        box.setStyleSheet(f"QPlainTextEdit {{ {_field_css()} }}" + scroll_css())
        into.addWidget(box, 1)
        return box

    def _format_changed(self, *_a) -> None:
        from core import youtube_film as yf
        f = yf.FORMATS[self.format.currentData()]
        self.seconds.setValue(round(f["seconds"] / 5))
        self.source.setVisible(bool(f.get("clips")))
        self.drawn.setVisible(not (f.get("clips") or f.get("paint") or f.get("map")))
        fixed = bool(f.get("kids"))
        # a film about money or football is not a children's film; the owner can still say otherwise
        self.kids.set_value(fixed or self.format.currentData() == "cizgi_film")
        if self.format.currentData() == "uzun_belgesel":
            self.shape.set_value(False)
        self.kids.setEnabled(not fixed)
        self._seconds_changed()

    def _seconds_changed(self, *_a) -> None:
        tall = self.shape.value()
        from core import youtube_film as yf
        self.seconds.setMaximum(58 // 5 if tall else yf.LONGEST // 5)
        s = self.seconds.value() * 5
        self.seconds_text.setText(f"{s} sn" if s < 60 else f"{s // 60} dk {s % 60:02d}" if s % 60 else f"{s // 60} dk")

    def _text_mode(self, on: bool) -> None:
        self.topic.setPlaceholderText("Seslendirilecek metnin tamamını buraya yapıştır" if on else "Dinozorlar nasıl yok oldu?")
        self.topic.setFixedHeight(170 if on else 84)
        self.seconds.setEnabled(not on)
        self.count.setEnabled(not on)

    def _pick_folder(self) -> None:
        if self.own_folder:
            self.own_folder = ""
        else:
            from PyQt6.QtWidgets import QFileDialog
            self.own_folder = QFileDialog.getExistingDirectory(self, "Video ve resimlerinin klasörü")
        self.source_text.setText(f"Görüntüler: {Path(self.own_folder).name}" if self.own_folder else "Görüntüler: ücretsiz stok (Pexels, Pixabay)")
        self.source_btn.setText("Stoka dön" if self.own_folder else "Kendi klasörüm")

    def wishes(self) -> dict:
        words, ready = self.topic.toPlainText().strip(), self.text_on.isChecked()
        from core import youtube_film as yf
        kind = yf.FORMATS[self.format.currentData()]
        clips = bool(kind.get("clips"))
        return {"action": "create", "topic": "" if ready else words, "text": words if ready else "", "count": 1 if ready else self.count.value(), "folder": self.own_folder if clips else "", "format": self.format.currentData(), "shorts": self.shape.value(), "seconds": self.seconds.value() * 5, "voice": self.voice.currentData(),
                "tone": self.tone.value(), "kids": self.kids.value(), "drawn": self.drawn.isChecked() and not (clips or kind.get("paint") or kind.get("map")), "captions": "big" if self.big.isChecked() else "none", "mark": self.mark.text().strip(), "url": self.like}

    # ── work on a thread ────────────────────────────────────────────────────
    def _later(self, fn, then) -> None:
        def go():
            try:
                got = fn()
            except Exception as exc:
                print(f"[YouTube ekranı] {type(exc).__name__}: {exc}")
                got = exc
            try:
                self._back.emit(then, got)
            except RuntimeError as exc:                                 # the window was closed meanwhile
                _swallowed(exc)
        threading.Thread(target=go, daemon=True, name="youtube-page").start()

    def _run(self, params: dict, then) -> None:
        from plugins import youtube_studio as ys
        self._later(lambda: ys.run(params), then)

    def _say(self, got) -> None:
        text = str(got)
        if text.startswith("[CONFIRMATION_PENDING]"):
            text = "Ekrandaki onayı bekliyor."
        self.job_note.setText(text.removeprefix("[STARTED] ")[:600])
        self.make_btn.setEnabled(True)
        self._tick()

    def _learn(self, make: bool) -> None:
        w = {**self.wishes(), "action": "learn", "make": make, "url": "", "text": "", "folder": ""}
        w["topic"] = self.topic.toPlainText().strip()[:300]
        self.player.stop()
        self.learn_btn.setEnabled(False)
        self.auto_btn.setEnabled(False)
        self._run(w, self._say)

    def _cut(self) -> None:
        from PyQt6.QtWidgets import QFileDialog
        file, _kind = QFileDialog.getOpenFileName(self, "Shorts'a bölünecek videon", "", "Video (*.mp4 *.mov *.mkv *.webm *.avi *.m4v)")
        if file:
            self.player.stop()
            self.cut_btn.setEnabled(False)
            self._run({"action": "clips", "file": file, "count": max(3, self.count.value()), "text": self.topic.toPlainText().strip()[:300], "kids": self.kids.value()}, self._say)

    def _set_like(self, vid: str, title: str) -> None:
        self.like = vid
        self.like_text.setText(f"Tarz örneği: {title}" if vid else "")
        self.like_box.setVisible(bool(vid))

    def _show_lesson(self) -> None:
        from plugins import youtube_studio as ys
        got = ys._book()["lesson"]
        self.lesson.setVisible(bool(got["ideas"]))
        self.lesson_text.setText(got["text"] + ("\n\nİzlenenler: " + "; ".join(f"{f['title']} ({f['views']:,} izlenme)".replace(",", ".") for f in got["from"]) if got["from"] else ""))
        while self.lesson_ideas.count():
            w = self.lesson_ideas.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for idea in got["ideas"]:
            line = QFrame()
            line.setObjectName("idea")
            line.setStyleSheet(f"QFrame#idea {{ background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 6px; }}")
            row = QHBoxLayout(line)
            row.setContentsMargins(12, 8, 8, 8)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(_label(idea["topic"], 13, C.TEXT, True, True))
            words.addWidget(_label(idea["why"], 12, C.TEXT_DIM, wrap=True))
            row.addLayout(words, 1)
            row.addWidget(_button("Bunu üret", "choice", lambda idea=idea: self._take_idea(idea), 34))
            self.lesson_ideas.addWidget(line)

    def _take_idea(self, idea: dict) -> None:
        self.text_on.setChecked(False)
        self.topic.setPlainText(idea["topic"])
        self.format.setCurrentIndex(max(0, self.format.findData(idea["format"])))
        self._create()

    def _create(self) -> None:
        w = self.wishes()
        if not w["topic"] and not w["text"]:
            self.topic.setFocus()
            self.job_note.setText("Önce konuyu yaz.")
            return
        self.player.stop()
        self.make_btn.setEnabled(False)
        self._run(w, self._say)

    def _load_voices(self) -> None:
        """Every voice there is today (Google's library, those on this computer); the chosen one stays chosen."""
        from plugins import youtube_studio as ys

        def show(rows):
            if isinstance(rows, Exception) or [k for k, _n in rows] == [self.voice.itemData(i) for i in range(self.voice.count())]:
                return
            now = self.voice.currentData()
            self.voice.clear()
            for k, name in rows:
                self.voice.addItem(name, k)
            self.voice.setCurrentIndex(max(0, self.voice.findData(now)))
        self._later(ys.voices, show)

    def _listen(self) -> None:
        from plugins import youtube_studio as ys
        self.listen.setEnabled(False)
        voice = self.voice.currentData()

        def play(got):
            self.listen.setEnabled(True)
            if isinstance(got, Exception):
                self.job_note.setText(f"Ses dinletilemedi: {got}")
                return
            if not HAVE_VIDEO:
                self.job_note.setText("Bu kurulumda ses oynatıcısı yok.")
                return
            from core import youtube_sound
            if self._sample is None:
                self._sample_out = QAudioOutput(self)
                self._sample = QMediaPlayer(self)
                self._sample.setAudioOutput(self._sample_out)
                self._sample.playbackStateChanged.connect(lambda s: (youtube_sound.on_air.set if s == QMediaPlayer.PlaybackState.PlayingState else youtube_sound.on_air.clear)())
            self._sample.setSource(QUrl())
            self._sample.setSource(QUrl.fromLocalFile(str(got)))
            self._sample.play()
        self._later(lambda: ys.sample(voice), play)

    def silence(self) -> None:
        for player in (self.player._player, self._sample):
            if player is not None:
                player.stop()

    def _upload(self) -> None:
        if not self._film:
            return
        from plugins import youtube_studio as ys
        folder, privacy = self._film["folder"], self.privacy.currentData()
        self.upload_btn.setEnabled(False)
        self._later(lambda: ys.send(folder, privacy), lambda got: self.upload_note.setText(str(got)))

    def _change(self) -> None:
        text = self.change.text().strip()
        if not text or not self._film:
            self.change.setFocus()
            return
        self.player.stop()
        self.change.clear()
        self._run({"action": "change", "text": text, "folder": self._film["folder"]}, self._say)

    def _folder(self) -> None:
        if self._film:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._film["folder"]))

    # ── what is shown ───────────────────────────────────────────────────────
    def _tick(self) -> None:
        from core import youtube_channel as yc
        from plugins import youtube_studio as ys
        now = ys.progress()
        running = now["state"] == "running"
        rows = {r["key"]: r for r in now["steps"]}
        for key, row in self.steps.items():
            row.set_state(rows.get(key))
            row.setVisible(key in rows if now["kind"] in ("youtube-upload", "youtube-connect", "youtube-engine", "youtube-watch", "youtube-learn", "youtube-voices", "youtube-design", "youtube-open", "youtube-brand", "youtube-cover", "youtube-accounts", "youtube-all", "youtube-delete") else key not in ("yukleme", "izleme", "kanal") or key in rows)
        self.steps_title.setVisible(any(not r.isHidden() for r in self.steps.values()))
        self.make_btn.setEnabled(not running)
        self.learn_btn.setEnabled(not running)
        self.auto_btn.setEnabled(not running)
        self.cut_btn.setEnabled(not running)
        self.new_btn.setEnabled(not running)
        for b in (self.accounts_btn, self.gmail_btn, self.all_btn):
            b.setEnabled(not running)
        self.plan_btn.setEnabled(yc.connected())
        self.look_btn.setEnabled(not running and yc.connected())
        self.watch_btn.setEnabled(not running)
        if running and now["kind"] in _CHANNEL_JOBS:
            self.channel_note.setText(f"{now['topic'] + '  ·  ' if now['kind'] == 'youtube-all' else ''}{(now['stage'] or 'başlıyor').removeprefix('kanal: ')}  ·  {int(time.time() - now['at'])} sn")
            self.channel_note.show()
        if running and now["kind"] == "youtube-watch":
            self.watch_note.setText(f"{now['stage'] or 'başlıyor'}  ·  {int(time.time() - now['at'])} sn")
        self.make_btn.setText("Üretim sürüyor…" if running and now["kind"] == "youtube-film" else "Bir iş sürüyor…" if running else "Videoyu üret")
        self.stop_btn.setVisible(running)
        self.change_btn.setEnabled(not running)
        if running:
            self.job_title.setText(now["topic"][:160] or "Çalışıyorum")
            spent = int(time.time() - now["at"])
            self.job_note.setText(f"{now['stage'] or 'başlıyor'}  ·  {spent // 60} dk {spent % 60:02d} sn")
        if self._film:
            sent = self._film.get("id")
            self.upload_btn.setEnabled(not running and not sent and yc.connected())
            self.upload_btn.setText("YouTube'da" if sent else "Beğendim, YouTube'a yükle")
        if (now["state"], now["note"]) != self._seen:
            self._seen = (now["state"], now["note"])
            if now["state"] in ("done", "failed"):
                self.job_note.setText(now["note"])
                if now["kind"] in _CHANNEL_JOBS:
                    self._fill_accounts()
                    self.channel_note.setText(now["note"])
                    self.channel_note.show()
                if now["kind"] == "youtube-watch":
                    self.watch_note.setText("" if now["video"] else now["note"])
                    if now["video"]:
                        self._show_watched(now["video"])
                self._show_lesson()
                if now["folder"] or now["kind"] == "youtube-upload":
                    self.show_film(now["folder"] or (self._film or {}).get("folder", ""))
            self.resume_btn.setVisible(not running and ys.waiting())
        self.channel.setText(f"Kanal: {yc.channel_name()}" if yc.connected() else "Kanal bağlı değil — Kurulum'dan bağlayabilirsin")

    def show_film(self, folder: str) -> None:
        from core import youtube_channel as yc
        from plugins import youtube_studio as ys
        film = next((f for f in ys._book()["films"] if f["folder"] == folder), None)
        if film is None:
            return
        self._film = film
        d = Path(folder)
        self.player.load(d / "video.mp4", d / "kapak.jpg")
        self.film_title.setText(film["title"])
        try:
            scenes = json.loads((d / "film.json").read_text("utf-8"))["scenes"]
            lines = [(f"{x['name']}: " if x.get("name") else "") + x["text"] for s in scenes for x in s["lines"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            _swallowed(exc)
            lines = ["Senaryo dosyası okunamadı."]
        self.script.setPlainText("\n".join(lines))
        self.about.setPlainText(film["description"] + ("\n\n" + ", ".join(film["tags"]) if film["tags"] else ""))
        self.upload_note.setText(f"Kanalda: https://youtu.be/{film['id']}  ·  {yc.PRIVACY.get(film['privacy'], '')}" if film["id"] else
                                 (f"{'Çocuklara özel' if film['kids'] else 'Herkese yönelik'} olarak {yc.channel_name()} kanalına yüklenir." if yc.connected() else "Yüklemek için önce Kurulum sekmesinden kanalını bağla."))
        self.result.show()
        self.job_title.setText(film["title"])

    # ── Analiz ──────────────────────────────────────────────────────────────
    def _watch_page(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        lay.addWidget(_label("Video analizi", 17, C.WHITE, True))
        lay.addWidget(_label("Bir YouTube bağlantısı yapıştır: FRIDAY videoyu izler, konuşmaları yazar, görüntüleri anlatır ve neden işe yaradığını çıkarır. Kanal adı yazarsan o kanalın en iyilerini izleyip tarzından öğrenir.", 13, C.TEXT_DIM, wrap=True))
        row = QHBoxLayout()
        self.link = QLineEdit()
        self.link.setPlaceholderText("https://www.youtube.com/shorts/…  ya da bir kanal: @kanaladi")
        self.link.setFont(px_font(14))
        self.link.setMinimumHeight(42)
        self.link.setClearButtonEnabled(True)
        self.link.setStyleSheet(f"QLineEdit {{ {_field_css()} }} QLineEdit:focus {{ border-color: {C.PRI}; }}")
        self.link.returnPressed.connect(self._watch)
        row.addWidget(self.link, 1)
        self.watch_btn = _button("İzle ve incele", "primary", self._watch, 42)
        self.watch_btn.setMinimumWidth(140)
        row.addWidget(self.watch_btn)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.watch_note = _label("", 13, C.TEXT_MED, wrap=True)
        row.addWidget(self.watch_note, 1)
        self.watched = self._combo([], "")
        self.watched.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.watched.setMinimumContentsLength(30)
        self.watched.activated.connect(lambda _i: self._show_watched(self.watched.currentData()))
        row.addWidget(self.watched)
        lay.addLayout(row)

        self.reading, rl = _card()
        row = QHBoxLayout()
        row.setSpacing(16)
        self.thumb = QLabel()
        self.thumb.setFixedSize(240, 135)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet(f"background: {C.DARK}; border: 1px solid {C.BORDER}; border-radius: 6px;")
        row.addWidget(self.thumb)
        words = QVBoxLayout()
        words.setSpacing(4)
        self.seen_title = _label("", 16, C.WHITE, True, True)
        self.seen_about = _label("", 12, C.TEXT_DIM, wrap=True)
        words.addWidget(self.seen_title)
        words.addWidget(self.seen_about)
        words.addStretch(1)
        acts = QHBoxLayout()
        acts.addWidget(_button("Bu tarzda kendi videomu yap", "primary", self._use_style, 38))
        acts.addWidget(_button("YouTube'da aç", "dim", lambda: self._seen_id and QDesktopServices.openUrl(QUrl(f"https://www.youtube.com/watch?v={self._seen_id}")), 38))
        acts.addWidget(_button("Hepsini kopyala", "dim", self._copy_all, 38))
        acts.addStretch(1)
        words.addLayout(acts)
        row.addLayout(words, 1)
        rl.addLayout(row)
        self.seen_why = _label("", 14, wrap=True)
        self.seen_why.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        rl.addWidget(self.seen_why)
        self._seen_row = QHBoxLayout()
        self._seen_row.setSpacing(18)
        a, b = QVBoxLayout(), QVBoxLayout()
        self.seen_words = self._text_block(a, "Konuşmalar (transkript)")
        self.seen_scenes = self._text_block(b, "Görüntüler")
        for box in (self.seen_words, self.seen_scenes):
            box.setMinimumHeight(300)
        self._seen_row.addLayout(a, 1)
        self._seen_row.addLayout(b, 1)
        rl.addLayout(self._seen_row)
        self.seen_craft = self._text_block(rl, "Nasıl yapılmış")
        self.seen_craft.setMinimumHeight(220)
        self.reading.hide()
        lay.addWidget(self.reading)
        lay.addStretch(1)
        self._seen_id = ""
        return _scroll(inner)

    def _watch(self) -> None:
        link = self.link.text().strip()
        if not link:
            self.link.setFocus()
            self.watch_note.setText("Önce bağlantıyı yapıştır.")
            return
        self.watch_btn.setEnabled(False)

        def said(got):
            self.watch_note.setText(str(got).removeprefix("[STARTED] "))
            self._tick()
        self._run({"action": "watch", "url": link}, said)

    def _fill_watched(self) -> None:
        from core import youtube_watch as yw
        rows = yw.watched()
        self.watched.clear()
        self.watched.addItem("Daha önce izlenenler", "")
        for w in rows:
            self.watched.addItem(w["title"][:70] or w["id"], w["id"])
        self.watched.setVisible(bool(rows))
        if rows and not self._seen_id:
            self._show_watched(rows[0]["id"])

    def _show_watched(self, vid: str) -> None:
        from core import youtube_watch as yw
        w = yw.kept(vid) if vid else None
        if not w:
            return
        self._seen_id = vid
        self.seen_title.setText(w["title"] or yw.address(vid))
        self.seen_about.setText("  ·  ".join(x for x in (w["channel"], f"{w['views']:,} izlenme".replace(",", ".") if w["views"] else "", f"{w['seconds'] // 60}:{w['seconds'] % 60:02d}" if w["seconds"] else "", w["language"], w["audience"]) if x))
        self.seen_why.setText(w["summary"] + ("\n\nAçılış: " + w["hook"] if w["hook"] else "") + ("\n\nNeden işe yarıyor:\n" + "\n".join(f"•  {x}" for x in w["why"]) if w["why"] else "") + ("\n\nDaha iyi olabilirdi:\n" + "\n".join(f"•  {x}" for x in w["weak"]) if w["weak"] else ""))
        self.seen_words.setPlainText(yw.transcript(w))
        self.seen_scenes.setPlainText("\n\n".join(f"{x['at']}–{x['to']}  {x['seen']}" + (f"\n      Kamera: {x['camera']}" if x["camera"] else "") + (f"\n      Ekranda: {x['words']}" if x["words"] else "") for x in w["scenes"]))
        self.seen_craft.setPlainText("\n\n".join([*(f"{x['at']}  {x['part']}: {x['what']}" for x in w["structure"]), *(f"{n}: {w[k]}" for n, k in (("Karakterler", "characters"), ("Görünüş", "look"), ("Tempo", "rhythm"), ("Ses", "sound"), ("Altyazı", "captions")) if w[k])]))
        self.reading.show()
        self.thumb.clear()

        def picture():
            import httpx
            r = httpx.get(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", timeout=12)
            return r.content if r.status_code == 200 else b""

        def show(got):
            pic = QPixmap()
            if isinstance(got, bytes) and vid == self._seen_id and pic.loadFromData(got):
                self.thumb.setPixmap(pic.scaled(self.thumb.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
        self._later(picture, show)

    def _use_style(self) -> None:
        from core import youtube_watch as yw
        w = yw.kept(self._seen_id)
        if w:
            self._set_like(w["id"], w["title"] or w["id"])
            self.go(0)
            self.topic.setFocus()
            self.job_note.setText("Bu videonun yapılış tarzı örnek alınacak; konu, karakterler ve sözler sana özel olur. Konunu yazıp Videoyu üret'e bas.")

    def _copy_all(self) -> None:
        from core import youtube_watch as yw
        w = yw.kept(self._seen_id)
        if w:
            QGuiApplication.clipboard().setText(yw.as_text(w))

    # ── Kütüphane ───────────────────────────────────────────────────────────
    def _library_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)
        lay.addWidget(_label("Videoların", 17, C.WHITE, True))
        self.films = QListWidget()
        self.films.setViewMode(QListWidget.ViewMode.IconMode)
        self.films.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.films.setMovement(QListWidget.Movement.Static)
        self.films.setWordWrap(True)
        self.films.setSpacing(10)
        from PyQt6.QtCore import QSize
        self.films.setIconSize(QSize(256, 144))
        self.films.setGridSize(QSize(280, 222))
        self.films.setFont(px_font(13))
        self.films.setStyleSheet(f"QListWidget {{ background: transparent; color: {C.TEXT}; border: none; }} QListWidget::item {{ border: 1px solid {C.BORDER}; border-radius: 6px; background: {C.PANEL}; padding: 6px; }}"
                                 f"QListWidget::item:selected {{ border-color: {C.PRI}; color: {C.WHITE}; }}" + scroll_css())
        self.films.itemActivated.connect(self._open_film)
        self.films.itemClicked.connect(self._open_film)
        lay.addWidget(self.films, 1)
        self.no_films = _label("Henüz video yok. Üret sekmesinden ilkini yapabilirsin.", 13, C.TEXT_DIM)
        lay.addWidget(self.no_films)
        self.drawings = _label("", 13, C.TEXT_MED, wrap=True)
        lay.addWidget(self.drawings)
        return page

    def _fill_library(self) -> None:
        from PyQt6.QtGui import QIcon
        from core import youtube_channel as yc, youtube_draw as yd, youtube_film as yf
        from plugins import youtube_studio as ys
        self.films.clear()
        rows = [f for f in ys._book()["films"][::-1] if Path(f["folder"]).is_dir()][:120]
        for f in rows:
            state = f"{yc.PRIVACY.get(f['privacy'], 'kanalda')} · {f['views']} izlenme" if f["id"] else "yüklenmedi"
            it = QListWidgetItem(QIcon(str(Path(f["folder"]) / "kapak.jpg")), f"{f['title'][:58]}\n{state}")
            it.setData(Qt.ItemDataRole.UserRole, f["folder"])
            it.setToolTip(f["title"])
            self.films.addItem(it)
        self.no_films.setVisible(not rows)
        self.films.setVisible(bool(rows))
        names = sorted(yd.stored(yf.HOME))
        self.drawings.setText(f"Çizim kütüphanesi ({len(names)}): {', '.join(n.replace('-', ' ') for n in names[:40])}" if names else "Çizim kütüphanesi boş; el çizimi videolar yaptıkça dolar ve yeniden kullanılır.")

    def _open_film(self, item) -> None:
        self.show_film(item.data(Qt.ItemDataRole.UserRole))
        self.go(0)

    # ── Kanalım ─────────────────────────────────────────────────────────────
    NO_NUMBERS = "Kanalını bağlayınca abone, izlenme, gelir, ülkeler ve öteki bütün sayılar burada görünür."

    def _channel_job(self, params: dict) -> None:
        def said(got):
            text = str(got)
            self.channel_note.show()
            self.channel_note.setText("Ekrandaki onayı bekliyor." if text.startswith("[CONFIRMATION_PENDING]") else text.removeprefix("[STARTED] ")[:600])
            self._tick()
        self._run(params, said)

    def _fill_race(self) -> None:
        """Before the race: what each channel tries. During it: who goes on, when the owner has seen enough."""
        from core import youtube_channel as yc, youtube_film as yf
        from plugins import youtube_studio as ys
        while self.race_box.count():
            w = self.race_box.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.race_rows = []
        book = ys._book()
        lanes, plans, channels = book["race"].get("lanes") or {}, book["plans"], yc.channels()
        self.race_btn.setText("Durumu göster" if lanes else "Yarışı başlat")
        self.race_btn.setEnabled(bool(lanes) or len(channels) > 1)
        if lanes:
            self.race_text.setText("Yarış sürüyor: " + ";  ".join(f"{x['name']}: {x['topic'][:50]}" for x in lanes.values()))
        elif len(channels) < 2:
            self.race_text.setText("Her kanalda başka bir konu denenir, 14 gün sonra hangisinin tuttuğu sayılarla görünür. En az iki bağlı kanal gerekli; yukarıdan yeni kanal açabilirsin.")
        else:
            self.race_text.setText("Her kanala başka bir konu ver. Her gün birer Shorts yapılır; hangisi tutuyorsa onunla devam ederiz.")
        for cid, x in lanes.items():
            self.race_box.addWidget(_button(f"'{x['name']}' ile devam et, ötekileri durdur", "dim", lambda cid=cid: self._race_job({"action": "race_end", "channel": cid}), 34))
        for c in [] if lanes or len(channels) < 2 else channels:
            line, plan = QWidget(), plans.get(c["id"]) or {}
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 0, 0, 0)
            name = _label(c["name"], 13, C.TEXT, True)
            name.setFixedWidth(150)
            topic = QLineEdit(str(plan.get("theme") or ""))
            topic.setPlaceholderText("Konusu, örneğin: ülkeler ve bayraklar")
            topic.setFont(px_font(13))
            topic.setMinimumHeight(36)
            topic.setMaxLength(300)
            topic.setStyleSheet(self.wish.styleSheet())
            kind = self._combo([(f["name"], k) for k, f in yf.FORMATS.items() if k not in ("uzun_belgesel", "podcast", "tanitim")], plan.get("format") or list(yf.FORMATS)[len(self.race_rows) % 7])
            kind.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            kind.setMinimumContentsLength(20)
            row.addWidget(name)
            row.addWidget(topic, 3)
            row.addWidget(kind, 2)
            self.race_rows.append((c["id"], topic, kind))
            self.race_box.addWidget(line)

    def _race(self) -> None:
        if not self.race_rows:
            self._race_job({"action": "race"})
            return
        rows = [(n, " ".join(t.text().replace("=", " ").replace(";", ",").split()), k.currentData()) if k.isEnabled() else (n,) for n, t, k in self.race_rows]
        empty = next((t for _n, t, _k in self.race_rows if not t.text().strip()), None)
        if empty is not None:
            empty.setFocus()
            self.race_text.setText("Her kanala bir konu yaz.")
            return
        self._race_job({"action": "race", "lanes": "; ".join(" = ".join(r) for r in rows), "kids": False})

    def _race_job(self, params: dict) -> None:
        from core import outcome
        self.race_btn.setEnabled(False)

        def said(got):
            text = str(got)
            if text.startswith("[CONFIRMATION_PENDING]"):
                self.race_text.setText("Ekrandaki onayı bekliyor.")
                QTimer.singleShot(15_000, lambda: self._fill_race() if self.isVisible() and self.pages.currentIndex() == 3 else None)
                self.race_btn.setEnabled(True)
                return
            if params["action"] == "race_end" or params.get("lanes"):
                self._fill_race()
            self.race_btn.setEnabled(True)
            self.race_text.setText(outcome.unwrap(text))
        self._run(params, said)

    def _look(self) -> None:
        """The look of the chosen channel. His own is changed only when he says so a second time."""
        from core import youtube_channel as yc
        from plugins import youtube_studio as ys
        cid = yc.channel_id()
        own = (ys._book()["plans"].get(cid) or {}).get("opened") is not True
        if own and self._own_asked != cid:
            self._own_asked = cid
            self.channel_note.setText(f"'{yc.channel_name()}' senin kendi kanalın; FRIDAY ona kendiliğinden dokunmaz. Yine de değişsin istiyorsan düğmeye bir kez daha bas.")
            self.channel_note.show()
            return
        self._own_asked = ""
        self._channel_job({"action": "brand", "topic": self.wish.text().strip(), "own": own})

    def _fill_accounts(self) -> None:
        """Every Gmail in a row of its own, its channels beside it, how each of them stands."""
        from core import youtube_fleet as fl
        from plugins import youtube_studio as ys
        rows = ys._table()
        if rows == self._accounts_shown:
            return
        self._accounts_shown, chosen = rows, self.account.currentData()
        self.account.clear()
        self.account.addItem("Rastgele (benim hesabım hariç)", "")
        while self.mail_box.count():
            w = self.mail_box.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for r in rows:
            mail, mine = r["account"], r["mine"]
            if mail:
                self.account.addItem(mail + ("  (benim, dokunma)" if mine else ""), mail)
            line = QFrame()
            line.setObjectName("mail")
            line.setStyleSheet(f"QFrame#mail {{ border: none; border-top: 1px solid {C.BORDER}; }}")
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 10, 0, 10)
            row.setSpacing(14)
            left = _label(mail or "Hesabı bilinmeyen kanallar", 13, C.TEXT, True)
            left.setFixedWidth(270)
            left.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            row.addWidget(left, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(6)
            for c in r["channels"]:
                one, words = QHBoxLayout(), QVBoxLayout()
                one.setSpacing(8)
                words.setSpacing(4)
                words.addWidget(_label(c["name"], 13, C.WHITE, True))
                words.addWidget(_label(fl.state(c), 12, C.TEXT_MED if c["connected"] and c["daily"] and not c["note"] else C.TEXT_DIM, wrap=True))
                one.addLayout(words, 1)
                if c["connected"] and c["daily"] and c["today"] < c["daily"]:
                    b = _button("Şimdi üret ve yükle", "choice", lambda name=c["name"]: self._channel_job({"action": "now", "channel": name}), 32)
                    b.setToolTip("Bugünün sıradaki videosunu saatini beklemeden üretir ve herkese açık yükler.")
                    one.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
                if mail and not mine:
                    b = _button("Kanalı sil", "dim", lambda name=c["name"], mail=mail: self._channel_job({"action": "delete_channel", "channel": name, "account": mail}), 32)
                    b.setToolTip("Google'ın silme sayfasını açar; şifreyi ve son düğmeyi sen girersin. Geri getirilemez.")
                    one.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
                col.addLayout(one)
            if not r["channels"]:
                col.addWidget(_label("kanal yok" if r["known"] else "kanallarına henüz bakılmadı", 13, C.TEXT_DIM), 0, Qt.AlignmentFlag.AlignTop)
            row.addLayout(col, 1)
            if mail:
                b = _button("Benim hesabım değil, kullan" if mine else "Bu benim, dokunma", "dim", lambda mail=mail, mine=mine: self._mark_mine(mail, not mine), 32)
                b.setToolTip("Senin işaretlediğin hesapta FRIDAY kanal açmaz, var olan kanalına dokunmaz.")
                row.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
            self.mail_box.addWidget(line)
        if not rows:
            self.mail_box.addWidget(_label("Henüz bakılmadı. 'Hesapları tara'ya basınca Chrome'unda açık Gmail'ler ve kanalları burada listelenir.", 13, C.TEXT_DIM, wrap=True))
        self.account.setCurrentIndex(max(0, self.account.findData(chosen)))

    def _mark_mine(self, mail: str, mine: bool) -> None:
        self._run({"action": "accounts", "account": mail, "mine": mine}, lambda got: (self.channel_note.setText(str(got)), self.channel_note.show(), self._fill_accounts()))

    def _choose_channel(self) -> None:
        cid = self.which.currentData()
        if not cid:
            return

        def chosen(got):
            self.channel_note.setText(str(got))
            self.channel_note.show()
            self._no_tiles()
            self.numbers_text.setText("Bu kanalın sayıları için Kanalı incele'ye bas.")
            self._tick()
        self._run({"action": "use_channel", "channel": cid}, chosen)

    def _no_tiles(self) -> None:
        while self.tiles.count():
            w = self.tiles.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()

    def _show_numbers(self, got) -> None:
        """The figures that are looked for first stand large; everything else is written under them."""
        from core import youtube_numbers as yn
        self._no_tiles()
        if isinstance(got, Exception):
            self.numbers_text.setText(f"Sayılar okunamadı: {got}")
            return
        for name, value, under in yn.headline(got):
            box = QFrame()
            box.setObjectName("tile")
            box.setStyleSheet(f"QFrame#tile {{ background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 6px; }}")
            col = QVBoxLayout(box)
            col.setContentsMargins(14, 10, 14, 10)
            col.setSpacing(2)
            col.addWidget(_label(name, 12, C.TEXT_MED))
            col.addWidget(_label(value, 22, C.WHITE, True))
            col.addWidget(_label(under, 12, C.TEXT_DIM, wrap=True))
            self.tiles.addWidget(box, 1)
        self.numbers_text.setText(yn.as_text(got).replace("\n", "\n\n").replace("\n\n  ", "\n   "))

    def _reading_page(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        row = QHBoxLayout()
        row.addWidget(_label("Kanalın", 17, C.WHITE, True))
        self.which = self._combo([], "")
        self.which.setMinimumWidth(190)
        self.which.setToolTip("Bağlı kanalların; seçtiğin kanalın sayıları gösterilir, yeni videolar onun için yapılır.")
        self.which.activated.connect(lambda _i: self._choose_channel())
        row.addWidget(self.which)
        row.addStretch(1)
        self.period = Choice((("7 gün", 7), ("28 gün", 28), ("90 gün", 90), ("1 yıl", 365)), 1)
        self.period.setFixedWidth(330)
        row.addWidget(self.period)
        self.read_btn = _button("Kanalı incele", "primary", self._read, 38)
        row.addWidget(self.read_btn)
        lay.addLayout(row)
        self.channel_note = _label("", 13, C.TEXT_MED, wrap=True)
        self.channel_note.hide()
        lay.addWidget(self.channel_note)
        card, cl = _card()
        row = QHBoxLayout()
        row.addWidget(_label("Gmail hesaplarım ve kanalları", 14, C.WHITE, True), 1)
        self.accounts_btn = _button("Hesapları tara", "dim", lambda: self._channel_job({"action": "accounts"}), 36)
        self.accounts_btn.setToolTip("Chrome'unda açık Gmail hesaplarına ve her birindeki kanallara bakar; hiçbir şeyi değiştirmez.")
        self.gmail_btn = _button("Gmail ekle", "dim", lambda: self._channel_job({"action": "accounts", "add": True}), 36)
        self.gmail_btn.setToolTip("Bir Gmail hesabına daha giriş yapman için pencere açar.")
        self.plan_btn = _button("Her kanala günde 2 Shorts", "choice", lambda: self._channel_job({"action": "schedule", "count": 2, "time": f"{self.first_at.currentText()}, {self.last_at.currentText()}"}), 36)
        self.plan_btn.setToolTip("Bağlı bütün kanallara günde 2, haftada 14 Shorts kurar; önce listeyi gösterip sorar. Saatleri değiştirince de buna bas.")
        self.all_btn = _button("Hepsinde kanal aç", "primary", lambda: self._channel_job({"action": "open_all", "topic": self.wish.text().strip(), "count": 2}), 36)
        self.all_btn.setToolTip("Senin işaretlediğin hesap dışındaki her Gmail'de ayrı bir kanal açar; hepsini tek onayda gösterir. Yarıda kalırsa kaldığı yerden sürer.")
        for b in (self.accounts_btn, self.gmail_btn, self.plan_btn, self.all_btn):
            row.addWidget(b)
        cl.addLayout(row)
        from core import youtube_fleet as fl
        from plugins import youtube_studio as ys
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(_label("Shorts'ların YouTube'da açılacağı saatler", 13, C.TEXT_MED))
        now = fl.hours("", ys._book()["hours"])
        clock = [(t, t) for t in sorted({*now, *(f"{m // 60:02d}:{m % 60:02d}" for m in range(9 * 60, 22 * 60 + 1, 30))})]
        self.first_at, self.last_at = self._combo(clock, now[0]), self._combo(clock, now[1])
        for box in (self.first_at, self.last_at):
            box.setFixedWidth(100)
            box.setToolTip("Seçtikten sonra 'Her kanala günde 2 Shorts'a bas. Kanallar birbirinden onar dakika arayla açılır.")
            row.addWidget(box)
        row.addStretch(1)
        cl.addLayout(row)
        self.mail_box = QVBoxLayout()
        self.mail_box.setSpacing(0)
        cl.addLayout(self.mail_box)
        lay.addWidget(card)
        self.numbers, nl = _card()
        self.tiles = QHBoxLayout()
        self.tiles.setSpacing(12)
        nl.addLayout(self.tiles)
        self.numbers_text = _label(self.NO_NUMBERS, 14, wrap=True)
        self.numbers_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        nl.addWidget(self.numbers_text)
        lay.addWidget(self.numbers)
        card, cl = _card()
        cl.addWidget(_label("Tek kanal aç", 14, C.WHITE, True))
        cl.addWidget(_label("FRIDAY adı, konuyu, hakkında yazısını, profil resmini ve banner'ı hazırlar, kendi hesabın dışındaki bir Google hesabını seçer ve sana gösterir. Onaylarsan kanalı açar. Senin adın ve fotoğrafın kanala konmaz.", 13, C.TEXT_DIM, wrap=True))
        row = QHBoxLayout()
        self.wish = QLineEdit()
        self.wish.setPlaceholderText("Ne hakkında olsun? Boş bırakırsan çocuklar için bir kanal olur")
        self.wish.setFont(px_font(13))
        self.wish.setMinimumHeight(38)
        self.wish.setMaxLength(300)
        self.wish.setStyleSheet(f"QLineEdit {{ {_field_css()} }} QLineEdit:focus {{ border-color: {C.PRI}; }}")
        row.addWidget(self.wish, 1)
        self.new_btn = _button("Yeni kanal aç", "primary", lambda: self._channel_job({"action": "new_channel", "topic": self.wish.text().strip(), "account": self.account.currentData() or ""}), 38)
        self.look_btn = _button("Seçili kanalı tasarla", "choice", self._look, 38)
        self.look_btn.setToolTip("Seçili kanalın hakkında yazısını, banner'ını ve profil resmini yeniler; önce sana gösterir.")
        row.addWidget(self.new_btn)
        row.addWidget(self.look_btn)
        row.addWidget(_button("Kanal bağla", "dim", lambda: self._channel_job({"action": "connect"}), 38))
        cl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(_label("Hesap", 13, C.TEXT_MED))
        self.account = self._combo([("Rastgele (benim hesabım hariç)", "")], "")
        self.account.setMinimumWidth(300)
        self.account.setToolTip("Yeni kanalın açılacağı Google hesabı; Chrome'unda açık olanlar.")
        row.addWidget(self.account)
        row.addStretch(1)
        cl.addLayout(row)
        self._accounts_shown: list | None = None
        self._fill_accounts()
        lay.addWidget(card)
        card, cl = _card()
        row = QHBoxLayout()
        row.addWidget(_label("Kanal yarışı", 14, C.WHITE, True), 1)
        self.race_btn = _button("Yarışı başlat", "primary", self._race, 36)
        row.addWidget(self.race_btn)
        cl.addLayout(row)
        self.race_text = _label("", 13, C.TEXT_MED, wrap=True)
        self.race_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(self.race_text)
        self.race_box = QVBoxLayout()
        self.race_box.setSpacing(8)
        cl.addLayout(self.race_box)
        self.race_rows: list[tuple] = []
        self._own_asked = ""
        lay.addWidget(card)
        card, cl = _card()
        cl.addWidget(_label("Ne işe yarıyor, ne yaramıyor?", 14, C.TEXT_MED, True))
        self.report = _label("", 14, wrap=True)
        self.report.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(self.report)
        lay.addWidget(card)
        self.next_title = _label("Sıradaki videolar için fikirler", 14, C.TEXT_MED, True)
        lay.addWidget(self.next_title)
        self.next_box = QVBoxLayout()
        self.next_box.setSpacing(8)
        lay.addLayout(self.next_box)
        lay.addStretch(1)
        return _scroll(inner)

    def _read(self) -> None:
        self.read_btn.setEnabled(False)
        self.read_btn.setText("İnceliyorum…")

        days = self.period.value()

        def look():
            from core import youtube_numbers as yn
            return yn.everything(days)
        self._later(look, self._show_numbers)

        def done(got):
            self.read_btn.setEnabled(True)
            self.read_btn.setText("Kanalı incele")
            self._show_report(str(got))
        self._run({"action": "analyze"}, done)

    def _show_report(self, said: str = "") -> None:
        from core import youtube_channel as yc
        if yc.connected() and self.numbers_text.text() == self.NO_NUMBERS:
            self.numbers_text.setText("Abone, izlenme, gelir ve öteki bütün sayılar için Kanalı incele'ye bas.")
        self.which.clear()
        for c in yc.channels():
            self.which.addItem(c["name"], c["id"])
        self.which.setVisible(self.which.count() > 0)
        self._fill_race()
        self._fill_accounts()
        from plugins import youtube_studio as ys
        r = ys._book()["report"]
        self.report.setText(r["text"] if r["at"] and (not said or said.startswith(r["text"][:40])) else said or "Henüz inceleme yapılmadı. Birkaç video yayınlandıktan sonra Kanalı incele'ye bas.")
        while self.next_box.count():
            w = self.next_box.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for idea in r["next"]:
            b = _button(idea, "dim", lambda idea=idea: (self.topic.setPlainText(idea), self.go(0)), 40)
            b.setToolTip("Bu konuyla yeni video")
            self.next_box.addWidget(b)
        self.next_title.setVisible(bool(r["next"]))

    # ── Kurulum ─────────────────────────────────────────────────────────────
    KEY_PAGES = {"pexels": "https://www.pexels.com/api/", "pixabay": "https://pixabay.com/api/docs/"}

    def _setup_page(self) -> QWidget:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        lay.addWidget(_label("Kurulum", 17, C.WHITE, True))
        self.needs, self.key_fields = {}, {}
        for key, name in (("node", "Node.js"), ("engine", "Video motoru"), ("voice", "Gemini anahtarı (senaryo ve ses)"), ("local", "Bilgisayardaki sesler (sınırsız, internetsiz)"), ("channel", "YouTube kanalı"), ("pexels", "Pexels (ücretsiz gerçek görüntü)"), ("pixabay", "Pixabay (ücretsiz gerçek görüntü)"), ("series", "Çocuk dizisi")):
            card, cl = _card()
            row = QHBoxLayout()
            mark = _label("", 15, bold=True)
            mark.setFixedWidth(26)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(_label(name, 14, C.WHITE, True))
            text = _label("", 13, C.TEXT_MED, wrap=True)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            words.addWidget(text)
            button = _button("", "choice", lambda key=key: self._setup(key), 36)
            button.setMinimumWidth(150)
            row.addWidget(mark)
            row.addLayout(words, 1)
            row.addWidget(button)
            cl.addLayout(row)
            if key in self.KEY_PAGES:
                field = QLineEdit()
                field.setEchoMode(QLineEdit.EchoMode.Password)
                field.setPlaceholderText("Anahtarı buraya yapıştır")
                field.setFont(px_font(13))
                field.setStyleSheet(f"QLineEdit {{ {_field_css()} }} QLineEdit:focus {{ border-color: {C.PRI}; }}")
                field.textChanged.connect(lambda t, b=button: b.setText("Kaydet" if t.strip() else "Anahtar al"))
                cl.addWidget(field)
                self.key_fields[key] = field
            lay.addWidget(card)
            self.needs[key] = (mark, text, button)
        lay.addStretch(1)
        return _scroll(inner)

    def _check_setup(self) -> None:
        def look():
            from core import gemini, video_studio as vs, youtube_channel as yc
            from plugins import youtube_studio as ys
            from core import youtube_clips as yk, youtube_voices as yv
            s, have = ys._book()["series"], yk.keys()
            stock = {k: (k in have, "Kayıtlı.", "Gerçek görüntülü videolar için biri yeter. Ücretsiz üye ol, anahtarını kopyala, buraya yapıştır.", "Anahtar al") for k in yk.SITES}
            return {"node": (bool(vs.node_exe()), "Kurulu.", "Ücretsiz; nodejs.org'dan LTS sürümünü kur, sonra buraya dön.", "İndirme sayfası"),
                    "engine": (vs.engine_ready(), "Hazır.", "Remotion, ücretsiz; yaklaşık 220 MB, bir kez kurulur.", "Kur"),
                    "voice": (bool(gemini.api_key()), "Kayıtlı.", "Ayarlar'dan ücretsiz Gemini anahtarını ekle.", ""),
                    "local": (yv.local_ready(), "Hazır: 10 ses. Gemini'nin günlük ses hakkı bitince video bunlarla tamamlanır.", "İsteğe bağlı. Supertonic 3, ücretsiz; yaklaşık 400 MB, bir kez iner. Gemini'nin günlük ses hakkı bitince video yarım kalmaz.", "Kur"),
                    "channel": (yc.connected(), f"{yc.channel_name()} bağlı.", yc.SETUP, "Bağla"),
                    **stock,
                    "series": (bool(s["name"]), f"{s['name']}: " + ", ".join(c["name"] for c in s["cast"]), "İstersen her bölümde aynı kalan karakterler yaratırım.", "Dizi kur")}

        def show(got):
            if isinstance(got, Exception):
                return
            for key, (ok, yes, no, press) in got.items():
                mark, text, button = self.needs[key]
                if key in self.key_fields:
                    self.key_fields[key].setVisible(not ok)
                    if self.key_fields[key].text().strip():            # being typed in right now
                        continue
                mark.setText("✓" if ok else "○")
                mark.setStyleSheet(f"color: {C.GREEN if ok else C.ACC}; background: transparent; border: none;")
                text.setText(yes if ok else no)
                button.setText({"channel": "Bağlantıyı kes", "series": "Yeni dizi", "pexels": "Değiştir", "pixabay": "Değiştir"}.get(key, "") if ok else press)
                button.setVisible(bool(button.text()))
                button.setEnabled(True)
        self._later(look, show)

    def _setup(self, key: str) -> None:
        _mark, text, button = self.needs[key]
        if key == "node":
            QDesktopServices.openUrl(QUrl("https://nodejs.org/tr/download"))
            return
        if key in self.KEY_PAGES:
            field = self.key_fields[key]
            typed = field.text().strip()
            if typed:
                from core import youtube_clips as yk
                button.setEnabled(False)

                def kept(got):
                    button.setEnabled(True)
                    text.setText(str(got))
                    if "kaydettim" in str(got):
                        field.clear()
                        self._check_setup()
                self._later(lambda: yk.save_key(key, typed), kept)
            elif button.text() == "Değiştir":
                field.show()
                field.setFocus()
            else:
                QDesktopServices.openUrl(QUrl(self.KEY_PAGES[key]))
                field.setFocus()
            return
        ask = {"engine": {"action": "engine"}, "local": {"action": "local_voices"}, "channel": {"action": "disconnect" if button.text() == "Bağlantıyı kes" else "connect"}, "series": {"action": "series", "topic": self.topic.toPlainText().strip()}}[key]
        button.setEnabled(False)

        def done(got):
            said = str(got)
            button.setEnabled(True)
            text.setText("Ekrandaki onayı bekliyor." if said.startswith("[CONFIRMATION_PENDING]") else said[:900])
            QTimer.singleShot(12_000, lambda: self._check_setup() if self.isVisible() and self.pages.currentIndex() == 4 else None)
        self._run(ask, done)

    # ── the window ──────────────────────────────────────────────────────────
    def showEvent(self, e):                                            # noqa: N802
        super().showEvent(e)
        self._timer.start()
        self._tick()
        self._load_voices()
        self._show_lesson()
        self.topic.setFocus()

    def hideEvent(self, e):                                            # noqa: N802
        self._timer.stop()
        self.player.stop()
        super().hideEvent(e)

    def resizeEvent(self, e):                                          # noqa: N802
        super().resizeEvent(e)
        self._left.setFixedWidth(400 if self.width() >= 1200 else 320)
        self._seen_row.setDirection(QHBoxLayout.Direction.LeftToRight if self.width() >= 1000 else QHBoxLayout.Direction.TopToBottom)
        # beside the words when there is room, above them when there is not
        self._result_row.setDirection(QHBoxLayout.Direction.LeftToRight if self.width() >= 1200 else QHBoxLayout.Direction.TopToBottom)

    def keyPressEvent(self, e):                                        # noqa: N802
        if e.key() == Qt.Key.Key_Escape:
            self.closed.emit()
        else:
            super().keyPressEvent(e)
