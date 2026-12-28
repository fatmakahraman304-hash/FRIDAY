"""The sound of a film FRIDAY makes: voices, music and effects, mixed into one WAV.

Voices   all of them (core/youtube_voices.py): Gemini's, or those on this computer. A character's voice may be a little higher, lower
         or ringing like a robot, and every line can carry its feeling.
Music    written here, note by note, from the film's mood and a seed. Nothing is downloaded, so there is no licence to break and
         nothing for YouTube's Content ID to find.
Effects  pop, whoosh, ding, boing, steps…: drawn as waves too. Every place has its own air under the voices (`air`): birds, crickets,
         waves, wind, a far street, a clock.

Everything is float32 mono at 48 kHz until `save`.
"""
from __future__ import annotations

import hashlib
import threading
import time
import wave
from pathlib import Path

import numpy as np

RATE = 48_000
TTS_RATE = 24_000
MOODS = ("happy", "calm", "adventure", "mystery", "funny")
on_air = threading.Event()              # a film is playing aloud on FRIDAY's own screen: main.py does not listen to it
WAITS = (20, 40, 60)                    # the free key allows a few voices a minute: it waits instead of giving up


class SoundError(RuntimeError):
    """A sentence for the user."""


# ── voices ──────────────────────────────────────────────────────────────────
def _stretch(x: np.ndarray, speed: float) -> np.ndarray:
    """The same pitch, another length: pieces laid over each other where they match best (WSOLA)."""
    n, hop, reach = 2048, 1024, 512
    if len(x) < n * 3 or abs(speed - 1) < 0.02:
        return x
    win = np.hanning(n).astype(np.float32)
    count = max(1, int((len(x) - n - reach * 2) / (hop * speed)))
    out, weight = np.zeros(count * hop + n, np.float32), np.zeros(count * hop + n, np.float32)
    at = 0
    for i in range(count):
        want = int(i * hop * speed)
        if i:
            tail = x[at + hop: at + hop + n]                                       # what would have come next
            lo = max(0, want - reach)
            field = x[lo: want + reach + n]
            if len(tail) == n and len(field) > n:
                want = lo + int(np.argmax(np.correlate(field, tail, "valid")))
        piece = x[want: want + n]
        if len(piece) < n:
            break
        out[i * hop: i * hop + n] += piece * win
        weight[i * hop: i * hop + n] += win
        at = want
    return out / np.maximum(weight, 0.1)


def _resample(x: np.ndarray, length: int) -> np.ndarray:
    """Another number of samples without a rough edge on the highs: padded at both ends, turned in the frequency domain."""
    length = max(2, int(length))
    if len(x) < 2 or length == len(x):
        return x.astype(np.float32)
    edge = 256
    more = max(1, round(edge * length / len(x)))
    p = np.concatenate([np.zeros(edge, np.float32), x, np.zeros(edge, np.float32)])
    n = length + 2 * more
    y = np.fft.irfft(np.fft.rfft(p), n) if n > len(p) else np.fft.irfft(np.fft.rfft(p)[: n // 2 + 1], n)
    return (y[more: more + length] * (n / len(p))).astype(np.float32)


def character(x: np.ndarray, spec: dict, rate: int = TTS_RATE) -> np.ndarray:
    """Speech as it came → 48 kHz speech of the character: higher or lower, as long as before."""
    pitch = float(spec.get("pitch") or 1.0)
    if rate != RATE:
        x = _resample(x, round(len(x) * RATE / rate))
    if abs(pitch - 1.0) > 0.02:
        x = _stretch(x, 1 / pitch)                                    # longer first …
        x = _resample(x, int(len(x) / pitch))                         # … then faster: higher, and the length is back
    if spec.get("robot"):
        t = np.arange(len(x)) / RATE
        x = 0.55 * x + 0.6 * x * np.sin(2 * np.pi * 62 * t).astype(np.float32)
    if not len(x):
        return x
    # the same loudness for everyone: a soft voice beside a strong one is otherwise not understood
    loud = x[np.abs(x) > 0.02]
    level = float(np.sqrt(np.mean(loud ** 2))) if len(loud) else 0.0
    top = float(np.max(np.abs(x)))
    return (x * min(0.16 / level, 2.2 / top)).astype(np.float32).clip(-0.95, 0.95) if level > 0.005 else x


def _tidy(x: np.ndarray, rate: int = TTS_RATE) -> np.ndarray:
    """Without the silence before and after, so that lines follow each other as people talk."""
    loud = np.flatnonzero(np.abs(x) > 0.012)
    return x[max(0, loud[0] - rate * 3 // 80): loud[-1] + rate // 10] if len(loud) else x[:0]


def say_gemini(text: str, voice: str, how: str = "", stop: threading.Event | None = None) -> np.ndarray:
    """One line in any Gemini voice, said as `how` asks, 24 kHz float. SoundError says why not."""
    from core import gemini
    from core import youtube_voices as yv
    from core.tts_gemini import MODELS
    key = gemini.api_key()
    if not key:
        raise SoundError("Ses için Gemini anahtarı gerekli; Ayarlar'da kayıtlı değil")
    why = ""
    for wait in (0, *WAITS):
        if wait:
            if (stop or threading.Event()).wait(wait):
                raise SoundError("durduruldu")
        busy = False
        for model in reversed(MODELS):                                # the expressive one first; the lighter one has a day of its own
            try:
                x = yv.gemini_line(key, model, text, voice, how)
                if len(x):
                    return x
                why = "ses boş geldi"
            except (RuntimeError, ValueError) as exc:
                why = str(exc)
                busy = busy or "429" in why or "HTTP 50" in why
        if not busy:
            break
    raise SoundError("Gemini'nin bugünkü ses hakkı doldu; yarın yeniden dolar" if "429" in why else f"ses üretilemedi ({why[:120]})")


def line(text: str, spec: dict, how: str = "", cache: Path | None = None, say=None, stop=None) -> np.ndarray:
    """A line as it goes into the film. What was spoken once is kept, so a film that stopped halfway costs no second voice.
    `say(text, voice, how)` gives the samples (24 kHz) or (samples, rate); without it Gemini speaks."""
    voice = spec["voice"]
    raw, rate = None, TTS_RATE
    file = cache / (hashlib.sha256(f"{voice}|{how}|{text}".encode()).hexdigest()[:24] + ".npz") if cache else None
    if file is not None and file.is_file():
        try:
            with np.load(file, allow_pickle=False) as got:
                raw, rate = got["x"], int(got["rate"])
        except (OSError, ValueError, KeyError):
            raw = None
    if raw is None:
        got = say(text, voice, how) if say else say_gemini(text, voice, how, stop)
        raw, rate = got if isinstance(got, tuple) else (got, TTS_RATE)
        raw = np.asarray(raw, np.float32)
        if len(raw) < rate // 20 or float(np.max(np.abs(raw))) < 0.01:
            raise SoundError("ses boş geldi")
        if file is not None:
            cache.mkdir(parents=True, exist_ok=True)
            with file.open("wb") as f:
                np.savez(f, x=raw, rate=rate)
            for old in (*cache.glob("*.npz"), *cache.glob("*.npy")):
                if time.time() - old.stat().st_mtime > 7 * 86400:
                    old.unlink(missing_ok=True)
    return character(_tidy(raw, rate), spec, rate)


def mouth(x: np.ndarray, rate: int = 15) -> str:
    """How far the mouth is open, 0-9, fifteen times a second: the loudness of the real voice."""
    n = RATE // rate
    if not len(x):
        return ""
    loud = np.array([float(np.sqrt(np.mean(x[i: i + n] ** 2))) for i in range(0, len(x), n)])
    top = max(float(np.percentile(loud, 92)), 0.02)
    return "".join(str(int(min(9, max(0, round((v / top) ** 0.8 * 8 - 0.6))))) for v in loud)


# ── effects ─────────────────────────────────────────────────────────────────
def effect(name: str) -> np.ndarray:
    def t(seconds):
        return np.arange(int(RATE * seconds)) / RATE

    def sweep(a, b, seconds):
        x = t(seconds)
        return np.sin(2 * np.pi * np.cumsum(np.linspace(a, b, len(x))) / RATE)
    if name == "pop":
        return (sweep(380, 880, 0.09) * np.exp(-t(0.09) * 28) * 0.5).astype(np.float32)
    if name == "ding":
        x = t(1.1)
        return (sum(np.sin(2 * np.pi * f * x) * a for f, a in ((1046.5, 0.4), (1568, 0.25), (2093, 0.12))) * np.exp(-x * 4.2) * 0.55).astype(np.float32)
    if name == "boing":
        x = t(0.42)
        return (np.sin(2 * np.pi * (240 * x + 6 * np.sin(2 * np.pi * 11 * x) * np.exp(-x * 5))) * np.exp(-x * 7) * 0.4).astype(np.float32)
    if name == "tick":
        return (np.sin(2 * np.pi * 1900 * t(0.03)) * np.exp(-t(0.03) * 150) * 0.32).astype(np.float32)
    if name in ("step", "land"):                                       # a foot on the ground; both feet after a jump
        x = t(0.13 if name == "step" else 0.24)
        dust = np.random.default_rng(3).normal(0, 1, len(x))
        dust = np.convolve(dust, np.ones(9) / 9, "same")
        return ((np.sin(2 * np.pi * (92 if name == "step" else 66) * x) * np.exp(-x * 34) * 0.4 + dust * np.exp(-x * 46) * 0.3) * (0.55 if name == "step" else 1.0)).astype(np.float32)
    if name == "gasp":                                                # surprise
        return (sweep(520, 1240, 0.16) * np.sin(np.pi * t(0.16) / 0.16) * 0.26).astype(np.float32)
    if name == "sad":
        x = t(0.8)
        return (sum(np.sin(2 * np.pi * f * x) * (x > at) * np.exp(-np.maximum(0, x - at) * 7) for f, at in ((392, 0), (349, 0.22), (294, 0.44))) * 0.2).astype(np.float32)
    if name == "tada":
        x = t(1.5)
        return (sum(np.sin(2 * np.pi * f * x) * (x > at) * np.minimum(1, np.maximum(0, x - at) * 60) * np.exp(-np.maximum(0, x - at) * 3) for f, at in ((523, 0), (659, 0.09), (784, 0.18), (1047, 0.27))) * 0.2).astype(np.float32)
    x = t(0.42)                                                       # whoosh
    air = np.convolve(np.random.default_rng(7).normal(0, 1, len(x)), np.ones(24) / 24, "same")
    return (air * np.sin(np.pi * x / x[-1]) ** 2 * 0.42).astype(np.float32)


# ── music ───────────────────────────────────────────────────────────────────
_SONG = {  # beats a minute, scale (semitones), chord roots to choose from, how the tune is plucked, notes that may stay silent
    "happy": (112, (0, 2, 4, 7, 9), ((0, 7, 9, 5), (0, 5, 7, 0), (0, 9, 5, 7)), "bell", 0.3),
    "calm": (76, (0, 2, 4, 7, 9), ((0, 9, 5, 7), (0, 4, 5, 5)), "soft", 0.5),
    "adventure": (126, (0, 2, 3, 7, 10), ((0, 8, 3, 10), (0, 5, 8, 10)), "pluck", 0.2),
    "mystery": (72, (0, 2, 3, 7, 8), ((0, 8, 0, 7), (0, 5, 8, 7)), "soft", 0.55),
    "funny": (132, (0, 2, 4, 6, 9), ((0, 2, 5, 7), (0, 7, 2, 7)), "wood", 0.35),
}
_MINOR = {"adventure", "mystery"}


def _note(freq: float, seconds: float, kind: str) -> np.ndarray:
    x = np.arange(int(RATE * seconds)) / RATE
    s = np.sin(2 * np.pi * freq * x)
    if kind == "bell":
        return (s + 0.35 * np.sin(4 * np.pi * freq * x) * np.exp(-x * 6) + 0.12 * np.sin(8 * np.pi * freq * x) * np.exp(-x * 12)) * np.exp(-x * 4.5)
    if kind == "wood":
        return (s + 0.4 * np.sin(2 * np.pi * freq * 3.9 * x) * np.exp(-x * 30)) * np.exp(-x * 10)
    if kind == "pluck":
        return (s + 0.5 * np.sin(4 * np.pi * freq * x) + 0.25 * np.sin(6 * np.pi * freq * x)) * np.exp(-x * 6) * 0.7
    if kind == "bass":
        return (s + 0.25 * np.sin(4 * np.pi * freq * x)) * np.minimum(1, x * 90) * np.exp(-x * 2.4)
    if kind == "pad":
        rise = np.minimum(1, x / 0.35) * np.minimum(1, (x[-1] - x) / 0.45)
        return (s + 0.5 * np.sin(2 * np.pi * freq * 1.004 * x)) * np.maximum(0, rise)
    return (s + 0.2 * np.sin(4 * np.pi * freq * x)) * np.minimum(1, x * 25) * np.exp(-x * 2.2)


def music(mood: str, seconds: float, seed: int = 1) -> np.ndarray:
    """A tune of its own for this film: the same seed gives the same tune, another film another one."""
    mood = mood if mood in _SONG else "happy"
    bpm, scale, roads, voice, rest = _SONG[mood]
    rng = np.random.default_rng(seed)
    bpm *= float(rng.uniform(0.94, 1.06))
    key = 48 + int(rng.integers(0, 8))
    beat = 60 / bpm
    road = roads[int(rng.integers(len(roads)))]
    third = 3 if mood in _MINOR else 4
    whole = int(RATE * beat * 32) + RATE * 2
    out = np.zeros(whole, np.float32)

    def put(at, midi, length, kind, loud):
        x = _note(440 * 2 ** ((midi - 69) / 12), length, kind) * loud
        i = int(at * RATE)
        out[i: i + len(x)] += x[: max(0, whole - i)].astype(np.float32)
    motif = [(int(rng.integers(0, 8)), rng.random() > rest) for _ in range(8)]                    # one idea, answered in the next bar
    for bar in range(8):
        root = road[bar % 4]
        at = bar * 4 * beat
        minor = third == 3 if root == 0 else root in (2, 4, 9) if third == 4 else root in (5, 7)
        for step in (0, 3 if minor else 4, 7):
            put(at, key + 12 + root % 12 + step, 4 * beat, "pad", 0.05)
        for b in ((0, 2) if mood in ("calm", "mystery") else (0, 1.5, 2, 3)):
            put(at + b * beat, key - 12 + root % 12, beat * 1.4, "bass", 0.2)
        for j, (deg, plays) in enumerate(motif):
            if bar % 4 == 3 and j > 4:
                plays = False                                         # the phrase breathes
            if plays:
                deg = deg + (1 if bar % 2 else 0) + (2 if bar >= 4 else 0)
                put(at + j * beat / 2, key + 24 + scale[deg % 5] + 12 * (deg // 5 % 2), beat * 1.6, voice, 0.13)
        if mood in ("happy", "adventure", "funny"):
            for j in range(8):
                i = int((at + j * beat / 2) * RATE)
                hat = rng.normal(0, 1, 1700) * np.exp(-np.arange(1700) / 260) * (0.035 if j % 2 else 0.018)
                out[i: i + 1700] += np.diff(hat, prepend=0).astype(np.float32)
                if j % 4 == 0:
                    x = np.arange(9000) / RATE
                    out[i: i + 9000] += (np.sin(2 * np.pi * (52 * x + 6 * (1 - np.exp(-x * 30)))) * np.exp(-x * 14) * 0.22).astype(np.float32)
    loop = out[: int(RATE * beat * 32)].copy()
    rest_of = out[len(loop):]
    loop[: len(rest_of)] += rest_of                                   # what still sounds at the end runs into the beginning
    need = int(RATE * seconds)
    x = np.tile(loop, need // len(loop) + 1)[:need]
    fade = min(need // 2, int(RATE * 1.6))
    if fade:
        x[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        x[: RATE // 5] *= np.linspace(0, 1, RATE // 5, dtype=np.float32)[: len(x[: RATE // 5])]
    top = float(np.max(np.abs(x))) if need else 0
    return x / top * 0.5 if top else x


# ── the air of a place ──────────────────────────────────────────────────────
def _noise(n: int, rng, low: int, high: int) -> np.ndarray:
    """Noise between two frequencies."""
    f = np.fft.rfft(rng.normal(0, 1, n))
    hz = np.fft.rfftfreq(n, 1 / RATE)
    f *= np.exp(-((np.log(np.maximum(hz, 1)) - np.log((low * high) ** 0.5)) / (np.log(high / low) / 2)) ** 2)
    x = np.fft.irfft(f, n)
    return x / (np.std(x) + 1e-9)


def air(place: str, light: str, seconds: float, seed: int = 1) -> np.ndarray:
    """What is heard in a place when nobody speaks: quiet, never the same twice."""
    n = int(RATE * seconds)
    if n < RATE // 2:
        return np.zeros(max(0, n), np.float32)
    rng = np.random.default_rng(seed)
    t = np.arange(n) / RATE
    out = np.zeros(n)

    def calls(every: float, make):
        at = float(rng.uniform(0.1, every))
        while at < seconds - 0.3:
            x = make()
            i = int(at * RATE)
            x = x[: n - i]
            out[i: i + len(x)] += x
            at += float(rng.uniform(0.5, 1.6)) * every

    def bird():
        f, k = float(rng.uniform(2100, 3900)), int(rng.integers(2, 5))
        x = np.arange(int(RATE * 0.11 * k)) / RATE
        return np.sin(2 * np.pi * (f * x + 26 * np.sin(2 * np.pi * 9 * x))) * np.maximum(0, np.sin(2 * np.pi * x / 0.22)) ** 2 * 0.035 * float(rng.uniform(0.4, 1))

    def cricket():
        x = np.arange(int(RATE * 0.36)) / RATE
        return np.sin(2 * np.pi * 4300 * x) * np.maximum(0, np.sin(2 * np.pi * 14 * x)) ** 3 * 0.018

    def bubble():
        x = np.arange(int(RATE * 0.12)) / RATE
        f = float(rng.uniform(260, 620))
        return np.sin(2 * np.pi * (f * x + f * 3 * x * x)) * np.exp(-x * 26) * 0.09
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * t / float(rng.uniform(5, 8)) + float(rng.uniform(0, 6)))
    night = light == "night"
    if place in ("forest", "farm", "castle"):
        out += _noise(n, rng, 180, 1400) * 0.008 * swell
        calls(0.9 if night else 1.5, cricket if night else bird)
    elif place == "sea":
        out += _noise(n, rng, 60, 380) * 0.022 * swell
        calls(1.1, bubble)
    elif place == "beach":
        out += _noise(n, rng, 260, 2600) * 0.022 * np.maximum(0.12, np.sin(2 * np.pi * t / 5.5)) ** 1.5
    elif place in ("snow", "desert"):
        out += _noise(n, rng, 220, 1000) * 0.018 * swell
    elif place == "city":
        out += _noise(n, rng, 60, 420) * 0.018 * swell
    elif place == "space":
        out += sum(np.sin(2 * np.pi * f * t + p) for f, p in ((55, 0), (82.6, 1), (110.4, 2))) * 0.01 * swell
    elif place in ("room", "school"):
        out += _noise(n, rng, 90, 500) * 0.004

        def tock():
            x = np.arange(1400) / RATE
            return np.sin(2 * np.pi * 1500 * x) * np.exp(-x * 260) * 0.03
        for k in range(int(seconds)):
            x = tock()
            i = int((k + 0.4) * RATE)
            out[i: i + len(x)] += x[: max(0, n - i)]
    else:
        out += _noise(n, rng, 160, 1200) * 0.007 * swell
    edge = min(n // 2, RATE // 3)
    out[:edge] *= np.linspace(0, 1, edge)
    out[-edge:] *= np.linspace(1, 0, edge)
    return out.astype(np.float32)


def mix(seconds: float, voices: list[tuple[float, np.ndarray]], effects: list[tuple[float, str]], mood: str, seed: int, beds: list[tuple[float, float, str, str]] | None = None) -> np.ndarray:
    """Everything together; the music steps back while somebody speaks. beds: (from, how long, place, light)."""
    n = int(RATE * seconds)
    talk = np.zeros(n, np.float32)
    for at, x in voices:
        i = int(at * RATE)
        x = x[: max(0, n - i)]
        talk[i: i + len(x)] += x
    fx = np.zeros(n, np.float32)
    for at, name in effects:
        x, i = effect(name), int(max(0, at) * RATE)
        x = x[: max(0, n - i)]
        fx[i: i + len(x)] += x
    step = RATE // 50
    level = np.array([1.0 if np.max(np.abs(talk[i: i + step]), initial=0) > 0.02 else 0.0 for i in range(0, n, step)], np.float32)
    if len(level) > 1:
        level = np.convolve(np.pad(level, 15, mode="edge"), np.ones(31) / 31, "valid")          # not a pump: it glides
        duck = np.interp(np.arange(n), np.arange(len(level)) * step, 1 - 0.68 * level).astype(np.float32)
    else:
        duck = 1.0
    around = np.zeros(n, np.float32)
    for k, (at, long, place, light) in enumerate(beds or []):
        x, i = air(place, light, long, seed + k), int(max(0, at) * RATE)
        x = x[: max(0, n - i)]
        around[i: i + len(x)] += x
    x = talk + around + fx * 0.6 + music(mood, seconds, seed)[:n] * 0.5 * duck
    return np.tanh(x * 1.05).astype(np.float32) * 0.94


def save(x: np.ndarray, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return path
