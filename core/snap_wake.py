"""Local transient detection for manual sleep on the 16 kHz PCM stream."""

import re
import unicodedata

import numpy as np


# What may stand around the order and changes nothing: "tamam hadi sen biraz uyu artık friday".
_AROUND = {"friday", "hey", "tamam", "peki", "hadi", "haydi", "artik", "simdi", "sen", "lutfen", "biraz", "bir", "bi", "bakalim", "patron", "de", "git"}


def is_sleep_command(text: str) -> bool:
    """Yalnızca açık Türkçe uyku komutları; başka bir işlemi durdurma değil."""
    text = unicodedata.normalize(
        "NFKD", (text or "").replace("İ", "i").replace("I", "ı").casefold()
    )
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).replace("ı", "i")
    words = re.findall(r"[^\W_]+", text, re.UNICODE)
    words = [w for w in words if w not in _AROUND]
    return words in (
        ["uyu"], ["uyu", "uyu"], ["uyusana"], ["uyuyabilirsin"],
        ["uyku", "modu"], ["uyku", "moduna", "gec"], ["uyku", "modunu", "ac"],
        ["uykuya", "gec"], ["uykuna", "gec"], ["uykuya", "dal"], ["uykuya", "yat"],
        ["dinlemeyi", "birak"], ["dinlemeyi", "durdur"], ["dinlemeyi", "kes"], ["beni", "dinleme"],
    )


class SnapDetector:
    """A finger snap in a stream of 16 kHz blocks: one short, bright crack with quiet around it.

    Loudness alone does not find it: the first detector woke FRIDAY about a hundred times a minute beside a keyboard and sixteen times
    a minute beside somebody talking, and heard one real snap in five. Every sudden sound is looked at now: how its power is
    spread over ten bands, how fast it dies, how quiet it was before. A sound that stands among others that are no snaps
    (typing, a sentence) does not count. The weights were fitted to 440 snaps of four people (OhSnap, MIT) against
    household sounds (ESC-50) and speech in forty real rooms; the recordings themselves are not in this repository.

    twice=True (a meeting: people are talking all the time) wants two of them within two seconds."""

    BEFORE, AFTER = 0.5, 0.3               # seconds around a snap in which nothing else may knock
    MAYBE, SURE = 0.3, 1.2                 # score of a sound that may be a snap, and of one that is
    _EDGES = np.geomspace(250, 7600, 11)
    _WEIGHTS = np.array((0.17, -0.45, -0.68, -0.67, -0.62, 0.31, 0.46, 0.23, 0.42, -0.25, 0.13, 0.43, 0.10, 0.08, -0.32, 0.49,
        -0.16, -0.26, -0.40, -0.13, 0.19, -0.19, -0.36, -0.19, 0.32, 0.75, -0.06, -0.51, -0.15, -0.04, -0.09, 0.34,
        -0.27, -1.37, 0.89, -3.74, -0.49, -0.22, -0.18, -0.28, -0.16, -0.23, -0.10, -0.14, -0.06, -0.16, -0.07, -0.52,
        -0.55, -0.65, -0.31, -0.30, -0.14, 0.04, 0.33, 0.24, -0.27, 0.06, -0.43, -0.22, 0.12, -0.02, -0.31), np.float32)
    _MIDDLE = np.array((-2.99, -3.19, -2.84, -2.64, -2.04, -1.07, -0.75, -0.77, -1.02, -1.62, -0.69, -0.85, -1.04, -1.25, -1.35, -1.38,
        -0.32, -0.45, -0.67, -0.62, -0.49, -0.43, -0.67, -0.85, -0.77, -0.58), np.float32)          # an ordinary snap; how far a sound is from it counts too
    _BIAS = -1.44

    def __init__(self, rate: int, twice: bool = False):
        self._rate, self.twice = rate, twice
        self._step = max(1, rate * 4 // 1000)                       # 4 ms
        self._sound = np.zeros(0, np.float32)
        self._start = 0                                             # number of the first sample still held
        self._next = 0                                              # the 4 ms step to look at next
        self._seen: list[tuple[float, float]] = []                  # (second, score) of the sudden sounds of the last moments
        self.sudden, self.best = 0, -99.0                           # how many there were in all, and the score of the most snap-like
        freqs = np.fft.rfftfreq(rate * 16 // 1000, 1 / rate)
        self._bands = np.array([(freqs >= a) & (freqs < b) for a, b in zip(self._EDGES, self._EDGES[1:])], np.float32)
        n = rate * 16 // 1000
        self._freqs = freqs
        m, wide = rate * 8 // 1000, np.geomspace(300, 7600, 6)
        near = np.fft.rfftfreq(m, 1 / rate)
        self._short, self._wide = np.hanning(m).astype(np.float32), np.array([(near >= a) & (near < b) for a, b in zip(wide, wide[1:])], np.float32)
        self._window = np.r_[np.linspace(0, 1, n * 5 // 32), np.hanning(2 * n)[n:n + n - n * 5 // 32]].astype(np.float32)

    def feed(self, pcm) -> bool:
        self._sound = np.concatenate((self._sound, np.asarray(pcm, dtype=np.float32).ravel()))
        step, held = self._step, len(self._sound)
        edge = np.abs(np.diff(self._sound, prepend=self._sound[:1])) if held else self._sound      # what changes fast: no hum, no breath
        n = held // step
        if n < 60:
            return False
        level = np.sqrt((edge[:n * step].reshape(n, step) ** 2).mean(1))
        first, k = self._start // step, max(16, self._next - self._start // step)
        while k < n - 40:                                           # 160 ms of what follows must have been heard
            before = level[k - 16:k - 1]
            if level[k] > max(4 * float(np.median(before)) + 1, 1.6 * float(before.max()), 60.0):
                top = k + int(level[k:k + 4].argmax())
                score = self._score(top * step)
                if score is not None:
                    self._seen.append(((self._start + top * step) / self._rate, score))
                    self.sudden, self.best = self.sudden + 1, max(self.best, score)
                k = top + 12
            else:
                k += 1
        self._next = first + k
        keep = max(0, (k - 30) * step)
        if keep:
            self._start += keep
            self._sound = self._sound[keep:]
        now = (self._start + len(self._sound)) / self._rate
        self._seen = [s for s in self._seen if now - s[0] < 2.0]
        alone = [(at, score) for at, score in self._seen if score >= self.MAYBE and now - at >= self.AFTER + 0.17
                 and all(other >= self.MAYBE for t, other in self._seen if t != at and -self.BEFORE < t - at < self.AFTER)]
        # One clear snap, or two fair ones: who was not heard snaps again. Three in a row are something else.
        if len([s for s in self._seen if s[1] >= self.MAYBE]) <= 3 and (len(alone) >= 2 or not self.twice and any(score >= self.SURE for _at, score in alone)):
            self._seen.clear()
            return True
        return False

    def _score(self, at: int) -> float | None:
        x, ms = self._sound, self._rate / 1000
        a = max(0, at - self._step)
        top = a + int(np.abs(x[a:at + 3 * self._step]).argmax())
        if top < 5 * ms or top + 144 * ms > len(x):
            return None
        n, m = len(self._window), len(self._short)
        lead = n * 5 // 32
        crack = x[top - lead:top - lead + n]
        spectrum = np.abs(np.fft.rfft(crack * self._window)) ** 2
        share = self._bands @ spectrum

        def power(begin, end):
            return float((x[max(0, top + int(begin * ms)):top + int(end * ms)] ** 2).mean()) + 1.0
        first = power(-2, 6)                                       # a hundredth of it is the floor: a silent room sounds like a noisy one
        dies = [np.log10(power(b, e) / first + 0.01) for b, e in ((6, 12), (12, 24), (24, 48), (48, 96), (96, 143.75))]
        quiet = [np.log10(power(-62.5, -6.25) / first + 0.01)] if top >= 7 * ms else [0.0]
        slices = [self._wide @ np.abs(np.fft.rfft(x[top - m * 5 // 32 + int(k * ms):][:m] * self._short)) ** 2 + 1 for k in (0, 6.25, 13.75, 26.25)]
        bands = np.concatenate([np.log10(later / slices[0] + 0.02).clip(-4, 2) for later in slices[1:]])
        part = spectrum / (spectrum.sum() + 1e-9)
        change = np.diff(crack)
        shape = [float(-(part * np.log(part + 1e-12)).sum()), float((part * self._freqs).sum() / 1000), float(np.sort(part)[-3:].sum()),
                 float(np.log10((crack ** 4).mean() / ((crack ** 2).mean() ** 2 + 1e-9))), float((crack[1:] * crack[:-1] < 0).mean()),
                 float(np.log10((change ** 2).mean() / ((crack ** 2).mean() + 1e-9)))]
        f = np.concatenate((np.log10(share / (share.sum() + 1e-9) + 1e-4), dies, quiet, bands, shape))
        return float(np.concatenate((f, (f[:26] - self._MIDDLE) ** 2)) @ self._WEIGHTS) + self._BIAS
