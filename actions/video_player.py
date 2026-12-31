"""A film or a picture where FRIDAY's face stands: a file, a film's own address, a YouTube link, or something looked for on YouTube.

It begins without sound: the microphone is open and she may be speaking. The sound comes when the user wants it. What YouTube offers has to be found
first, which takes a few seconds; so the answer is given at once and the film comes after it, unless the user has changed his mind by then. When it
cannot be shown she says so and offers the browser, but never opens one by herself.
"""
from __future__ import annotations

import itertools
import re
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlsplit

from core import outcome
from core.swallowed import note as _swallowed

_ME = "video_player"
_PICTURES = frozenset(".jpg .jpeg .jfif .png .bmp .webp .gif .tif .tiff .avif .heic".split())
_FILMS = frozenset(".mp4 .m4v .mkv .mov .avi .webm .wmv .flv .mpg .mpeg .ts .3gp .ogv".split())
_MOST_LINES = 720                                              # of the picture: the panel is no larger, and a smaller one begins sooner

_numbers = itertools.count(1)
_wanted = [0]                                                  # the number of the last opening or closing; an older opening is dropped


def _next_wish() -> int:
    _wanted[0] = next(_numbers)
    return _wanted[0]


def _say(player, order: str) -> None:
    try:
        getattr(player, "request_say", lambda _order: None)(order)
    except Exception as exc:                                   # noqa: BLE001 - the voice is gone
        _swallowed(exc)


# ── what is meant ────────────────────────────────────────────────────────────
def _is_web(text: str) -> bool:
    return text.lower().startswith(("http://", "https://"))


def _is_youtube(text: str) -> bool:
    return bool(re.search(r"youtube\.com/|youtu\.be/", text, re.I))


def _path(text: str) -> str:
    """The words as a path: without quotes, and out of file:// (where Windows' C: has a slash before it)."""
    path = text.strip().strip("\"'")
    if path.lower().startswith("file://"):
        path = unquote(urlsplit(path).path)
        path = path[1:] if path[2:3] == ":" else path
    return path


def _file(text: str) -> Optional[Path]:
    try:
        path = Path(_path(text) or ".").expanduser()
        return path.resolve() if path.is_file() else None
    except (OSError, ValueError, RuntimeError) as exc:         # words that cannot be a path
        _swallowed(exc)
        return None


def _names_a_file(text: str) -> bool:
    """Does it look like one: a slash in it, or a film's or picture's ending? Then YouTube is not asked for it."""
    return text.lower().startswith("file://") or not _is_web(text) and (bool(re.search(r"[/\\]", text)) or Path(_path(text)).suffix.lower() in _PICTURES | _FILMS)


def _seconds(value) -> Optional[float]:
    """90, "1:30", "01:02:03", "2 dakika 10 saniye", "5. dakikaya git" in seconds."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    from core import turkish
    text = str(value).strip().lower()
    if re.fullmatch(r"\d+(:\d+(?:\.\d+)?)+", text):
        return sum(float(part) * 60 ** i for i, part in enumerate(reversed(text.split(":"))))
    if ordinal := re.match(r"(\d+)\s*\.\s*(dakika|saniye)", text):
        return float(ordinal[1]) * (60 if ordinal[2] == "dakika" else 1)
    if (said := turkish.duration(re.sub(r"\s*\b(?:ileri|geri|sar|git|atla|sonraya|önceye)\b.*$", "", text))) is not None:
        return float(said)
    number = re.search(r"-?\d+(?:[.,]\d+)?", text)
    return float(number[0].replace(",", ".")) if number else None


def _clock(seconds: float) -> str:
    minutes, rest = divmod(int(max(seconds, 0)), 60)
    return f"{minutes // 60}:{minutes % 60:02d}:{rest:02d}" if minutes >= 60 else f"{minutes}:{rest:02d}"


# ── YouTube ──────────────────────────────────────────────────────────────────
def _streams(formats: list) -> tuple[str, str]:
    """(picture, sound) to play; sound is '' when it comes with the picture. YouTube hardly gives both in one any more.

    Of the sounds the original counts, not a dubbing: YouTube marks it, and the dubbings come just as loud and good."""
    usable = [f for f in formats if f.get("url") and str(f.get("protocol") or "").startswith("http")]

    def best(picture: bool, sound: bool, ending: str) -> dict:
        fits = [f for f in usable if (f.get("vcodec") not in (None, "none")) is picture and (f.get("acodec") not in (None, "none")) is sound]
        easy = [f for f in fits if f.get("ext") == ending and (f.get("height") or 0) <= _MOST_LINES]
        return max(easy or fits, key=lambda f: (f.get("language_preference") or 0, f.get("tbr") or 0), default={})
    if both := best(True, True, ""):
        return both["url"], ""
    return best(True, False, "mp4").get("url", ""), best(False, True, "m4a").get("url", "")


def _resolve_youtube(wanted: str) -> tuple[str, str, str, str]:
    """(picture, sound, title, '') or ('', '', '', why not)."""
    def no(why: str) -> tuple[str, str, str, str]:
        return "", "", "", why
    try:
        import yt_dlp
    except ImportError:
        return no("yt-dlp is not installed, so a YouTube video cannot be played inside the HUD. Run: pip install yt-dlp")
    link = wanted
    if not _is_youtube(wanted):
        from core import youtube_find
        found = youtube_find.first(wanted)[0]
        if not found:
            return no("nothing was found for that.")
        link = youtube_find.link(found)
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}) as ydl:
            info = ydl.extract_info(link, download=False) or {}
    except Exception as exc:                                   # noqa: BLE001
        return no(f"the video could not be resolved: {exc}")
    info = next(iter(info.get("entries") or ()), info)         # a link to a list: its first film
    picture, sound = _streams(info.get("formats") or [])
    return (picture, sound, info.get("title") or "", "") if picture else no("no playable stream was offered for that video.")


def _play_youtube(player, wanted: str, wish: int) -> None:
    try:
        picture, sound, title, why = _resolve_youtube(wanted)
        if wish != _wanted[0]:
            return
        if picture:
            player.show_video(picture, title or wanted, muted=True, audio_source=sound)
            return
    except Exception as exc:                                   # noqa: BLE001 - said to the user
        why = str(exc)
    if wish == _wanted[0]:
        _say(player, f"Tell the user in one short sentence, in their own language, that '{wanted}' could not be played on the display ({why}). Offer to open it in the browser, "
                     "and do NOT open it unless they say yes.")


# ── showing, and what is done while it runs ──────────────────────────────────
def _show(player, params: dict, source: str) -> str:
    if not source:
        return outcome.ask(_ME, "what should I play or show?")
    file = _file(source)
    if file and file.suffix.lower() in _PICTURES:
        if not callable(getattr(player, "show_image", None)):
            return outcome.failed(_ME, "this build of the display cannot show pictures", file=file.name)
        _next_wish()
        player.show_image(str(file), file.name)
        return f"status=showing image={file.name} where=display"
    if file:
        _next_wish()
        player.show_video(str(file), file.name, muted=True)
        return f"status=playing file={file.name} where=display sound=muted"
    if _names_a_file(source) or str(params.get("source_type") or "").strip().lower() in ("file", "local", "computer", "disk"):
        return outcome.failed(_ME, f"there is no file at '{source}'. If the exact path is not known, find it with file_controller (action='find') and call again with the path it "
                              "returns", asked=source)
    if _is_web(source) and not _is_youtube(source):
        name = Path(urlsplit(source).path)
        if name.suffix.lower() in _PICTURES:
            return outcome.failed(_ME, "a picture on the web cannot be shown on the display, only a file on this computer - offer to open it in the browser", url=source)
        _next_wish()
        player.show_video(source, name.name[:44], muted=True)
        return "status=playing where=display sound=muted"
    threading.Thread(target=_play_youtube, args=(player, source, _next_wish()), name="video-open", daemon=True).start()
    return f"status=opening source={source}"


def _stop(player) -> str:
    shown = player.video_is_playing()
    _next_wish()                                               # also what is still being looked for
    player.stop_video()
    return "Closed what was on the display." if shown else "Stopped it before it opened."


def _sound(player, on: bool) -> str:
    if not player.video_is_playing():
        return "Nothing is playing."
    player.set_video_muted(not on)
    return "Turned the video's sound on." if on else "Muted the video."


def _state(player) -> dict:
    state = player.video_state() if callable(getattr(player, "video_state", None)) else None
    return state if isinstance(state, dict) else {}


def _pause(player, action: str) -> str:
    player.pause_video(action == "pause")
    time.sleep(0.4)
    now = _state(player)
    if bool(now.get("paused")) != (action == "pause"):
        return outcome.unverified(_ME, "the player has not reported the change yet", wanted=action)
    return outcome.done(_ME, wanted=action, position=_clock(now.get("position") or 0), verified=True)


def _speed(player, asked) -> str:
    number = re.search(r"\d+(?:[.,]\d+)?", str(asked or ""))
    rate = float(number[0].replace(",", ".")) if number else 0.0
    if not 0.25 <= rate <= 3:
        return outcome.ask(_ME, "at what speed (0.25 to 3; 1 = normal)?")
    if not callable(getattr(player, "video_speed", None)):
        return outcome.failed(_ME, "this display cannot change the speed", wanted="speed")
    player.video_speed(rate)
    time.sleep(0.3)
    now = float(_state(player).get("speed") or 0)
    return outcome.done(_ME, wanted="speed", speed=now, verified=True) if abs(now - rate) < 0.01 else outcome.unverified(_ME, "the player has not reported the new speed", wanted="speed")


def _seek(player, action: str, params: dict, state: dict) -> str:
    amount, to = _seconds(params.get("seconds")), _seconds(params.get("position"))
    absolute = action == "seek_to"
    if absolute:
        amount = amount if to is None else to
        if amount is None:
            return outcome.ask(_ME, "to which point in the video (minutes:seconds)?")
    else:
        amount = 10.0 if amount is None else amount
        amount = -abs(amount) if action in ("back", "rewind") else abs(amount) if action == "forward" else amount
    length = float(state.get("duration") or 0)
    there = max(amount if absolute else float(state.get("position") or 0) + amount, 0.0)
    there = min(there, length) if length else there
    player.seek_video(float(amount), not absolute)
    time.sleep(0.5)
    now = float(_state(player).get("position") or 0)
    if abs(now - there) <= 3:
        return outcome.done(_ME, wanted=action, position=_clock(now), duration=_clock(length) if length else None, verified=True)
    return outcome.unverified(_ME, "the jump was sent but the player has not reached that point yet - a stream may still be buffering", wanted=action, position=_clock(now), asked=_clock(there))


def video_player(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    params = parameters or {}
    if player is None:
        return "There is no display to play a video on."
    action = str(params.get("action") or "play").strip().lower()
    if action in ("stop", "close", "hide"):
        return _stop(player)
    if action in ("mute", "unmute", "sound_on", "sound_off"):
        return _sound(player, action in ("unmute", "sound_on"))
    if action not in ("pause", "resume", "speed", "seek", "forward", "back", "rewind", "seek_to"):
        return _show(player, params, next((said for key in ("source", "path", "url", "file", "query") if (said := str(params.get(key) or "").strip())), ""))
    state = _state(player)
    if state.get("kind") != "video":
        return outcome.failed(_ME, "no video is playing on the assistant's display - for a video in another app or the browser, use computer_settings (seek_forward, seek_backward, "
                              "media_play_pause)", wanted=action)
    if action == "speed":
        return _speed(player, params.get("speed"))
    return _pause(player, action) if action in ("pause", "resume") else _seek(player, action, params, state)


TOOL = {
    "name": _ME,
    "description": (
        "A VIDEO or a PICTURE on your own display, where your face is: showing it, closing it, its sound, and moving about in it. Use it whenever the user wants to see something on "
        "the screen, in whatever words. source: the full path of a file, a film's own address, a YouTube link, or what to look for on YouTube. A file's path comes as it is from the "
        "tool that made or found it (file_controller find); never make one up. source_type is what the user MEANT: file = on his computer, web = YouTube or the internet, auto = he did "
        "not say. A video begins WITHOUT sound: unmute only when he asks to hear it. stop closes a picture too. While a video runs: forward and back by seconds (none = 10), seek_to a "
        "position ('1:20'), pause, resume, speed ('1,5 hızla' → 1.5, 'normal' → 1). On status=opening say in one short sentence that it is coming, do not wait and do not call again. If "
        "it fails say why, and open no browser unless he wants one. youtube_video is not for this: it works in the browser and shows nothing here."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "play (shows pictures too) | stop | mute | unmute | forward | back | seek_to | pause | resume | speed",
                       "enum": ["play", "stop", "mute", "unmute", "forward", "back", "seek_to", "pause", "resume", "speed"]},
            "source": {"type": "STRING", "description": "play: a file's path, an address, a YouTube link, or what the user named, in his own words"},
            "source_type": {"type": "STRING", "description": "Where he means it is", "enum": ["auto", "file", "web"]},
            "seconds": {"type": "NUMBER", "description": "forward, back: how many seconds (10)"},
            "position": {"type": "STRING", "description": "seek_to: minutes:seconds ('1:20'), or seconds"},
            "speed": {"type": "NUMBER", "description": "speed: 0.25-3 (1 = normal)"},
        },
        "required": ["action"],
    },
    "handler": video_player,
}
