"""A film from the user's own pictures ("bu klasördeki renderlardan video yap"): slow camera, soft changes, a title — no model, nothing sent anywhere.

Frames are made here with OpenCV and handed to ffmpeg (H.264, plays on every phone). Without ffmpeg OpenCV writes the file itself.
"""
from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path

from core.media import MediaError, _checked, _end, _hidden

SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350)}
KINDS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
FPS, MOST, SOFT = 30, 60, 0.8                       # frames a second; pictures; seconds two pictures overlap


def pictures_in(folder: Path) -> list[Path]:
    """By name as a person counts: 2 before 10."""
    import re
    found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in KINDS and not p.name.startswith((".", "~"))]
    return sorted(found, key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.casefold())])


def _open(path: Path, size: tuple[int, int]):
    """The picture a little larger than the film, upright, in the film's shape: cropped when it nearly fits, else whole on its own blurred self."""
    import cv2
    import numpy as np
    from PIL import Image, ImageOps
    w, h = size
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            under = Image.new("RGBA", im.size, "white")
            im = Image.alpha_composite(under, im)
        rgb = np.asarray(im.convert("RGB"))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    W, H = int(w * 1.15), int(h * 1.15)
    ih, iw = bgr.shape[:2]
    odd = (iw / ih) / (w / h)

    def fill(img, a, b):
        k = max(a / img.shape[1], b / img.shape[0])
        big = cv2.resize(img, (max(a, round(img.shape[1] * k)), max(b, round(img.shape[0] * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        x, y = (big.shape[1] - a) // 2, (big.shape[0] - b) // 2
        return big[y:y + b, x:x + a].copy()
    if 0.74 <= odd <= 1.35:
        return fill(bgr, W, H)
    back = cv2.resize(cv2.GaussianBlur(fill(bgr, W // 8, H // 8), (0, 0), 9), (W, H), interpolation=cv2.INTER_LINEAR)
    back = cv2.convertScaleAbs(back, alpha=0.55)
    k = min(w / iw, h / ih)                          # inside the film's own size, so the camera never cuts it
    whole = cv2.resize(bgr, (max(1, round(iw * k)), max(1, round(ih * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    y, x = (H - whole.shape[0]) // 2, (W - whole.shape[1]) // 2
    back[y:y + whole.shape[0], x:x + whole.shape[1]] = whole
    return back


def _shot(img, size, t: float, n: int):
    """The camera at t (0…1): in on one picture, out on the next."""
    import cv2
    import numpy as np
    w, h = size
    H, W = img.shape[:2]
    t = t * t * (3 - 2 * t)
    near = w / W                                     # the whole larger picture seen
    k = near + (1 - near) * 0.75 * (t if n % 2 == 0 else 1 - t)
    m = np.float32([[k, 0, w / 2 - k * W / 2], [0, k, h / 2 - k * H / 2]])
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _title(text: str, size):
    """(the words as BGR, how strong they are 0…255) for the first picture."""
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    from core.arch_drawings import _font
    w, h = size
    px = max(28, min(w // 14, int(w * 1.6 / max(8, len(text)))))
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    font = _font(px)
    box = d.textbbox((0, 0), text, font=font)
    at = ((w - box[2] + box[0]) // 2 - box[0], int(h * 0.80) - (box[3] - box[1]) // 2 - box[1])
    shade = Image.new("L", size, 0)
    ImageDraw.Draw(shade).text((at[0], at[1] + px // 20), text, font=font, fill=255)
    small = shade.resize((w // 4, h // 4)).filter(ImageFilter.GaussianBlur(px / 16)).resize(size)
    d.text(at, text, font=font, fill=255)
    return cv2.merge([np.asarray(mask)] * 3), cv2.merge([np.asarray(small)] * 3)


def _written(frame, words, strong: float):
    import cv2
    mask, shade = words
    dark = cv2.multiply(frame, cv2.bitwise_not(cv2.convertScaleAbs(shade, alpha=0.75 * strong)), scale=1 / 255)
    return cv2.add(cv2.multiply(dark, cv2.bitwise_not(cv2.convertScaleAbs(mask, alpha=strong)), scale=1 / 255), cv2.convertScaleAbs(mask, alpha=strong))


def frames(paths: list[Path], size, each: float, title: str = ""):
    """Every frame of the film, one after the other. Only two pictures are open at a time."""
    import cv2
    long, soft = max(2, round(each * FPS)), round(min(SOFT, each / 3) * FPS)
    words = _title(title, size) if title else None
    now = _open(paths[0], size)
    for n in range(len(paths)):
        after = _open(paths[n + 1], size) if n + 1 < len(paths) else None
        step = long - (soft if after is not None else 0)
        for i in range(soft if n else 0, long):
            f = _shot(now, size, i / (long - 1), n)
            if after is not None and i >= step:
                a = (i - step + 1) / (soft + 1)
                f = cv2.addWeighted(f, 1 - a, _shot(after, size, (i - step) / (long - 1), n + 1), a, 0)
            if words and n == 0:
                sec = i / FPS
                strong = min(1.0, sec / 0.6, max(0.0, (min(each, 3.5) - 0.3 - sec) / 0.6)) if sec < min(each, 3.5) else 0.0
                if strong > 0.02:
                    f = _written(f, words, strong)
            yield f
        now = after


def length(count: int, each: float) -> float:
    soft = round(min(SOFT, each / 3) * FPS)
    return (count * max(2, round(each * FPS)) - (count - 1) * soft) / FPS


def make(paths: list[Path], out: Path, aspect: str = "16:9", each: float = 4.0, title: str = "", stage=lambda t: None) -> dict:
    """{"path", "seconds", "pictures", "left", "note"}; MediaError when no film came out."""
    import cv2

    from core import jobs
    from PIL import Image
    size = SIZES.get(aspect, SIZES["16:9"])
    good, left = [], []
    for p in paths[:MOST]:
        try:
            with Image.open(p) as im:
                im.verify()
            good.append(p)
        except Exception as exc:                     # noqa: BLE001 - a broken picture is left out and named
            print(f"[Video] {p.name} okunamadı: {type(exc).__name__}")
            left.append(p.name)
    if not good:
        raise MediaError("bu resimlerin hiçbiri açılamadı")
    seconds = length(len(good), each)
    out.parent.mkdir(parents=True, exist_ok=True)
    part, stop = out.with_name(out.stem + ".part.mp4"), threading.Event()
    exe = shutil.which("ffmpeg")
    p = pen = None
    try:
        if exe:
            p = subprocess.Popen([exe, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "pipe:0",
                                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(part)],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_hidden())
        else:
            pen = cv2.VideoWriter(str(part), cv2.VideoWriter_fourcc(*"mp4v"), FPS, size)
            if not pen.isOpened():
                raise MediaError("video yazılamadı; ffmpeg kurulu değil (winget install --id Gyan.FFmpeg -e)")
        total, told = round(seconds * FPS), -1
        with jobs.running(f"Resimlerden video: {out.stem}", cancel=stop.set):
            for i, f in enumerate(frames(good, size, each, title)):
                if stop.is_set():
                    raise MediaError("durduruldu")
                if p is not None:
                    p.stdin.write(f.tobytes())
                else:
                    pen.write(f)
                if i * 10 // max(1, total) != told:
                    told = i * 10 // max(1, total)
                    stage(f"%{told * 10}")
            if p is not None:
                p.stdin.close()
                if p.wait(timeout=300):
                    raise MediaError("ffmpeg videoyu bitiremedi")
            else:
                pen.release()
        part.replace(out)
    except (OSError, subprocess.SubprocessError) as exc:
        raise MediaError(f"video yazılamadı ({type(exc).__name__})") from None
    finally:
        if p is not None and p.poll() is None:
            _end(p)
            p.wait()
        if pen is not None:
            pen.release()
        part.unlink(missing_ok=True)
    if shutil.which("ffprobe"):
        _checked(out, seconds)
    return {"path": str(out), "seconds": seconds, "pictures": len(good), "left": left, "more": max(0, len(paths) - MOST),
            "note": "" if exe else "ffmpeg kurulu olmadığı için bazı telefonlarda açılmayabilir."}
