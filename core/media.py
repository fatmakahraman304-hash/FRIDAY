"""Sound and film files, with ffmpeg: what is in one, a piece of it, smaller, in another format, and its speech in pieces a model can take.

    probe(path)                       -> Media(seconds, film, wide, high, fps, sound, codec …)
    moment("1 dakika 20 saniye")      -> 80.0      also "1:20", "90", "-10" (from the end)
    trim(path, out, start, end)       exactly from the moment asked, not from the nearest key frame
    shrink(path, out, crf | megabytes)
    convert(path, out)    frame(path, out, at)
    speech(path, folder)              -> [(begins at, file)] quiet mono pieces for a transcript; [] when nothing is heard

Every one of them looks at what came out before it is called done: ffmpeg ends happily with an empty film when the piece asked for lies behind the
end. All of them stop when the user says so (core/jobs.py). MediaError carries a sentence for the user.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import NamedTuple

from core.swallowed import note as _swallowed

PIECE = 15 * 60                         # seconds of speech given to a model at once: what it writes down has a longest length too
EXACT = 20 * 60                         # a longer piece of film is copied from the key frame before it: writing it anew would take the evening
STILL = 180                             # seconds without getting any further: it hangs
_FILM = {".mp4", ".mov", ".m4v", ".mkv"}
_SAFE = ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]                 # what every phone and Windows plays
_EVEN = "scale=trunc(iw/2)*2:trunc(ih/2)*2"


class MediaError(ValueError):
    pass


class NoSmaller(MediaError):
    """It is as small as it gets this way; nothing went wrong."""


class Media(NamedTuple):
    seconds: float
    film: bool
    wide: int
    high: int
    fps: float
    sound: bool
    channels: int
    rate: int
    codec: str


def _hidden() -> dict:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _tool(name: str) -> str:
    exe = shutil.which(name)
    if not exe:
        raise MediaError("bunun için ffmpeg gerekli, kurulu değil (winget install --id Gyan.FFmpeg -e)")
    return exe


def _f(value, other: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return other


def probe(path) -> Media:
    path = Path(path)
    try:
        r = subprocess.run([_tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, **_hidden())
        data = json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if isinstance(exc, MediaError):
            raise
        raise MediaError(f"{path.name} okunamadı ({type(exc).__name__})") from None
    streams = data.get("streams") or []
    film = next((s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)          # the cover of a song is not a film
    sound = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not film and not sound:
        raise MediaError(f"{path.name} içinde ses ya da görüntü yok; bozuk, yarım inmiş ya da başka türde bir dosya olabilir")
    seconds = _f((data.get("format") or {}).get("duration")) or max((_f(s.get("duration")) for s in streams), default=0.0)
    wide, high, fps = 0, 0, 0.0
    if film:
        wide, high = int(film.get("width") or 0), int(film.get("height") or 0)
        turn = next((abs(int(_f(x.get("rotation")))) for x in film.get("side_data_list") or [] if "rotation" in x), 0) or abs(int(_f((film.get("tags") or {}).get("rotate"))))
        if turn % 180 == 90:
            wide, high = high, wide                                    # filmed with the phone upright
        up, _, down = str(film.get("avg_frame_rate") or film.get("r_frame_rate") or "0").partition("/")
        fps = _f(up) / (_f(down, 1.0) or 1.0)
    return Media(seconds, bool(film), wide, high, round(fps, 2), bool(sound), int((sound or {}).get("channels") or 0), int(_f((sound or {}).get("sample_rate"))),
                 str((film or sound or {}).get("codec_name") or ""))


def clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def about(m: Media, size: str = "") -> str:
    out = [f"{'Video' if m.film else 'Audio'}: {clock(m.seconds) if m.seconds >= 1 else f'{m.seconds:.1f} s'}"]
    if m.film:
        out.append(f"{m.wide}x{m.high}, {m.fps:g} fps, {m.codec}" + ("" if m.sound else ", no sound"))
    if m.sound:
        out.append(f"{m.channels} ch, {m.rate} Hz" + ("" if m.film else f", {m.codec}"))
    return ", ".join([*out, size] if size else out)


_UNIT = re.compile(r"(?:(saat|sa|h|hours?)|(dakika|dak|dk|min|minutes?|m)|(saniye|san|sn|sec|seconds?|s))\.?(?:['’]?(?:n?[iı]n|[dt][ea]n?|[yn]?[eaiı]|l[iı]k|s[iı]|nde|nda))?")


def moment(said, whole: float = 0.0) -> float | None:
    """The moment said, in seconds; None when nothing is said. "-10" and "son 10 saniye" count from the end."""
    if said is None or isinstance(said, bool) or not str(said).strip():
        return None
    from core.turkish import number
    t = " ".join(re.sub(r"(?<=\d),(?=\d)", ".", str(said).replace("İ", "i").lower()).split())
    back = t.startswith(("-", "son "))
    t = re.sub(r"^(?:-\s*|son )", "", t)
    if m := re.fullmatch(r"(?:(\d+):)?(\d{1,3}):(\d{1,2}(?:\.\d+)?)", t):
        got = int(m[1] or 0) * 3600 + int(m[2]) * 60 + float(m[3])
    elif re.fullmatch(r"\d+(?:\.\d+)?", t):
        got = float(t)
    else:
        got, amount, found = 0.0, [], False
        for word in re.sub(r"(?<=\d)(?=[^\W\d_])", " ", t).split():      # "2dk"
            if unit := _UNIT.fullmatch(word) if amount else None:
                size = " ".join(amount)
                n = _f(size.rstrip("."), -1.0) if size[0].isdigit() else number(size)
                if n is None or n < 0:
                    break
                got, amount, found = got + n * (3600 if unit[1] else 60 if unit[2] else 1), [], True
            else:
                amount.append(word)
        if not found or amount:
            raise MediaError(f"“{said}” hangi an, anlayamadım; 1:20 gibi söyle")
    return max(0.0, whole - got) if back else got


def _span(m: Media, start, end) -> tuple[float, float]:
    a, b = moment(start, m.seconds) or 0.0, moment(end, m.seconds)
    b = m.seconds if not b else min(b, m.seconds) if m.seconds else b
    if m.seconds and a >= m.seconds:
        raise MediaError(f"kayıt {clock(m.seconds)} uzunluğunda; {clock(a)} sonrası yok")
    if b <= a:
        raise MediaError(f"bitiş ({clock(b)}) başlangıçtan ({clock(a)}) önce")
    return a, b


def _end(p) -> None:
    """The program and what it started: ffmpeg from Chocolatey or Scoop is a small starter, and ending that alone leaves the real one writing."""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=15, **_hidden())
        except (OSError, subprocess.SubprocessError) as exc:
            _swallowed(exc)
    if p.poll() is None:
        p.kill()


def _patiently(do, seconds: float = 6.0) -> None:
    """Windows keeps a file closed to others for a moment after its program ended, or while a virus scanner looks at it."""
    end = time.monotonic() + seconds
    while True:
        try:
            do()
            return
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.2)


def _run(before: list, src: Path, after: list, out: Path, longest: float, name: str = "") -> None:
    """ffmpeg into `out` by way of a part file; stopped when the user says so. MediaError with its own last words when it did not work."""
    from core import jobs
    stopped = threading.Event()
    part = out.with_name(f"{out.stem}.part{out.suffix}")
    last = [time.monotonic(), ""]                                      # when it last got further, and how far

    def follow(lines):
        for line in lines:
            if line.startswith((b"out_time=", b"frame=", b"total_size=")) and line != last[1]:
                last[:] = [time.monotonic(), line]
        lines.close()
    with tempfile.TemporaryFile() as words:
        try:
            p = subprocess.Popen([_tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-progress", "pipe:1", *map(str, before), "-i", str(src), *map(str, after), str(part)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=words, **_hidden())
            threading.Thread(target=follow, args=(p.stdout,), daemon=True, name="friday-ffmpeg").start()
        except OSError as exc:
            raise MediaError(f"ffmpeg başlamadı: {exc}") from None

        def stop():
            stopped.set()
            _end(p)
        try:
            with jobs.running(name or f"Ses/görüntü: {src.name}", cancel=stop):
                end = time.monotonic() + longest
                while True:
                    try:
                        p.wait(timeout=1)
                        break
                    except subprocess.TimeoutExpired:
                        now = time.monotonic()
                        if now < end and now - last[0] < STILL:
                            continue
                    stop()
                    p.wait()
                    raise MediaError(f"{int(longest // 60)} dakikada bitmedi, durdurdum" if now >= end else "ffmpeg bu dosyada takıldı, durdurdum")
            if stopped.is_set():
                raise MediaError("durduruldu")
            if p.returncode or not part.is_file() or not part.stat().st_size:
                words.seek(0)
                lines = [ln for ln in words.read()[-4000:].decode("utf-8", "replace").splitlines() if ln.strip()]
                raise MediaError(re.sub(r"^\[[^\]]*\]\s*", "", lines[-1])[:200] if lines else "ffmpeg dosya çıkarmadı")
            _patiently(lambda: part.replace(out))
        finally:
            if p.poll() is None:
                _end(p)
                p.wait()
            try:
                _patiently(lambda: part.unlink(missing_ok=True))
            except OSError as exc:
                _swallowed(exc)                                        # a half file stays; what is told is why there is no result


def _checked(out: Path, seconds: float | None = None) -> Media:
    """What came out, read back; an empty or much too short result is removed and told."""
    try:
        m = probe(out)
        if seconds and (m.seconds < 0.5 * seconds - 0.5 or m.seconds <= 0):
            raise MediaError(f"çıkan dosya {clock(m.seconds)}, olması gereken {clock(seconds)}; saklamadım")
        return m
    except MediaError:
        out.unlink(missing_ok=True)
        raise


def _patience(seconds: float, least: float = 600) -> float:
    return min(6 * 3600.0, max(least, 6 * seconds))


def trim(path, out, start=None, end=None) -> tuple[Path, Media, str]:
    """(file, what it is, a remark). The name's ending may change: a piece of an old film is written as .mp4."""
    path, out = Path(path), Path(out)
    m = probe(path)
    a, b = _span(m, start, end)
    if not m.film:
        _run(["-ss", f"{a:.3f}"], path, ["-t", f"{b - a:.3f}", "-map", "0:a:0", "-vn"], out, _patience(b - a))
        return out, _checked(out, b - a), ""
    if b - a > EXACT and out.suffix.lower() in _FILM:
        _run(["-ss", f"{a:.3f}"], path, ["-t", f"{b - a:.3f}", "-map", "0:V:0", "-map", "0:a:0?", "-c", "copy", "-avoid_negative_ts", "make_zero"], out, _patience(b - a))
        return out, _checked(out, b - a), "uzun olduğu için yeniden kodlanmadan kesildi; başı birkaç saniye önceden başlayabilir"
    if out.suffix.lower() not in _FILM:
        out = out.with_suffix(".mp4")
    _run(["-ss", f"{a:.3f}"], path, ["-t", f"{b - a:.3f}", "-map", "0:V:0", "-map", "0:a:0?", "-vf", _EVEN, "-c:v", "libx264", "-crf", 18, "-preset", "veryfast", *_SAFE, "-c:a", "aac", "-b:a", "192k"],
         out, _patience(b - a))
    return out, _checked(out, b - a), ""


def upright(path, out, start: float, end: float, *, fill: bool = False, side: float = 0.5) -> tuple[Path, Media]:
    """A piece as a 1080 × 1920 film: whole on a soft ground made of itself, or filling the screen with the side that matters."""
    path, out = Path(path), Path(out)
    a, b = _span(probe(path), start, end)
    how = (f"[0:V:0]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920:(iw-ow)*{max(0.0, min(1.0, side)):.3f}:(ih-oh)/2,setsar=1[v]" if fill else
           "[0:V:0]split[p][q];[p]scale=108:192:force_original_aspect_ratio=increase,crop=108:192,boxblur=5:2,scale=1080:1920,eq=brightness=-0.16:saturation=0.8,setsar=1[g];"
           "[q]scale=1080:1920:force_original_aspect_ratio=decrease,setsar=1[f];[g][f]overlay=(W-w)/2:(H-h)/2[v]")
    _run(["-ss", f"{a:.3f}"], path, ["-t", f"{b - a:.3f}", "-filter_complex", how, "-map", "[v]", "-map", "0:a:0?", "-r", 30, "-c:v", "libx264", "-crf", 17, "-preset", "veryfast", *_SAFE, "-c:a", "aac", "-b:a", "192k"], out, _patience(b - a))
    return out, _checked(out, b - a)


def shrink(path, out, crf: int = 28, megabytes: float = 0.0) -> tuple[Path, Media]:
    """Smaller, playable everywhere. With `megabytes` it fits under that size. A result that is not smaller is not kept."""
    path, out = Path(path), Path(out)
    m = probe(path)
    if not m.film:
        raise MediaError(f"{path.name} içinde görüntü yok")
    base = ["-map", "0:V:0", "-map", "0:a:0?"]
    if not megabytes:
        _run([], path, [*base, "-vf", _EVEN, "-c:v", "libx264", "-crf", crf, "-preset", "medium", *_SAFE, "-c:a", "aac", "-b:a", "128k"], out, _patience(m.seconds, 1800))
    else:
        if m.seconds <= 0:
            raise MediaError(f"{path.name} ne kadar sürüyor bilinmiyor; boyuta göre küçültemem")
        voice = 64 if m.sound else 0
        share = 0.94
        for _ in range(4):
            rate = megabytes * 8 * 1024 * 1.024 * share / m.seconds - voice                                # kilobits a second for the picture
            if rate < 80:
                raise MediaError(f"{clock(m.seconds)} süren görüntü {megabytes:g} MB'a izlenir biçimde sığmaz; önce bir bölümünü kes")
            # One pass with a limit, and the size looked at: x264's second pass was seen to stop for ever in the middle of a file.
            tall = 1080 if rate > 2500 else 720 if rate > 900 else 480 if rate > 350 else 360
            fit = f"scale=w='if(gt(iw,ih),-2,min(iw,{tall}))':h='if(gt(iw,ih),min(ih,{tall}),-2)',{_EVEN}"
            _run([], path, [*base, "-vf", fit, "-c:v", "libx264", "-b:v", f"{rate:.0f}k", "-maxrate", f"{1.4 * rate:.0f}k", "-bufsize", f"{3 * rate:.0f}k", "-preset", "medium", *_SAFE,
                            "-c:a", "aac", "-b:a", f"{voice or 64}k"], out, _patience(m.seconds, 1800))
            if out.stat().st_size <= megabytes * 1024 * 1024:
                break
            share *= 0.97 * megabytes * 1024 * 1024 / out.stat().st_size
        else:
            out.unlink(missing_ok=True)
            raise MediaError(f"{megabytes:g} MB'ın altına inmedi")
    got = _checked(out, m.seconds)
    if out.stat().st_size >= path.stat().st_size:
        out.unlink(missing_ok=True)
        raise NoSmaller("zaten sıkıştırılmış; yeniden kodlayınca küçülmüyor. Daha düşük kalite ya da hedef boyut (MB) söyleyebilirsin")
    return out, got


def convert(path, out) -> tuple[Path, Media]:
    path, out = Path(path), Path(out)
    m, kind = probe(path), out.suffix.lower()
    if kind == ".gif":
        if not m.film:
            raise MediaError(f"{path.name} içinde görüntü yok")
        if m.seconds > 60:
            raise MediaError(f"{clock(m.seconds)} süren video GIF için çok uzun; önce bir bölümünü kes")
        _run([], path, ["-filter_complex", "[0:V:0]fps=12,scale='min(iw,480)':-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse", "-loop", 0], out, _patience(m.seconds))
        return out, _checked(out)
    if kind in (".mp3", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".wma", ".aiff", ".aif"):
        if not m.sound:
            raise MediaError(f"{path.name} içinde ses yok")
        how = {".mp3": ["-q:a", 2], ".m4a": ["-c:a", "aac", "-b:a", "192k"], ".ogg": ["-c:a", "libvorbis", "-q:a", 5], ".oga": ["-c:a", "libvorbis", "-q:a", 5]}.get(kind, [])
        _run([], path, ["-map", "0:a:0", "-vn", *how], out, _patience(m.seconds))
        return out, _checked(out, m.seconds)
    if not m.film:
        raise MediaError(f"{path.name} bir ses dosyası; {kind.lstrip('.')} biçimine çevrilmez")
    how = ["-vf", _EVEN, "-c:v", "libx264", "-crf", 20, "-preset", "fast", *_SAFE, "-c:a", "aac", "-b:a", "192k"] if kind in _FILM else [
        "-c:v", "libvpx-vp9", "-crf", 33, "-b:v", 0, "-deadline", "realtime", "-cpu-used", 6, "-row-mt", 1, "-c:a", "libopus"] if kind == ".webm" else ["-q:v", 4] if kind in (".avi", ".wmv", ".mpg", ".mpeg") else []
    _run([], path, ["-map", "0:V:0", "-map", "0:a:0?", *how], out, _patience(m.seconds, 1800))
    return out, _checked(out, m.seconds)


def frame(path, out, at=None) -> float:
    """The picture at a moment, upright and full size; the moment it was taken at."""
    path, out = Path(path), Path(out)
    m = probe(path)
    if not m.film:
        raise MediaError(f"{path.name} içinde görüntü yok")
    asked = moment(at, m.seconds)
    when = min(1.0, m.seconds / 2) if asked is None else asked
    if m.seconds and when > m.seconds + 0.05:
        raise MediaError(f"video {clock(m.seconds)} uzunluğunda; {clock(when)} anı yok")
    for t in (when, max(0.0, when - 0.5), max(0.0, m.seconds - 1.0), 0.0):                                # the very last moment has no picture of its own
        try:
            _run(["-ss", f"{t:.3f}"], path, ["-map", "0:V:0", "-frames:v", 1, "-q:v", 2, "-update", 1], out, 120)
            return t
        except MediaError as exc:
            if str(exc) == "durduruldu" or t == 0.0:
                raise
    raise MediaError("bu andan resim çıkmadı")


def loudest(path) -> float:
    """The loudest moment in dB below the most a file can hold; -91 is digital silence."""
    try:
        r = subprocess.run([_tool("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:a:0", "-vn", "-af", "volumedetect", "-f", "null", "-"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, **_hidden())
    except (OSError, subprocess.SubprocessError) as exc:
        raise MediaError(f"ses düzeyi ölçülemedi ({type(exc).__name__})") from None
    m = re.search(r"max_volume:\s*(-?[\d.]+|-?inf) dB", r.stderr)
    return -91.0 if not m or "inf" in m[1] else float(m[1])


def speech(path, folder) -> list[tuple[float, Path]]:
    """The sound as small mono files of PIECE seconds, each with the moment it begins at. [] when the recording is silent."""
    path, folder = Path(path), Path(folder)
    m = probe(path)
    if not m.sound:
        raise MediaError(f"{path.name} içinde ses yok")
    if loudest(path) < -55:
        return []
    out, at, began = [], 0.0, time.monotonic()
    while at == 0.0 or at < m.seconds - 0.5:
        if time.monotonic() - began > 3600:
            raise MediaError("kayıt çok uzun")
        piece = folder / f"{len(out):03d}.mp3"
        _run(["-ss", f"{at:.3f}"], path, ["-t", PIECE, "-map", "0:a:0", "-vn", "-ac", 1, "-ar", 16000, "-b:a", "48k"], piece, 900)
        out.append((at, piece))
        at += PIECE
        if not m.seconds:
            break
    return out
