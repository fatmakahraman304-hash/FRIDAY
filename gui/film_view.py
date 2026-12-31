"""What takes the middle of the window for a while and gives it back: a film or a picture (`FilmView`), and what the camera sees (`CameraView`).

A film is drawn into a scene and not into Qt's own video widget: that one is a window of the system's, and whatever opens over it lies under it. The sound of a
YouTube film comes from an address of its own, so then there are two players, and the sound is put back beside the picture whenever it has drifted away.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QEvent, QSizeF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from gui.style import hud_font
from gui.theme import HAVE_VIDEO, C, QAudioOutput, QGraphicsVideoItem, QMediaPlayer

DRIFT = 300                                      # milliseconds the sound may be away from the picture: less cannot be heard, and putting it right can
LARGEST = 2.0                                    # a small picture is not blown up further than this


def _bar(title: str) -> tuple[QHBoxLayout, QLabel]:
    """The row over a view: its name at the left, room for buttons at the right."""
    row, name = QHBoxLayout(), QLabel(title)
    name.setFont(hud_font(8, QFont.Weight.Bold))
    name.setStyleSheet(f"color: {C.PRI}; background: transparent;")
    row.setContentsMargins(8, 5, 8, 5)
    row.addWidget(name)
    row.addStretch()
    return row, name


def _button(text: str, then) -> QPushButton:
    button = QPushButton(text)
    button.setFont(hud_font(8, QFont.Weight.Bold))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet(f"QPushButton {{ color: {C.TEXT_DIM}; background: transparent; border: none; padding: 2px 6px; }} QPushButton:hover {{ color: {C.PRI}; }}")
    button.clicked.connect(lambda _checked=False: then())
    return button


class CameraView(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"CameraView {{ background: {C.DARK}; }}")
        bar, _name = _bar("◈  KAMERA GÖRÜNTÜSÜ")
        bar.addWidget(_button("✕  KAPAT", self.closed.emit))
        self._seen = QLabel()
        self._seen.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._seen.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addLayout(bar)
        column.addWidget(self._seen, 1)

    def show_frame(self, jpeg: bytes) -> None:
        picture = QPixmap()
        if picture.loadFromData(jpeg) and self._seen.width() > 1 < self._seen.height():
            self._seen.setPixmap(picture.scaled(self._seen.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def clear(self) -> None:
        self._seen.clear()


class FilmView(QWidget):
    closed = pyqtSignal()                        # the cross was pressed, or the film could not be played
    sounds = pyqtSignal(bool)                    # its sound is to be heard now, or no more: the microphone closes for as long
    said = pyqtSignal(str)                       # for the user
    touched = pyqtSignal(object, str)            # the picture was pressed: (it, its name)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"FilmView {{ background: {C.BG}; }}")
        # Read by other threads, so they are plain values and not asked of the players.
        self.kind = ""                           # "video", "image", or "" when nothing is shown
        self._at = self._long = 0
        self._speed, self._paused, self._name, self._silent = 1.0, False, "", True
        bar, self._title = _bar("")
        self._sound_button = _button("", lambda: self.set_muted(not self._silent))
        bar.addWidget(self._sound_button)
        bar.addWidget(_button("✕  KAPAT", self.closed.emit))
        self._scene = QGraphicsScene(self)
        self._picture = QGraphicsPixmapItem()
        self._picture.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.addItem(self._picture)
        self._view = QGraphicsView(self._scene)
        self._view.setFrameShape(QGraphicsView.Shape.NoFrame)
        self._view.setStyleSheet("background: #000; border: none;")
        for hide in (self._view.setHorizontalScrollBarPolicy, self._view.setVerticalScrollBarPolicy):
            hide(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._view.viewport().installEventFilter(self)
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 6, 8, 8)
        column.setSpacing(4)
        column.addLayout(bar)
        column.addWidget(self._view, 1)
        self._film = self._player = self._sound = None         # made with the first film: a computer without a speaker may refuse
        self._split = False                      # the sound comes from an address of its own
        self._beside = QTimer(self)
        self._beside.setInterval(1000)
        self._beside.timeout.connect(self._keep_beside)

    # ── the players ──────────────────────────────────────────────────────────
    def _make_players(self) -> None:
        self._film = QGraphicsVideoItem()
        self._film.nativeSizeChanged.connect(lambda _size: self.fit())
        self._scene.addItem(self._film)
        self._player, self._sound = QMediaPlayer(self), QMediaPlayer(self)
        self._outputs = QAudioOutput(self), QAudioOutput(self)
        self._player.setVideoOutput(self._film)
        for player, output in zip((self._player, self._sound), self._outputs):
            output.setMuted(True)
            player.setAudioOutput(output)
        self._player.positionChanged.connect(lambda at: setattr(self, "_at", int(at)))
        self._player.durationChanged.connect(lambda long: setattr(self, "_long", int(long)))
        self._player.playbackStateChanged.connect(lambda state: setattr(self, "_paused", state == QMediaPlayer.PlaybackState.PausedState))
        self._player.errorOccurred.connect(self._broke)

    def _running(self) -> list:
        """The players of the film that is on; none for a picture."""
        return [] if self.kind != "video" else [self._player, self._sound] if self._split else [self._player]

    def _broke(self, *_what) -> None:
        self.said.emit(f"SYS: Video oynatılamadı: {self._player.errorString() or 'neden belli değil'}.")
        self.closed.emit()

    def _keep_beside(self) -> None:
        if self._split and self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and abs(self._sound.position() - self._player.position()) > DRIFT:
            self._sound.setPosition(self._player.position())

    # ── showing ──────────────────────────────────────────────────────────────
    def play(self, source: str, title: str = "", muted: bool = True, audio_source: str = "") -> bool:
        if not HAVE_VIDEO:
            self.said.emit("SYS: Bu bilgisayardaki Qt video gösteremiyor.")
            return False
        self.stop()
        if self._player is None:
            self._make_players()
        self.kind, self._split, self._name = "video", bool(audio_source), title
        self._title.setText(f"▶  {title[:44] or 'VİDEO'}")
        self._film.setVisible(True)
        self._sound_button.setVisible(True)
        self._player.setSource(QUrl.fromLocalFile(source) if Path(source).exists() else QUrl(source))
        if self._split:
            self._sound.setSource(QUrl(audio_source))
            self._beside.start()
        self.set_muted(muted)
        self.set_speed(1.0)
        for player in self._running():
            player.play()
        return True

    def show_picture(self, path: str, title: str = "") -> bool:
        picture = QPixmap(path)
        if picture.isNull():
            self.said.emit(f"SYS: '{Path(path).name}' gösterilemedi; bu resim türü okunamıyor.")
            return False
        self.stop()
        self.kind, self._name = "image", title
        self._title.setText(f"◧  {title[:44] or 'GÖRSEL'}")
        self._sound_button.setVisible(False)
        self._picture.setPixmap(picture)
        self._picture.setVisible(True)
        self._view.setToolTip("Büyütmek için tıkla")
        self.fit()
        return True

    def stop(self) -> None:
        """Nothing is shown and nothing is kept: a photograph is many megabytes."""
        self._beside.stop()
        for player in filter(None, (self._player, self._sound)):
            player.stop()
            player.setSource(QUrl())
        if self._film is not None:
            self._film.setVisible(False)
        self._picture.setPixmap(QPixmap())
        self._picture.setVisible(False)
        self._view.setToolTip("")
        self.kind, self._split, self._at, self._long, self._paused, self._speed = "", False, 0, 0, False, 1.0
        self.set_muted(True)

    def fit(self) -> None:
        """As large as the place allows, in its own shape."""
        film, room = self.kind == "video", self._view.viewport().size()
        whole = self._film.nativeSize() if film else QSizeF(self._picture.pixmap().size())
        if not self.kind or whole.isEmpty():
            return
        scale = min(room.width() / whole.width(), room.height() / whole.height())
        if film:
            self._film.setSize(whole * scale)
        else:
            self._picture.setScale(min(scale, LARGEST))
        shown = self._film if film else self._picture
        self._scene.setSceneRect(shown.sceneBoundingRect())
        self._view.centerOn(shown)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseButtonRelease and self.kind == "image":
            self.touched.emit(self._picture.pixmap(), self._name)
        return super().eventFilter(watched, event)

    # ── orders ───────────────────────────────────────────────────────────────
    def set_muted(self, muted: bool) -> None:
        self._silent = bool(muted) or self.kind != "video"
        for output in self._outputs if self._player is not None else ():
            output.setMuted(self._silent)
        self._sound_button.setText("🔇  SES KAPALI" if self._silent else "🔊  SES AÇIK")
        self.sounds.emit(not self._silent)

    def set_speed(self, rate: float) -> None:
        for player in self._running():
            player.setPlaybackRate(rate)
            self._speed = rate

    def pause(self, paused: bool) -> None:
        for player in self._running():
            player.pause() if paused else player.play()

    def seek(self, seconds: float, relative: bool) -> None:
        for player in self._running()[:1]:
            to = seconds * 1000 + (player.position() if relative else 0)
            to = int(max(0, min(to, player.duration() - 500) if player.duration() > 500 else to))
            for each in self._running():
                each.setPosition(to)
            self._at = to

    def state(self) -> dict:
        """What is on, and where it is. Any thread."""
        return {"kind": self.kind, "position": self._at / 1000, "duration": self._long / 1000, "speed": self._speed, "paused": self._paused}
