"""What the user was saying when the line broke, to be said again to the new one.

A Live connection ends without asking: the network blinks, the server turns over. FRIDAY was back within a second or two, but the sentence
in that second was gone, and the user had to notice by himself that nobody was going to answer. So the sound of the sentence being said is
kept until something answers it (a voice, a tool, the end of the turn), and handed to the next connection once.

In memory only, a few seconds of it, dropped with the answer. One sentence is given once: a command must not run twice.
"""
from __future__ import annotations

from collections import deque

RATE = 16000
BEFORE_S, MOST_S, OLD_S = 0.5, 14.0, 20.0
LEAST_S = 0.35                                # less speech than this is a cough


class LastWords:
    def __init__(self):
        self._before: deque[bytes] = deque()
        self._said: list[bytes] = []
        self._open = False
        self._voice_s = 0.0
        self._at = -1e9

    @staticmethod
    def _long(blocks) -> float:
        return sum(len(b) for b in blocks) / 2 / RATE

    def sent(self, pcm: bytes, speaking: bool, now: float) -> None:
        """A block that went out; `speaking`: the sentence is being said (core/pace.py)."""
        if speaking and not self._open and self._said and now - self._at > 2.5:
            self._said, self._voice_s = [], 0.0                       # a new sentence; nobody answered the old one, and he went on
        self._open = speaking
        if speaking:
            if not self._said:
                self._said = list(self._before)
            self._said.append(pcm)
            self._voice_s += len(pcm) / 2 / RATE
            self._at = now
        elif self._said and now - self._at < 0.7:
            self._said.append(pcm)                                    # the silence that ends it belongs to it
        self._before.append(pcm)
        while self._long(self._before) > BEFORE_S:
            self._before.popleft()
        if self._said and self._long(self._said) > MOST_S:
            del self._said[0]

    def answered(self) -> None:
        self._said, self._voice_s, self._open = [], 0.0, False

    def take(self, now: float) -> list[bytes]:
        """For the new connection: the unanswered sentence, once; [] when there is none or it is old."""
        said = self._said if self._voice_s >= LEAST_S and now - self._at < OLD_S else []
        self.answered()
        self._before.clear()
        return said
