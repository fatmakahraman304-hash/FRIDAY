"""
Telling the user's voice apart from our own coming back through the speakers.

Two callers need it. While FRIDAY speaks, the microphone callback asks whether
somebody is talking over her, so she can stop. For a moment after a reply ends
the speakers are still finishing it, and the same question decides whether a
microphone block is her last sentence or an instant answer.

How it decides
--------------
A level test cannot work: how loud the echo is depends on the volume, the desk
and the room. Comparing only the *timbre* of a block with everything played in
the last second and a half does not work either: speech visits every timbre
within a second, so a person's block always resembles something she just said.
(That was the previous version. On synthesised Turkish speech in a simulated
room it did not notice a person talking four times louder than the echo.)

So the two sounds are laid on one clock:

1. **Delay.** Playback and microphone are both cut into 16 ms frames of 20
   speech bands. Sliding one over the other finds how late the echo arrives;
   that is the device buffer plus the air, and it is constant.
2. **Expected echo.** With the delay known, each microphone frame has exactly
   one stretch of playback that can explain it (plus the room's reverberation).
   How strongly each band comes back is learned from what the room does.
3. **What is left.** A frame belongs to someone else when much of it is well
   above the echo expected at that instant, in the pauses between our words and
   in the bands where our own voice is weak at that moment.
4. **Evidence.** Speech has gaps too, so single blocks are added up rather than
   required to follow each other without a break.

Before anyone is interrupted two more questions are asked. Is it our own voice,
only louder? A speaker was turned up, or Windows turned the microphone up by
itself: then all of it rises together, or rises and falls with what we play. And
is it a person at all? Typing, a door, rain or a vacuum cleaner is not.

Measured on recordings of real devices in real rooms (AEC Challenge: 38 devices,
11 minutes of echo, 20 people talking over it) and household sounds (ESC-50),
none of which are in this repository: every person noticed, 18 of 20 within a
second; about one wrong stop in two minutes, all of them on three devices; typing
stopped her in 1 room of 17 (it was 14).
"""

from __future__ import annotations

import time

import numpy as np

from core.swallowed import note as _swallowed

_HOP = 0.016                                # seconds per frame
_BANDS = 20
_EDGES = np.geomspace(200, 7000, _BANDS + 1)
_RING = 512                                 # frames remembered (~8 s)
_MAX_LAG = 60                               # an echo arrives within ~1 s
_ALIGN = 256                                # frames compared to find the delay
_MIN_ALIGN = 60                             # ...and the least that says anything
_GOOD_MATCH = 0.35                          # below this there is no echo to align with

_WARM = 15                                  # blocks of our own echo before judging anyone
_LEARN = 125                                # blocks the room's estimate rests on (~8 s)
_SMEAR = 2                                  # frames of uncertainty in the delay
_SMEAR_EARLY = 8                            # ...until this sentence's own delay is known
_TAIL, _TAIL_FRAMES = 0.7, 14               # how the room lets a sound die away
_MARGIN = 2.5                               # power above the expected echo that counts
_SHARE = 0.4                                # share of a frame that must be unexplained
_QUIET = 3e-8                               # power under which a band is silent

_CERTAIN = 4.0                              # evidence that stops a sentence (~0.3 s of speech)
_MAYBE = 2.0                                # evidence worth lowering our voice for
_SAME_SHAPE_SHORT = 0.6                     # ...within the last twelve frames
_SAME_SHAPE = 0.75                          # spread of log-ratios of an echo that only got louder
_WORDS = 0.01                               # what we play counts for the room only within this of its loudest
_VOICE = -0.5                               # below this it was typing, rain or a vacuum cleaner, not a person (see _voice_like)
_UNLIKE, _INSISTS = -2.0, 1.5               # someone whose voice falls just short is believed the second or third time
_LOW = 0.6                                  # a voice keeps most of its sound under 830 Hz; keys, water and paper do not
_OURS = ((12, 0.85), (24, 0.75), (36, 0.72))   # resemblance to what we play, over so many frames, that no person over it reaches
_RELEARN_RUN = 28                           # a 'voice' lasting this long means the room changed


class _Frames:
    """Band powers of one sound stream, addressed by absolute time."""

    def __init__(self) -> None:
        self.ring = np.zeros((_RING, _BANDS), np.float32)
        self.end = 0.0                      # when the last sample is due
        self.last = -1                      # index of the newest frame
        self.count = 0                      # frames since the stream last started
        self._rest = np.zeros(0, np.float32)

    def restart(self, when: float, hop: int) -> None:
        self.end, self.count = when, 0
        self._rest = np.zeros(hop, np.float32)

    def add(self, x: np.ndarray, sr: int, end: float) -> np.ndarray:
        """Append samples ending at `end`. Returns the indexes of the new frames."""
        hop = int(sr * _HOP)
        self.end = end
        y = np.concatenate([self._rest, x])
        n = max(0, len(y) - hop) // hop
        if n < 1:
            self._rest = y
            return np.zeros(0, int)
        power = _powers(y[:(n + 1) * hop], sr)
        self._rest = y[n * hop:]
        first = round((end - len(self._rest) / sr - (n - 1) * _HOP) / _HOP)
        if self.last < 0 or first > self.last + _RING or first < self.last - _RING:
            self.ring[:] = 0
        elif first > self.last + 1:
            self.ring[np.arange(self.last + 1, first) % _RING] = 0
        at = np.arange(first, first + n)
        self.ring[at[-_RING:] % _RING] = power[-_RING:]
        self.last = first + n - 1
        self.count += n
        return at[-_RING:]

    def get(self, at: np.ndarray) -> np.ndarray:
        """The frames at these indexes; silence where nothing is remembered."""
        out = self.ring[at % _RING].copy()
        out[(at > self.last) | (at <= self.last - _RING)] = 0
        return out


_filters: dict[int, tuple[np.ndarray, np.ndarray]] = {}


def _powers(x: np.ndarray, sr: int) -> np.ndarray:
    """Power per band of every 32 ms window, 16 ms apart. The rate does not matter."""
    hop = int(sr * _HOP)
    n = hop * 2
    if sr not in _filters:
        freqs = np.fft.rfftfreq(n, 1 / sr)
        mix = np.zeros((_BANDS, len(freqs)), np.float32)
        for b in range(_BANDS):
            inside = (freqs >= _EDGES[b]) & (freqs < _EDGES[b + 1])
            if not inside.any():
                inside[np.abs(freqs - (_EDGES[b] + _EDGES[b + 1]) / 2).argmin()] = True
            mix[b] = inside / inside.sum()
        _filters[sr] = np.hanning(n).astype(np.float32), mix.T
    window, mix = _filters[sr]
    windows = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * window
    return ((np.abs(np.fft.rfft(windows, axis=1)) ** 2 / n) @ mix).astype(np.float32)


def _samples(pcm) -> np.ndarray:
    return np.asarray(pcm, dtype=np.float32).ravel() / 32768.0


def _rooms_file():
    from core.identity import data_home
    return data_home() / "oda-sesi.json"


def _rooms() -> dict:
    from core import statefile
    return statefile.read(_rooms_file(), {}, {"*": {"lag": statefile.Must(0), "gain": statefile.Must([0.0]), "heard": False, "volume": 0, "at": 0.0}})


def known_room(devices: str, volume: int | None) -> dict | None:
    """The room as it was with this microphone and this speaker, when the speaker is about as loud as then: her voice comes back
    louder after it was turned up, and would be taken for somebody else's."""
    kept = _rooms().get(devices)
    return kept if kept and volume is not None and abs(kept["volume"] - volume) <= 5 else None


def keep_room(devices: str, volume: int | None, guard: EchoGuard) -> bool:
    from core import statefile
    room = guard.room()
    if room is None or volume is None:
        return False
    with statefile.changing(_rooms_file()):
        rooms = {**_rooms(), devices: {**room, "volume": int(volume), "at": time.time()}}
        newest = dict(sorted(rooms.items(), key=lambda kv: -kv[1]["at"])[:6])
        return statefile.write(_rooms_file(), newest)


ACTIVE: EchoGuard | None = None             # the running session's guard, for the audit


class EchoGuard:
    """Classifies microphone blocks while the assistant is speaking.

    `note_output()` from the playback path with what really goes to the speaker,
    `is_user_speech()` from the microphone callback, `cutting_in()` with its
    answer to learn whether that is enough to stop for. A few milliseconds each.
    """

    def __init__(self) -> None:
        self._out, self._mic = _Frames(), _Frames()
        self._noise: np.ndarray | None = None       # the room when nobody speaks, per band
        self._recent: np.ndarray | None = None
        self._lag: int | None = None                # frames between playing a sound and hearing it
        self._loud = np.zeros(_BANDS, np.float32)   # how loud what we play gets, per band
        self._hints = 0.0                           # several near misses in a row are a person after all
        self._ratios: list[np.ndarray] = []         # recent microphone/playback power, echo only
        self._gain: np.ndarray | None = None        # the echo to expect per band; learned
        self._blocks = 0
        self._run = 0
        self._evidence = 0.0
        self._echo_heard = False                    # does her voice come back at all (speaker) or not (headphones)?
        self.stops = 0                              # how often somebody talking over her stopped her
        self._early = 0                             # stops in a row right after starting to speak

    @property
    def playing(self) -> bool:
        """True while there is something of ours that could still come back."""
        return self._out.last >= 0

    @property
    def calibrated(self) -> bool:
        return self._gain is not None

    @property
    def delay(self) -> float | None:
        """Seconds between handing a sound over and hearing it back."""
        return None if self._lag is None else self._lag * _HOP

    def describe(self) -> tuple[bool, str]:
        """(ready to notice a person, what the user reads about it)"""
        if not self.calibrated:
            return False, "FRIDAY'in sesi hoparlörden nasıl dönüyor henüz ölçülmedi (birkaç saniye konuşunca ölçer)"
        heard = f", {self.delay:.2f} sn sonra geri duyuyor" if self._echo_heard else "; mikrofona geri dönmüyor (kulaklık gibi)"
        return True, f"kendi sesini tanıyor{heard}; üstüne konuşunca {self.stops} kez sustu"

    def room(self) -> dict | None:
        """What was learned about this room, to begin the next start with; None before anything was."""
        if self._gain is None or self._lag is None or len(self._ratios) < _WARM:
            return None
        return {"lag": int(self._lag), "gain": [round(float(g), 6) for g in self._gain], "heard": bool(self._echo_heard)}

    def begin_with(self, room: dict) -> bool:
        """Start from what an earlier run learned. Without it nobody can stop the first sentence after a start: the first
        second and a half goes into measuring. Learning goes on; a room that is not the same any more is learned again."""
        try:
            gain, lag = np.asarray(room["gain"], np.float32), int(room["lag"])
        except (KeyError, TypeError, ValueError):
            return False
        if self.calibrated or gain.shape != (_BANDS,) or not np.isfinite(gain).all() or (gain < 0).any() or gain.max() <= 0 or not 0 <= lag < _MAX_LAG:
            return False
        self._gain, self._lag, self._echo_heard = gain, lag, room.get("heard") is True
        return True

    def reset(self) -> None:
        """Playback stopped: drop the sounds, keep what was learned about the room."""
        self._out, self._mic = _Frames(), _Frames()
        self._run, self._evidence = 0, 0.0

    # ── the entry points ────────────────────────────────────────────────────

    def note_output(self, pcm, sr: int, when: float | None = None) -> None:
        """Record what is being handed to the speaker."""
        try:
            now = time.monotonic() if when is None else when
            x, out = _samples(pcm), self._out
            # The device takes a few blocks ahead and plays them back to back, so within
            # a sentence the clock is the audio itself. Only a gap starts it again.
            if now > out.end + 0.005 or out.end - now > 1.5:
                out.restart(now, int(sr * _HOP))
            out.add(x, sr, out.end + len(x) / sr)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)      # never let bookkeeping disturb playback

    def is_user_speech(self, pcm, sr: int, level: float = 1.0, when: float | None = None) -> bool:
        """True if this microphone block holds a voice that is not our echo."""
        try:
            if not self.playing:
                return level >= 0.06        # nothing of ours is out there: any sound is theirs
            now = time.monotonic() if when is None else when
            return self._judge(_samples(pcm), sr, now)
        except Exception as _swallowed_exc:
            _swallowed(_swallowed_exc)
            return False                    # any doubt: do not interrupt

    def cutting_in(self, voice: bool) -> str:
        """Add one block's answer to the evidence: "" (no one), "maybe" or "yes"."""
        self._evidence = min(_CERTAIN, self._evidence + 1) if voice else max(0.0, self._evidence - 0.5)
        if self._evidence >= _CERTAIN:
            self._evidence = 0.0
            try:
                if self._only_louder():
                    return ""
                like = self._voice_like()
                self._hints = max(0.0, 0.8 * self._hints + like - _UNLIKE)
                if like < _VOICE and self._hints < _INSISTS:
                    return ""
                self._hints = 0.0
                # Cut off right after starting, twice in a row: more likely a room this guard
                # no longer knows (headphones pulled out) than a person. Learn it again, or
                # no sentence would ever be finished.
                early = self._mic.count < 2 * _MIN_ALIGN
                self._early = self._early + 1 if early else 0
                if self._early >= 2:
                    self._early = 0
                    self._forget_room()
                self.stops += 1
                return "yes"
            except Exception as _swallowed_exc:
                _swallowed(_swallowed_exc)
                return ""
        return "maybe" if self._evidence >= _MAYBE and self._low_share(12) > _LOW else ""

    # ── how it is decided ───────────────────────────────────────────────────

    def _judge(self, x: np.ndarray, sr: int, now: float) -> bool:
        mic, due = self._mic, self._mic.end + len(x) / sr
        if abs(now - due) > 0.12:           # the first block, or the microphone paused
            mic.restart(now, int(sr * _HOP))
            due = now
        else:                               # callbacks arrive unevenly, the samples do not
            due += 0.03 * (now - due)
        at = mic.add(x, sr, due)
        if not len(at):
            return False
        heard = mic.get(at)
        # The room's own noise is the quietest the sound gets, once smoothed: the lowest
        # single frame of plain noise lies far under its average.
        self._recent = heard.mean(0) if self._recent is None else 0.7 * self._recent + 0.3 * heard.mean(0)
        low = np.maximum(self._recent, 1e-9)
        self._noise = low if self._noise is None else np.minimum(self._noise * 1.01, low)
        self._blocks += 1
        if self._blocks % 4 == 0:
            self._align()
        if self._lag is None:
            return False

        ours = self._expected(at)
        if self._gain is not None:
            floor = self._noise * 6 + _QUIET
            active = heard > floor
            weight = np.sqrt(heard) * active
            beyond = heard > _MARGIN * self._gain * ours + floor
            share = (weight * beyond).sum(1) / np.maximum(weight.sum(1), 1e-9)
            if ((share > _SHARE) & (active.sum(1) >= 4)).sum() * 2 >= len(at):
                # Learning from this block would teach the guard to ignore the person.
                self._run += 1
                person = self._run <= _RELEARN_RUN
                if not person:                   # nobody talks that long without a breath: the room has changed
                    self._forget_room()
                return person
        self._run = 0
        if ours.max() > 1e-7:
            # In our own pauses the microphone still hears the room, its fan and its lingering: that says nothing
            # about how loud our echo is, and counted in it hid a person speaking twice as loud as the echo.
            self._loud = np.maximum(self._loud * 0.995, ours.max(0))
            self._ratios.append(np.where(ours > np.maximum(ours.max() * 1e-3, self._loud * _WORDS), heard / np.maximum(ours, 1e-12), np.nan))
            del self._ratios[:-_LEARN]
            if len(self._ratios) >= _WARM and (self._gain is None or self._blocks % 4 == 0):
                self._learn()
        return False

    def _expected(self, at: np.ndarray) -> np.ndarray:
        """Our own sound due at these microphone frames, before the room's gain."""
        out = np.zeros((len(at), _BANDS), np.float32)
        # The device does not always start a sentence after exactly the same wait.
        smear = _SMEAR if self._mic.count >= _MIN_ALIGN + 4 else _SMEAR_EARLY
        for j in range(-smear, smear + _TAIL_FRAMES):
            np.maximum(out, self._out.get(at - self._lag - j) * _TAIL ** max(0, j - smear), out=out)
        return out

    def _learn(self) -> None:
        seen = np.concatenate(self._ratios)
        known = np.isfinite(seen).any(0)
        gain = np.zeros(_BANDS, np.float32)
        gain[known] = np.nanpercentile(seen[:, known], 90, axis=0)
        gain[~known] = gain.max()           # a band we never used: assume the strongest echo
        self._gain = gain

    def _forget_room(self) -> None:
        self._ratios.clear()
        self._gain, self._run, self._evidence = None, 0, 0.0

    def _match(self, frames: int) -> tuple[float, int]:
        """How well playback explains the last frames at its best delay, and that delay."""
        at = np.arange(self._mic.last - frames + 1, self._mic.last + 1)
        heard = np.log(self._mic.get(at) + 1e-7)
        heard -= heard.mean(0)
        size, best = float((heard * heard).sum()), (0.0, 0)
        played = np.log(self._out.get(np.arange(at[0] - _MAX_LAG, at[-1] + 1)) + 1e-6)
        for lag in range(_MAX_LAG):
            ours = played[_MAX_LAG - lag:_MAX_LAG - lag + frames]
            ours = ours - ours.mean(0)
            score = float((heard * ours).sum()) / float(np.sqrt(size * (ours * ours).sum() + 1e-9))
            if score > best[0]:
                best = score, lag
        return best

    def _align(self) -> None:
        frames = min(_ALIGN, self._mic.count)
        if frames >= _MIN_ALIGN:
            score, lag = self._match(frames)
            self._echo_heard = score > _GOOD_MATCH
            if score > _GOOD_MATCH or self._lag is None:
                self._lag = lag

    def _left_over(self, frames: int) -> tuple[np.ndarray, np.ndarray]:
        """What the last frames hold beyond our echo and the room's noise, and where that is well above both."""
        at = np.arange(self._mic.last - frames + 1, self._mic.last + 1)
        heard, echo = self._mic.get(at), self._gain * self._expected(at)
        clear = heard > _MARGIN * echo + self._noise * 6 + _QUIET
        return np.maximum(heard - echo - self._noise, 0) * clear, clear

    def _low_share(self, frames: int) -> float:
        if self._gain is None or self._lag is None:
            return 1.0
        rest, _clear = self._left_over(frames)
        return float(rest[:, :8].sum() / (rest.sum() + 1e-12))

    def _voice_like(self) -> float:
        """Whether the last half second beyond our echo is a person: above _VOICE, or typing, a door, rain, a vacuum cleaner.

        A voice keeps its sound low, swells and falls within a syllable, and holds a vowel. A knock is over in a frame or two, a machine
        never changes, water and paper hiss. The weights were fitted to people talking in twenty real rooms against recordings of
        fourteen household sounds, laid over the echo of seventeen real devices: 95 of 100 voices pass, 4 of 100 bursts of typing."""
        if self._gain is None or self._lag is None:
            return 0.0
        rest, clear = self._left_over(28)
        total, frame = float(rest.sum()) + 1e-12, rest.sum(1)
        if total < 1e-9:
            return 0.0
        busy = frame > frame.max() * 0.03
        low = float(rest[:, :8].sum()) / total
        burst = float(np.sort(frame)[-4:].sum()) / total                   # how much of it came within four frames
        swell = float(np.log(frame[busy] + 1e-12).std()) if busy.sum() > 2 else 0.0
        if swell < 0.35:
            return -9.0                                                    # as even as a fan: no syllables
        shape = rest[busy] / (frame[busy][:, None] + 1e-12)
        change = float(np.abs(np.diff(shape, axis=0)).sum(1).mean()) if busy.sum() > 1 else 0.0
        level = np.log(rest[busy] + 1e-9)
        contrast = float((level.max(1) - np.median(level, axis=1)).mean())
        whole = np.lib.stride_tricks.sliding_window_view(clear, 5, axis=0).all(-1)
        lasting = np.zeros_like(clear)
        for k in range(5):
            lasting[k:k + len(whole)] |= whole
        held = float((rest * lasting).sum()) / total
        return 5.1 + 3.9 * low + 1.8 * min(low, 0.8) - 8.8 * burst + 3.0 * swell - 1.35 * held - 4.8 * change + 0.14 * contrast - 6.8 * float(busy.mean())

    def _sounds_like_us(self, frames: int) -> float:
        """How closely the last frames rise and fall with what was played, -1 to 1. A person over it breaks the resemblance."""
        if self._mic.count < frames:
            return 0.0
        at, best = np.arange(self._mic.last - frames + 1, self._mic.last + 1), 0.0
        heard = np.log(self._mic.get(at) + self._noise * 3 + 1e-7)
        heard -= heard.mean(0)
        for shift in range(-2 * _SMEAR, 2 * _SMEAR + 1):
            ours = np.log(self._out.get(at - self._lag - shift) + 1e-6)
            ours -= ours.mean(0)
            best = max(best, float((heard * ours).sum() / np.sqrt((heard * heard).sum() * (ours * ours).sum() + 1e-9)))
        return best

    def _only_louder(self) -> bool:
        """The last moment before stopping: is this our own voice after all?

        Turned up, it stands above the expected echo everywhere by the same factor;
        after headphones are pulled out it arrives with a delay we have not met."""
        if self._gain is None or self._lag is None:
            return True
        if self._mic.count >= _MIN_ALIGN:
            score, lag = self._match(_MIN_ALIGN)
            if score > 0.6 and abs(lag - self._lag) > 2 * _SMEAR:
                self._lag = lag
                self._forget_room()
                return True
        at = np.arange(self._mic.last - 23, self._mic.last + 1)
        heard, ours = self._mic.get(at), self._expected(at)
        if any(self._sounds_like_us(n) >= least for n, least in _OURS):
            # Windows turns a microphone up by itself, up to thirty times, and not evenly: the last moment
            # rises and falls with what we play, so it is ours. What it measures now is what to expect.
            if ours.max() > 1e-7:
                self._ratios = [np.where(ours > ours.max() * 1e-3, heard / np.maximum(ours, 1e-12), np.nan)]
                self._learn()
            return True
        ratio = np.log10(np.maximum(heard, 1e-12) / (self._gain * ours + 1e-12))
        active = heard > self._noise * 6 + _QUIET
        # The last fifth of a second by itself too: a microphone turned up a moment ago has just begun to be louder.
        for part, spread in ((slice(None), _SAME_SHAPE), (slice(-12, None), _SAME_SHAPE_SHORT)):
            seen = ratio[part][active[part]]
            if seen.size >= 40 and seen.std() < spread:
                louder = max(1.0, float(10 ** np.median(seen)))
                self._ratios = [r * louder for r in self._ratios]
                self._gain = self._gain * louder
                return True
        return False
