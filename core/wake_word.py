""""Hey FRIDAY", heard on this computer without the internet (Vosk's small English model, 16 kHz sound)."""
from __future__ import annotations

import json
import os
import queue
import threading
from importlib.util import find_spec
from pathlib import Path

from core.swallowed import note as _swallowed

MODEL_NAME = "vosk-model-small-en-us-0.15"
KEYPHRASES = ("hey friday", "hello friday", "hey fry day")
DEFAULT_THRESHOLD = 0.8                          # how sure the ear must be of each word
SAMPLE_RATE = 16000
_PARTS = ("am/final.mdl", "conf/model.conf", "graph/Gr.fst")       # a model without one of these was not fully downloaded


def _model_path() -> Path | None:
    """Where Vosk itself would find the model; looked up here because loading Vosk just to ask takes long."""
    homes = (os.getenv("VOSK_MODEL_PATH"), "/usr/share/vosk", Path.home() / "AppData/Local/vosk", Path.home() / ".cache/vosk")
    return next((model for home in homes if home and all(((model := Path(home) / MODEL_NAME) / part).is_file() for part in _PARTS)), None)


def is_ready() -> bool:
    return find_spec("vosk") is not None and _model_path() is not None


def install_and_download(logger=print, notify=None) -> tuple[bool, str]:
    """When the user turns it on: the package and its model. (did it work, a sentence for the user)."""
    try:
        if find_spec("vosk") is None:
            from core.installer import _pip
            if not _pip("vosk", log=logger):
                return False, "Çevrimdışı ses tanıyıcı kurulamadı."
        from vosk import Model
        for tell in filter(None, (logger, notify)):
            tell("Hey FRIDAY için çevrimdışı ses modeli hazırlanıyor…")
        Model(model_name=MODEL_NAME)
    except (Exception, SystemExit) as exc:       # noqa: BLE001 - Vosk ends the program when its download fails
        return False, f"Ses modeli kurulamadı: {exc}"
    return (True, "Hazır. Uyandırmak için ‘Hey FRIDAY’ de.") if is_ready() else (False, "Ses modeli bulunamadı.")


class WakeWordDetector:
    """Listens on a thread of its own to what `feed` gives it and calls `on_detect` from there. What it still holds is of no worth once `reset` has been
    called: every piece of sound carries the number of the listening it belongs to, and an old number is thrown away."""

    WAITING = 50                                 # pieces of sound that may wait; the microphone never does

    def __init__(self, on_detect, threshold: float = DEFAULT_THRESHOLD, logger=print, notify=None):
        self._found, self._sure = on_detect, threshold
        self._log, self._notify = logger, notify or (lambda _line: None)
        self._queue: queue.Queue = queue.Queue(self.WAITING)
        self._model, self._listening = None, 0

    @property
    def ready(self) -> bool:
        return self._model is not None

    def start(self) -> bool:
        if self.ready:
            return True
        try:
            from vosk import KaldiRecognizer, Model
            if (path := _model_path()) is None:
                raise FileNotFoundError(MODEL_NAME)
            model = KaldiRecognizer(Model(str(path)), SAMPLE_RATE, json.dumps([*KEYPHRASES, "[unk]"]))
            model.SetWords(True)
        except Exception as exc:                 # noqa: BLE001
            self._log(f"Uyandırma sözü: model açılamadı — {exc}")
            self._notify('"Hey FRIDAY" dinlenemiyor; ekrandaki düğmeyle uyandırabilirsin.')
            return False
        self._model, self._queue = model, queue.Queue(self.WAITING)
        threading.Thread(target=self._listen, args=(self._queue, model), name="friday-wake-word", daemon=True).start()
        self._log("Uyandırma sözü: 'Hey FRIDAY' dinleniyor.")
        return True

    def stop(self) -> None:
        """The thread ends, and the model is let go."""
        self.reset()
        self._model = None
        try:
            self._queue.put_nowait(None)         # wakes the thread, which then ends
        except queue.Full as exc:                # it has enough to wake up to
            _swallowed(exc)

    def reset(self) -> None:
        """Forget all that was heard: called when the assistant goes to sleep, so that words from before cannot wake her."""
        self._listening += 1

    def feed(self, frame) -> None:
        """From the microphone's own thread: the sound is copied, or dropped when too much waits already."""
        if not self.ready:
            return
        try:
            self._queue.put_nowait((self._listening, (frame[:, 0] if getattr(frame, "ndim", 1) > 1 else frame).copy()))
        except queue.Full as exc:
            _swallowed(exc)

    def _said_it(self, model) -> bool:
        """The last words of what was understood are one of the phrases, each surely heard. What stands before them may be older talk."""
        words = json.loads(model.Result()).get("result") or []
        for phrase in KEYPHRASES:
            last = words[-len(phrase.split()):]
            if " ".join(word.get("word", "") for word in last) == phrase and all(word.get("conf", 0) >= self._sure for word in last):
                return True
        return False

    def _listen(self, sounds: queue.Queue, model) -> None:
        mine = None
        while (piece := sounds.get()) is not None and self._model is model:
            number, sound = piece
            if number != self._listening:
                continue
            try:
                if mine != number:               # the model keeps what it heard last, and would find the same words again and again
                    model.Reset()
                    mine = number
                if model.AcceptWaveform(sound.astype("int16").tobytes()) and self._said_it(model) and number == self._listening and self._model is model:
                    self.reset()                 # one call wakes once
                    self._found()
            except Exception as exc:             # noqa: BLE001
                self._log(f"Uyandırma sözü: {type(exc).__name__}: {exc}")
