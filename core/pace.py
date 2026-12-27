"""How soon FRIDAY answers: the end of a sentence is noticed here, and told to the server at once.

Left alone, Google's server listens to about 0.8 s of silence before it takes a sentence as finished; that wait, not the thinking, is
the longest part of a short answer. The Live API lets the client say so itself (audio_stream_end), and the server answers right away.
So the microphone's sound is followed here on its way out: half a second of quiet after speech ends the sentence.

Where that would be wrong it leaves the decision to the server, as before:
  - the words so far cannot be a whole sentence ("önce müziği kapat ve…");
  - the room never goes quiet (television, crowd): nothing here fires.
When the user turns out to have gone on after all, the pause grows for him; calm sentences bring it back slowly.

Time is counted in sound, not on the clock, so a burst of waiting blocks is judged like the live ones. No Qt here.
The same rules for the phone are in web/pace.js; tests/test_pace.py keeps the two alike.
"""
from __future__ import annotations

import re
import statistics
import time
from collections import deque

RATE = 16000
PAUSE_S = 0.5                    # Google's own advice for a client: not under half a second
MOST_S = 0.8                     # from here on the server is as quick itself
STEP_S = 0.1                     # after a sentence that was cut
CALM = 8                         # so many good ones in a row take half a step back
GOES_ON_S = 1.2                  # speech again within this: it was a breath, not the end
STOPPED_S = 0.5                  # no sound at all arrives any more (key released, muted): over as well
LEAST_VOICE = 3                  # blocks of voice before it counts as speech; a click is one or two
FLOOR_BLOCKS = 90                # ~6 s from which the room's own level is read

_OPEN = {"ve", "veya", "ya", "yada", "ama", "fakat", "ancak", "lakin", "cunku", "yani", "sey", "sonra", "once", "bir", "bu", "su", "o", "ile", "icin",
         "gibi", "eger", "ki", "hem", "en", "daha", "cok", "mesela", "ornegin", "hatta", "ayrica", "diye", "kadar", "gore", "dogru", "ii", "iii", "ee", "eee",
         "e", "aa", "sen", "ben", "bana", "sana", "onu", "bunu", "sunu", "the", "a", "and", "or", "but", "to", "of"}
_LEADS_ON = re.compile(r"(?:[iu]p|ken|arak|erek|inca|ince|unca)$")      # açıp, gelirken, yaparak, bitince


def fold(text: str) -> str:
    return str(text).replace("I", "ı").replace("İ", "i").lower().translate(str.maketrans("ıöüçşğâîû", "ioucsgaiu"))


def unfinished(text: str) -> bool:
    """Can nobody stop here? A Turkish sentence ends in its verb; after these words there is always more."""
    text = str(text).strip()
    if text.endswith(("...", "…", ",", ":", "-")):
        return True
    if text.endswith(("?", "!")):
        return False
    words = re.findall(r"[^\W_]+", fold(text))
    if not words:
        return False
    last = words[-1]
    return last in _OPEN or (len(last) > 3 and len(words) > 1 and bool(_LEADS_ON.search(last)))


class Pace:
    def __init__(self, pause: float | None = None):
        self.pause = min(MOST_S, max(PAUSE_S, pause)) if isinstance(pause, (int, float)) else PAUSE_S
        self._levels: deque[float] = deque(maxlen=FLOOR_BLOCKS)
        self._run = 0                        # voiced blocks in a row
        self.open = False                    # a sentence is being said
        self._quiet = 0.0                    # sound without voice since the last word
        self._since = None                   # sound passed since we ended a sentence, while nothing has answered it
        self._good = 0
        self._words = ""
        self._voice_at = None                # when, on the clock, the last voice went out
        self._tool = False
        self.changed = False                 # the pause has moved: worth keeping
        self.times: deque[float] = deque(maxlen=20)

    # ── on the way out ─────────────────────────────────────────────────────
    def feed(self, pcm: bytes, now: float | None = None) -> bool:
        """One block that is being sent; True when the sentence has just ended."""
        import numpy as np
        x = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32)
        if not len(x):
            return False
        return self.block(float(np.sqrt((x * x).mean())), len(x) / RATE, time.monotonic() if now is None else now)

    def block(self, level: float, seconds: float, now: float) -> bool:
        self._levels.append(level)
        floor = sorted(self._levels)[len(self._levels) // 10]
        voice = level > (max(90.0, 1.8 * floor) if self.open else max(150.0, 3.0 * floor))
        self._run = self._run + 1 if voice else 0
        if self._since is not None:
            self._since += seconds
        if voice and self.open:
            self._quiet, self._voice_at = 0.0, now
            return False
        if self._run >= LEAST_VOICE:
            self._begin(now)
            return False
        if not self.open:
            return False
        self._quiet += seconds
        if self._quiet < self.pause - 1e-6 or unfinished(self._words):
            return False
        self._end()
        return True

    def _begin(self, now: float) -> None:
        if self._since is not None and self._since < GOES_ON_S:         # we ended it too early
            self._good = 0
            if self.pause < MOST_S:
                self.pause, self.changed = min(MOST_S, round(self.pause + STEP_S, 2)), True
        self.open, self._quiet, self._since, self._words, self._voice_at, self._tool = True, 0.0, None, "", now, False

    def _end(self) -> None:
        self.open, self._run, self._since = False, 0, 0.0

    def stopped(self) -> bool:
        """The sound itself has stopped coming (key released, microphone shut): True when that ends a sentence."""
        if not self.open:
            return False
        self._end()
        self._since = None                   # nobody went on by mistake: he let go
        return True

    # ── on the way back ────────────────────────────────────────────────────
    def words(self, text: str) -> None:
        """What the server has written down of the sentence being said."""
        if self.open:
            self._words = text

    def worked(self) -> None:
        """A tool ran before the answer: its time is not the conversation's."""
        self._tool = True

    def answered(self, now: float | None = None) -> float | None:
        """Her first sound; the seconds since the user's last word, None when this is not the first."""
        at, self._voice_at = self._voice_at, None
        if at is None:
            return None
        self.open = False                    # the server was quicker
        if self._since is not None:
            self._since = None
            self._good += 1
            if self._good >= CALM and self.pause > PAUSE_S:
                self.pause, self.changed, self._good = max(PAUSE_S, round(self.pause - STEP_S / 2, 2)), True, 0
        took = (time.monotonic() if now is None else now) - at
        if self._tool or not 0 < took < 20:
            return None
        self.times.append(took)
        return took

    def usual(self) -> float | None:
        return statistics.median(self.times) if len(self.times) >= 3 else None

    def line(self) -> str:
        took = self.usual()
        return "" if took is None else f"Sen susunca {took:.1f} saniyede cevap veriyor (son {len(self.times)} cevabın ortası).".replace(".", ",", 1)


# ── the one of this computer ───────────────────────────────────────────────
NS = "voice_pace"
_one: Pace | None = None


def mine() -> Pace:
    global _one
    if _one is None:
        from memory.config_manager import get_plugin_setting
        _one = Pace(get_plugin_setting(NS, "pause"))
    return _one


def keep(pace: Pace) -> None:
    """The pause that suits him, for the next start."""
    from memory.config_manager import save_plugin_config
    pace.changed = False
    save_plugin_config(NS, {"pause": pace.pause})
