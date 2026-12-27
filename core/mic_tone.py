"""A microphone that is too quiet, made louder before the model hears it.

A laptop's own microphone, or a headset whose level Windows has turned down, gives speech at a tenth of what a model is used to; the end
of the words goes under and "kapatma" arrives as "kapat". The loudness of the user's speech is followed here over many blocks and brought
slowly to a usual level. Only speech is measured, never the room: a fan is not turned up because nobody talks. Speech that hardly
stands out from the room is left as it is, louder noise would help nobody. What is loud enough is not touched at all.

The echo guard and everything else that measures still gets the microphone as it is; only what goes out is raised.
"""
from __future__ import annotations

import threading
from collections import deque

from core.swallowed import note as _swallowed

NS = "mic_tone"
WANTED = 1800.0                              # rms of comfortable speech in 16 bits (about -25 dB)
MOST = 8.0                                   # +18 dB; past that it is the room that gets louder
STEP = 1.02                                  # a block may change it by so much: nobody hears it move
CLEAR = 3.0                                  # speech must stand out from the room by this
PEAK = 30000.0


class Tone:
    def __init__(self, gain: float = 1.0):
        self.gain = min(MOST, max(1.0, float(gain)))
        self.changed = False
        self._floor: deque[float] = deque(maxlen=90)
        self._voice: deque[float] = deque(maxlen=60)             # ~4 s of speech
        self._run = 0
        self._clipped = self._blocks = 0
        self._kept = self.gain

    def apply(self, pcm: bytes) -> bytes:
        """One block on its way out."""
        import numpy as np
        x = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32)
        if not len(x):
            return pcm
        self._look(float(np.sqrt(((x - x.mean()) ** 2).mean())), float(np.abs(x).max()))
        if self.gain < 1.05:
            return pcm
        g = min(self.gain, max(1.0, PEAK / max(1.0, float(np.abs(x).max()))))              # a loud word in a quiet voice stays whole
        return np.clip(x * g, -32768, 32767).astype(np.int16).tobytes()

    def _look(self, level: float, peak: float) -> None:
        self._floor.append(level)
        floor = sorted(self._floor)[len(self._floor) // 10]
        self._run = self._run + 1 if level > max(60.0, CLEAR * floor) else 0
        if self._run < 3:
            return
        self._blocks += 1
        self._clipped += peak >= 32700
        self._voice.append(level)
        if len(self._voice) < 15:
            return
        usual = sorted(self._voice)[len(self._voice) * 6 // 10]
        aim = min(MOST, max(1.0, WANTED / usual))
        if aim / self.gain > 1.1:
            self.gain = min(aim, self.gain * STEP)
        elif self.gain / aim > 1.1:
            self.gain = max(aim, self.gain / STEP)
        if max(self.gain, self._kept) / min(self.gain, self._kept) > 1.25:
            self._kept, self.changed = self.gain, True

    def line(self) -> str:
        """For the user, in words; "" when there is nothing to say yet."""
        if self._blocks < 30:
            return ""
        floor = sorted(self._floor)[len(self._floor) // 10] if self._floor else 0.0
        usual = sorted(self._voice)[len(self._voice) // 2]
        if self._clipped > 0.05 * self._blocks:
            return "Mikrofon fazla açık, sesin bozuluyor; Windows'ta giriş düzeyini biraz düşür."
        if usual < 5 * max(floor, 1.0):
            return "Ortam gürültüsü sesine çok yakın; mikrofona yaklaşırsan daha iyi anlarım."
        if self.gain >= MOST * 0.95:
            return "Mikrofonun sesi çok kısık; sonuna kadar yükseltiyorum. Windows'ta giriş düzeyini açarsan daha iyi duyarım."
        if self.gain > 1.3:
            return f"Mikrofonun sesi kısık; {self.gain:.1f} kat yükseltip dinliyorum.".replace(".", ",", 1)
        return "Mikrofonun sesi iyi geliyor."


# ── one for each microphone of this computer ─────────────────────────────────
_tones: dict[str, Tone] = {}
_lock = threading.Lock()
_now = [""]


def of(device: str = "") -> Tone:
    """The tone of this microphone, begun with what an earlier run learned."""
    device = device or "*"
    with _lock:
        _now[0] = device
        if device not in _tones:
            kept = 1.0
            try:
                from memory.config_manager import get_plugin_setting
                kept = float((get_plugin_setting(NS, "gains") or {}).get(device) or 1.0)
            except (TypeError, ValueError, AttributeError, OSError) as exc:
                _swallowed(exc)
            _tones[device] = Tone(kept)
        return _tones[device]


def current() -> Tone:
    return of(_now[0])


def keep() -> None:
    from memory.config_manager import get_plugin_setting, save_plugin_config
    with _lock:
        mine = {d: round(t.gain, 2) for d, t in _tones.items()}
        for t in _tones.values():
            t.changed = False
    gains = {**(get_plugin_setting(NS, "gains") or {}), **mine}
    save_plugin_config(NS, {"gains": dict(list(gains.items())[-8:])})
