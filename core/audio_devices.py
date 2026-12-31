"""Which microphone and which speaker FRIDAY uses, by name, and whether they really work.

A device is remembered by its name: its number changes when another is plugged in. Windows shows the same device once for each of its sound paths
(MME, DirectSound, WASAPI …), and not every path works at the rates used here: some do not open, and one takes the sound and plays nothing. So the
path is tried, not guessed: opened for real, and timed with a moment of silence. The path that passed is used for listing and for opening.
"""
from __future__ import annotations

import platform
import threading
import time
from contextlib import contextmanager
from typing import Iterator, Optional

from core.swallowed import note as _swallowed

DEFAULT_LABEL = "Sistem varsayılanı"                           # shown for "", the device the system has chosen

_RATES = {"input": 16000, "output": 24000}                     # main.py says its own at the start
_CHANNELS = {"input": "max_input_channels", "output": "max_output_channels"}
_PATHS = {"Windows": ("directsound", "mme", "wasapi"), "Darwin": ("core audio",), "Linux": ("pulse", "pipewire", "jack", "alsa")}     # tried in this order
_TRIAL_S = {"output": 0.6, "input": 0.35}
_CUT_AT = 24                                                   # MME cuts names at 31 letters: this many the same mean the same device

_cache: Optional[dict[str, list[str]]] = None
_cache_lock = threading.Lock()
_chosen_api: dict[str, Optional[str]] = {"input": None, "output": None}      # the path each side has settled on
_probe_results: dict[tuple, bool] = {}


def configure(input_rate: int, output_rate: int) -> None:
    global _cache
    _RATES.update(input=int(input_rate), output=int(output_rate))
    with _cache_lock:
        _cache = None                                          # what opens depends on the rate


# ── does it work? ────────────────────────────────────────────────────────────
@contextmanager
def _opened(device, kind: str, callback=None) -> Iterator:
    """The device as main.py opens it: the microphone calls, the speaker is written to."""
    import sounddevice as sd
    how = {"samplerate": _RATES[kind], "channels": 1, "dtype": "int16", "blocksize": 1024, "device": device}
    stream = sd.RawOutputStream(**how) if kind == "output" else sd.InputStream(**how, callback=callback or (lambda *_a: None))
    try:
        stream.start()
        yield stream
    finally:
        try:
            stream.stop()
            stream.close()
        except Exception as exc:                               # noqa: BLE001 - pulled out meanwhile
            _swallowed(exc)


def _usable(idx: int, kind: str) -> bool:
    """It is opened to know: the library's own check has said yes to devices that then did not open."""
    try:
        with _opened(idx, kind):
            return True
    except Exception:                                          # noqa: BLE001 - that is the answer
        return False


def _transport_works(idx: int, kind: str, api_key) -> bool:
    """Does sound really go through? A true speaker takes as long as the sound lasts, a false one swallows it at once; a true microphone
    brings samples. Once for each path and side."""
    if api_key not in _probe_results:
        seconds, rate, heard = _TRIAL_S[kind], _RATES[kind], []
        try:
            with _opened(idx, kind, lambda _data, frames, *_a: heard.append(frames)) as stream:
                began = time.monotonic()
                if kind == "output":
                    stream.write(bytes(2 * int(rate * seconds)))
                    fine = time.monotonic() - began > seconds / 2
                else:
                    time.sleep(seconds)
                    fine = sum(heard) > 0.3 * rate * seconds
            if not fine:
                print(f"[Audio] {kind}: bu ses yolu açılıyor ama ses taşımıyor, geçiliyor")
        except Exception as exc:                               # noqa: BLE001
            print(f"[Audio] {kind} denenemedi: {exc}")
            fine = False
        _probe_results[api_key] = fine
    return _probe_results[api_key]


# ── which there are ──────────────────────────────────────────────────────────
_ROUTES = {"sysdefault", "default", "dmix", "dsnoop", "surround", "samplerate", "speexrate", "upmix", "vdownmix", "null"}


def _is_pseudo(name: str) -> bool:
    """Not a device but a way to "whatever the system uses": Windows' mapper, and ALSA's plugins ("surround51:CARD=PCH"). A headset may well
    have such a word in its name, so for ALSA it has to be the whole name or stand before the colon."""
    low = name.lower().strip()
    plugin, colon, _card = low.partition(":")
    return "sound mapper" in low or "primary sound" in low or plugin in _ROUTES or bool(colon) and plugin.strip().rstrip("0123456789") in _ROUTES


def _devices(kind: str, path: Optional[str]) -> list[tuple[int, str]]:
    """[(number, name)] of this side, on one sound path or on all."""
    import sounddevice as sd
    try:
        paths = [str(api.get("name") or "").lower() for api in sd.query_hostapis()]
    except Exception as exc:                                   # noqa: BLE001
        _swallowed(exc)
        paths = []
    out = []
    for number, device in enumerate(sd.query_devices()):
        name, api = (device.get("name") or "").strip(), device.get("hostapi", -1)
        if name and device.get(_CHANNELS[kind], 0) > 0 and (path is None or 0 <= api < len(paths) and path in paths[api]):
            out.append((number, name))
    return out


def _whole_name(name: str) -> str:
    """The name in full, from a path that does not cut it."""
    import sounddevice as sd
    if len(name) < 30:
        return name
    return max((other for device in sd.query_devices() if (other := (device.get("name") or "").strip()).startswith(name)), key=len, default=name)


def _query() -> dict[str, list[str]]:
    """The devices of each side a person can choose from, on the first path that works. Microphone and speaker need not share one."""
    found: dict[str, list[str]] = {"input": [], "output": []}
    try:
        for kind in found:
            for path in (*_PATHS.get(platform.system(), ()), None):
                here = {name: number for number, name in reversed(_devices(kind, path)) if not _is_pseudo(name)}
                here = {name: number for name, number in sorted(here.items(), key=lambda item: item[1]) if _usable(number, kind)}
                if here and _transport_works(next(iter(here.values())), kind, (path, kind)):
                    _chosen_api[kind], found[kind] = path, [_whole_name(name) for name in here]
                    print(f"[Audio] {kind}: {path or 'herhangi bir ses yolu'}, {len(here)} aygıt")
                    break
    except Exception as exc:                                   # noqa: BLE001 - then only the system's own device
        print(f"[Audio] aygıtlar okunamadı: {exc}")
    return found


def list_devices(kind: str, refresh: bool = False) -> list[str]:
    """Names for "input" or "output"; asked of the system once, as that takes a while."""
    global _cache
    with _cache_lock:
        known = None if refresh else _cache
    if known is None:
        known = _query()
        with _cache_lock:
            _cache = known
    return list(known.get(kind, ()))


def prefetch() -> None:
    """Ask at the start, away from the window, so that the settings open at once."""
    threading.Thread(target=list_devices, args=("input", True), name="audio-devices", daemon=True).start()


def mic_latency(device):
    """How far behind the microphone may run. The library's default is the driver's cautious buffer, on Windows' oldest sound path
    about 0.2 s before a word even reaches the program; a tenth of a second is steady everywhere (it is what Audacity asks for)."""
    import sounddevice as sd
    info = sd.query_devices(device, "input")
    low, high = float(info["default_low_input_latency"]), float(info["default_high_input_latency"])
    return max(low, 0.1) if high > 0.1 else "high"


def _cut_alike(one: str, other: str) -> bool:
    """The same long name, one of them cut short. "USB" never stands for "USB Headset Pro"."""
    return min(len(one), len(other)) >= _CUT_AT and (one.startswith(other[:_CUT_AT]) or other.startswith(one[:_CUT_AT]))


def resolve(name: str, kind: str) -> Optional[int]:
    """The number to open for a remembered name; None is the system's own, also when that device is gone or does not open."""
    wanted = (name or "").strip()
    if wanted in ("", DEFAULT_LABEL):
        return None
    try:
        list_devices(kind)                                     # settles the path, when that has not been done yet
        paths = dict.fromkeys(filter(None, (_chosen_api.get(kind), *_PATHS.get(platform.system(), ()))))
        for path in (*paths, None):
            here = _devices(kind, path)
            for fits in (wanted.__eq__, lambda other: _cut_alike(other, wanted)):
                number = next((n for n, other in here if fits(other) and _usable(n, kind)), None)
                if number is not None:
                    return number
        print(f"[Audio] seçili {kind} aygıtı '{wanted}' açılmıyor; sistemin aygıtı kullanılıyor")
    except Exception as exc:                                   # noqa: BLE001
        print(f"[Audio] {kind} aygıtı bulunamadı ({exc}); sistemin aygıtı kullanılıyor")
    return None


# ── the test buttons of the settings ─────────────────────────────────────────
_SILENT_PEAK, _QUIET_PEAK, _LOUD_PEAK = 100, 1500, 12000       # of 32767: a flat line, too quiet to understand, a full meter


def measure_input(name: str, seconds: float = 3.0, on_level=None) -> dict:
    """Listen, and tell what came: {"ok", "peak", "level" 0-1, "verdict"}. `on_level(0-1)` moves the meter while the user speaks."""
    peak = 0

    def heard(data, _frames, _time, _status) -> None:
        nonlocal peak
        import numpy as np
        now = int(np.abs(np.frombuffer(data, "int16").astype(int)).max(initial=0))
        peak = max(peak, now)
        if on_level is not None:
            try:
                on_level(min(now / _LOUD_PEAK, 1.0))
            except Exception as exc:                           # noqa: BLE001 - the window has been closed
                _swallowed(exc)
    try:
        import sounddevice as sd
        rate = _RATES["input"]
        with sd.RawInputStream(samplerate=rate, channels=1, dtype="int16", blocksize=rate // 20, device=resolve(name, "input"), callback=heard):
            time.sleep(max(float(seconds), 0.5))
    except Exception as exc:                                   # noqa: BLE001 - said in the panel
        return {"ok": False, "peak": 0, "level": 0.0, "verdict": f"Mikrofon açılamadı: {exc}"}
    said = ("Mikrofondan ses alınamadı. Mikrofon kapalı olabilir, ses seviyesi sıfır olabilir veya yanlış mikrofon seçilmiş olabilir." if peak < _SILENT_PEAK else
            "Ses çok düşük. Ses tanıma zorlanabilir; sistem ses ayarlarından mikrofon giriş düzeyini yükselt." if peak < _QUIET_PEAK else
            "Mikrofon çalışıyor. Sesin net biçimde alınıyor.")
    return {"ok": peak >= _QUIET_PEAK, "peak": peak, "level": min(peak / _LOUD_PEAK, 1.0), "verdict": said}


def wait_played(seconds: float, grace: float = 5.0) -> bool:
    """Wait for `sd.play()`, but not for ever: a headset pulled out mid-sentence may never say that it is done.

    True when the sound ended by itself or was cut; False when it had to be given up."""
    import sounddevice as sd
    until = time.monotonic() + max(0.0, seconds) + grace
    while time.monotonic() < until:
        try:
            if not sd.get_stream().active:
                return True
        except Exception:                        # closed meanwhile: someone else stopped it
            return True
        time.sleep(0.02)
    try:
        sd.stop()
    except Exception as exc:
        print(f"[Audio] {exc}")
    return False


def play_tone(name: str, seconds: float = 0.6) -> dict:
    """A short, soft tone; whether it was heard only the user knows."""
    try:
        import numpy as np
        import sounddevice as sd
        rate = _RATES["output"]
        wave = 6000 * np.sin(2 * np.pi * 660 * np.arange(int(rate * seconds)) / rate)
        sd.play(wave.astype(np.int16), samplerate=rate, device=resolve(name, "output"))
        if not wait_played(seconds):
            return {"ok": False, "verdict": "Hoparlör sesi bitirmedi; aygıt çıkarılmış ya da yanıt vermiyor olabilir."}
    except Exception as exc:                                   # noqa: BLE001 - said in the panel
        return {"ok": False, "verdict": f"Hoparlörden ses çalınamadı: {exc}"}
    return {"ok": True, "verdict": "Test sesi çalındı. Duydun mu?"}


# ── how loud the chosen speaker is ───────────────────────────────────────────
def _endpoint_for(name: str):
    """The volume of this one output on Windows, not of the one Windows takes by itself; None elsewhere. Windows also remembers devices
    that are gone, under the same name, so only those that are there count."""
    if platform.system() != "Windows" or not name:
        return None
    alike = None
    try:
        from core import com_home
        from core.appidentity import fold
        com_home.ready()
        from pycaw.pycaw import AudioUtilities
        wanted = fold(name)
        for device in AudioUtilities.GetAllDevices():
            try:
                called = fold(device.FriendlyName or "")
                if str(device.state) != "AudioDeviceState.Active" or not called or not (called == wanted or _cut_alike(called, wanted)):
                    continue
                volume = device.EndpointVolume
            except Exception:                                  # noqa: BLE001 - this one does not answer
                continue
            if volume is not None and called == wanted:
                return volume
            alike = alike or volume
    except Exception as exc:                                   # noqa: BLE001
        print(f"[Audio] aygıtın kendi ses düzeyi okunamadı: {exc}")
    return alike


def get_output_volume(name: str = "") -> Optional[int]:
    """0-100 of this output, or the computer's own where one device cannot be asked."""
    try:
        if (volume := _endpoint_for(name)) is not None:
            return min(max(round(100 * volume.GetMasterVolumeLevelScalar()), 0), 100)
        from actions.computer_settings import volume_get
        return volume_get()
    except Exception as exc:                                   # noqa: BLE001
        print(f"[Audio] ses düzeyi okunamadı: {exc}")
        return None


def set_output_volume(percent: int, name: str = "") -> bool:
    level = min(max(int(percent), 0), 100)
    try:
        if (volume := _endpoint_for(name)) is not None:
            volume.SetMasterVolumeLevelScalar(level / 100, None)
            return True
        if name:
            print(f"[Audio] '{name}' kendi düzeyini vermiyor; bilgisayarın sesi ayarlanıyor")
        from actions import computer_settings
        computer_settings.volume_set(level)
        now = computer_settings.volume_get()
        return now is None or abs(now - level) <= 3
    except Exception as exc:                                   # noqa: BLE001
        print(f"[Audio] ses düzeyi ayarlanamadı: {exc}")
        return False
