"""Pictures of every kind, opened as they are seen and saved without losing what matters: turned the right way, their colours kept, whole.

    load(path)               -> the picture, read to its last line; raises Unseen with a sentence for the user
    save(picture, path)      -> in the kind the name says; what that kind cannot hold (transparency, print colours) is turned into what it can
    flat(picture)            -> 8-bit RGB on white, in the colours of a screen
    about(path)              -> what is known of it: size, pages, when and with what it was taken, where
"""
from __future__ import annotations

import io
import math
from pathlib import Path

from core.swallowed import note as _swallowed

KINDS = {".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".avif", ".ico", ".tga", ".jp2", ".mpo", ".heic", ".heif", ".psd", ".svg"}
MOST_PIXELS = 300_000_000             # an A0 sheet scanned at 400 dpi; what is larger is told, not tried
_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".jfif": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP", ".tif": "TIFF", ".tiff": "TIFF", ".gif": "GIF", ".pdf": "PDF", ".ico": "ICO",
            ".avif": "AVIF", ".jp2": "JPEG2000", ".tga": "TGA"}
_HOLDS = {"JPEG": ("RGB", "L", "CMYK"), "PNG": ("RGB", "RGBA", "L", "LA", "P", "1", "I;16"), "WEBP": ("RGB", "RGBA"), "BMP": ("RGB", "L", "P", "1"), "TIFF": ("RGB", "RGBA", "L", "LA", "P", "1", "CMYK", "I;16"),
          "GIF": ("RGB", "RGBA", "L", "P", "1"), "PDF": ("RGB", "L"), "ICO": ("RGB", "RGBA"), "AVIF": ("RGB", "RGBA"), "JPEG2000": ("RGB", "RGBA", "L"), "TGA": ("RGB", "RGBA", "L")}


class Unseen(ValueError):
    """Why the picture cannot be opened; the sentence is for the user."""


def _pillow():
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MOST_PIXELS // 2                          # Pillow refuses at twice this
    return Image


def _drawn(path: Path):
    """An SVG has no pixels: Qt draws it, its longer side 2400."""
    Image = _pillow()
    try:
        from PyQt6.QtCore import QByteArray, QBuffer, Qt
        from PyQt6.QtGui import QImage, QPainter
        from PyQt6.QtSvg import QSvgRenderer
    except ImportError:
        raise Unseen(f"{path.name} çizgisel (SVG) bir resim; bu cihazda açamıyorum") from None
    drawing = QSvgRenderer(str(path))
    size = drawing.defaultSize()
    if not drawing.isValid() or size.width() <= 0 or size.height() <= 0:
        raise Unseen(f"{path.name} açılamadı; SVG bozuk olabilir")
    size.scale(2400, 2400, Qt.AspectRatioMode.KeepAspectRatio)
    sheet = QImage(size, QImage.Format.Format_ARGB32)
    sheet.fill(0)
    pen = QPainter(sheet)
    drawing.render(pen)
    pen.end()
    box = QBuffer(data := QByteArray())
    box.open(QBuffer.OpenModeFlag.WriteOnly)
    sheet.save(box, "PNG")
    return Image.open(io.BytesIO(bytes(data)))


def opened(path):
    """Pillow's picture, not yet read; the reason in words when it is none."""
    path = Path(path)
    Image = _pillow()
    if path.suffix.lower() == ".svg":
        return _drawn(path)
    try:
        return Image.open(path)
    except Image.DecompressionBombError:
        raise Unseen(f"{path.name} çok büyük; en çok {MOST_PIXELS // 1_000_000} megapiksel açabiliyorum. Yarı çözünürlükte kaydedersen olur") from None
    except (FileNotFoundError, PermissionError):
        raise
    except Exception as exc:
        with open(path, "rb") as f:
            head = f.read(32)
        if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1"):
            raise Unseen(f"{path.name} iPhone'un HEIC biçiminde; onu açamıyorum. Telefonda paylaşırken 'En Uyumlu' (JPEG) seçersen ya da Fotoğraflar'da JPG olarak kaydedersen olur") from None
        _swallowed(exc)
        raise Unseen(f"{path.name} resim olarak açılamadı; bozuk, yarım inmiş ya da başka türden bir dosya olabilir") from None


def load(path):
    from PIL import ImageOps
    im = opened(path)
    try:
        im.load()
        return ImageOps.exif_transpose(im)                             # a copy: the file is let go of
    except MemoryError:
        raise Unseen(f"{Path(path).name} belleğe sığmıyor ({im.width}×{im.height})") from None
    except Exception as exc:                                           # half a picture would come out with a grey lower part
        _swallowed(exc)
        raise Unseen(f"{Path(path).name} yarım ya da bozuk; sonuna kadar okunamadı") from None
    finally:
        im.close()


def _screen_colours(im):
    """A phone writes its colours in a wider scale, print in four inks; saved without that note they come out pale or wrong."""
    icc = im.info.get("icc_profile")
    if not icc or im.mode not in ("RGB", "RGBA", "CMYK"):
        return im
    try:
        from PIL import ImageCms
        own = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        if im.mode != "CMYK" and "srgb" in (ImageCms.getProfileDescription(own) or "").lower():
            return im
        out = ImageCms.profileToProfile(im, own, ImageCms.createProfile("sRGB"), outputMode="RGBA" if im.mode == "RGBA" else "RGB")
        out.info.pop("icc_profile", None)
        return out
    except Exception as exc:                                           # a broken note: the numbers as they are
        _swallowed(exc)
        return im


def _eight_bits(im):
    """16-bit scans and measured values as 0–255: a 12-bit picture by its own full scale, heights between their lowest and highest."""
    import numpy as np

    Image = _pillow()
    a = np.asarray(im, dtype=np.float64)
    a = np.nan_to_num(a)
    lo, hi = float(a.min()), float(a.max())
    if im.mode != "F" and lo >= 0 and hi <= 65535:
        lo, hi = 0.0, 255.0 if hi <= 255 else 2.0 ** math.ceil(math.log2(hi + 1)) - 1
    a = (a - lo) / (hi - lo) * 255.0 if hi > lo else np.zeros_like(a)
    return Image.fromarray(a.clip(0, 255).astype("uint8"), "L")


def flat(im):
    """Upright 8-bit RGB: transparent on white (not on black), 16-bit and float scaled, CMYK, palette and grey turned over."""
    from PIL import ImageOps
    Image = _pillow()
    try:
        im = ImageOps.exif_transpose(im)
    except Exception as exc:
        _swallowed(exc)
    if im.mode in ("I;16", "I;16B", "I;16L", "I;16N", "I", "F"):
        im = _eight_bits(im)
    im = _screen_colours(im)
    if im.mode == "P" and "transparency" in im.info or im.mode in ("RGBa", "La", "PA"):
        im = im.convert("RGBA")
    if im.mode in ("RGBA", "LA"):
        rgba = im.convert("RGBA")
        sheet = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        sheet.alpha_composite(rgba)
        return sheet.convert("RGB")
    return im if im.mode == "RGB" else im.convert("RGB")


def save(im, path, quality: int = 92) -> Path:
    """Written whole under its name, or not at all."""
    path = Path(path)
    kind = _FORMATS.get(path.suffix.lower())
    if kind is None:
        raise Unseen(f"{path.suffix or 'bu'} biçiminde kaydedemiyorum; png, jpg, webp, tif, bmp, gif ya da pdf olabilir")
    if im.mode not in _HOLDS[kind]:
        clear = im.mode in ("RGBa", "La", "PA", "LA", "RGBA") or im.mode == "P" and "transparency" in im.info
        im = _screen_colours(im).convert("RGBA") if clear and "RGBA" in _HOLDS[kind] else flat(im)
    more: dict = {}
    if im.info.get("icc_profile") and kind in ("JPEG", "PNG", "WEBP", "TIFF", "AVIF"):
        more["icc_profile"] = im.info["icc_profile"]
    if im.info.get("dpi") and kind in ("JPEG", "PNG", "TIFF") and all(0 < float(d) < 100_000 for d in im.info["dpi"]):
        more["dpi"] = tuple(float(d) for d in im.info["dpi"])          # a scan keeps its scale
    if kind in ("JPEG", "WEBP", "AVIF", "PDF"):
        more["quality"] = quality
    if kind == "JPEG":
        more["optimize"] = True
    if kind == "TIFF":                                                 # not the packing it came with: that may be one for black and white only
        more["compression"] = "tiff_lzw"
    part = path.with_name(path.name + ".part")
    try:
        im.save(part, kind, **more)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def _degrees(value, side: str) -> float | None:
    try:
        d, m, s = (float(x) for x in value)
        got = d + m / 60 + s / 3600
        return -got if side in ("S", "W") else got
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def about(path) -> dict:
    """{"format", "width", "height", "mode", "frames", "dpi", "taken", "camera", "place"}; what the file does not say is not there."""
    with opened(path) as im:
        return _about(im)


def _about(im) -> dict:
    out: dict = {"format": im.format or "SVG", "mode": im.mode, "frames": getattr(im, "n_frames", 1)}
    wide, high = im.size
    try:
        exif = im.getexif()
        if exif.get(0x0112) in (5, 6, 7, 8):
            wide, high = high, wide
        inner = exif.get_ifd(0x8769)
        taken = str(inner.get(0x9003) or exif.get(0x0132) or "").strip("\x00 ")
        if len(taken) >= 16 and taken[:4].isdigit() and taken[:4] != "0000":
            out["taken"] = f"{taken[8:10]}.{taken[5:7]}.{taken[:4]} {taken[11:16]}"
        camera = " ".join(dict.fromkeys(" ".join(str(exif.get(t) or "").replace("\x00", "").strip() for t in (0x010F, 0x0110)).split()))
        if camera:
            out["camera"] = camera[:80]
        gps = exif.get_ifd(0x8825)
        spot = [_degrees(gps.get(k + 1), str(gps.get(k) or "").strip("\x00 ")) for k in (1, 3)]
        if None not in spot and any(spot):
            out["place"] = (round(spot[0], 6), round(spot[1], 6))
    except Exception as exc:
        _swallowed(exc)
    out["width"], out["height"] = wide, high
    dpi = im.info.get("dpi")
    if dpi and float(dpi[0]) > 1:
        out["dpi"] = round(float(dpi[0]))
    return out
