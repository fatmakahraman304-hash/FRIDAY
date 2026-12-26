"""Renders and photographs made ready to show, on this computer, in a second: light, colour, sharpness, a straight horizon, a crop to a sheet's
shape, a caption; and several of them on one sheet ("dört renderi tek paftaya diz", "önce / sonra").

The given files are never changed; every result is a new file beside the first one. No model draws here: nothing in the picture is invented.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from core import pictures

MOST_SIDE, MOST_ON_SHEET = 8000, 24
RATIOS = {"kare": 1.0, "a4": 1.4142, "a3": 1.4142, "a4 dik": 1 / 1.4142, "a3 dik": 1 / 1.4142, "hikaye": 9 / 16, "story": 9 / 16, "genis": 16 / 9, "sinema": 2.39}
SHEETS = {"a4": (297, 210), "a3": (420, 297), "a2": (594, 420), "a1": (841, 594)}


class TouchError(ValueError):
    """Said to the user as it is."""


def ratio(said: str) -> float | None:
    from core.turkish import fold
    t = " ".join(fold(said).split())
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*[:x/]\s*(\d+(?:[.,]\d+)?)", t)
    if m:
        a, b = (float(x.replace(",", ".")) for x in m.groups())
        return a / b if a > 0 and b > 0 and .1 <= a / b <= 10 else None
    return next((RATIOS[k] for k in sorted(RATIOS, key=len, reverse=True) if k in t), None)


def _load(path: Path):
    try:
        return pictures.flat(pictures.load(path)).convert("RGB")
    except pictures.Unseen as exc:
        raise TouchError(str(exc)) from None


def _font(px: int):
    from core.arch_drawings import _font as f
    return f(px)


def light(im, exposure=0.0, contrast=0.0, shadows=0.0, highlights=0.0, warmth=0.0, saturation=0.0):
    """Each from −100 to 100, as a photographer's sliders; done in one table per colour, so a large render takes a moment."""
    import numpy as np
    from PIL import Image, ImageEnhance
    x = np.arange(256, dtype=np.float32) / 255
    y = x * 2 ** (exposure / 50)
    y += shadows / 100 * .35 * (1 - x) ** 3 * x * 4
    y += highlights / 100 * .35 * x ** 3 * (1 - x) * 4 - (max(0.0, -highlights) / 100 * .12 * x ** 4)
    y = (y - .5) * (1 + contrast / 100 * .8) + .5
    tables = []
    for shift in (warmth / 100 * .09, warmth / 100 * .015, -warmth / 100 * .09):
        tables.append(np.clip(y * (1 + shift) * 255 + .5, 0, 255).astype(np.uint8))
    im = Image.merge("RGB", [c.point(t.tolist()) for c, t in zip(im.split(), tables)])
    return ImageEnhance.Color(im).enhance(max(0.0, 1 + saturation / 100)) if saturation else im


def auto(im):
    """Black to black and white to white, half a percent at each end left out, all colours together so that nothing turns blue."""
    import numpy as np
    grey = np.asarray(im.convert("L").resize((400, max(1, round(400 * im.height / im.width)))))
    low, high = np.percentile(grey, .5), np.percentile(grey, 99.5)
    if high - low < 20:
        return im
    k = min(2.4, 250 / (high - low))
    middle = np.median(grey)
    lift = min(1.35, max(.8, math.log(.46) / math.log(min(.95, max(.05, (middle - low) * k / 255)))))
    table = [round(max(0.0, min(1.0, (v - low) * k / 255)) ** lift * 255) for v in range(256)]
    return im.point(table * 3)


def straighten(im, degrees: float):
    """Turned by a few degrees and cut to the largest straight frame: no black corners."""
    from PIL import Image
    a = math.radians(abs(degrees))
    w, h = im.size
    turned = im.rotate(degrees, Image.Resampling.BICUBIC, expand=True)
    long, short = max(w, h), min(w, h)
    if short <= 2 * math.sin(a) * math.cos(a) * long or abs(math.sin(a) - math.cos(a)) < 1e-9:
        x = .5 * short
        cw, ch = (x / math.sin(a), x / math.cos(a)) if w >= h else (x / math.cos(a), x / math.sin(a))
    else:
        c2 = math.cos(a) ** 2 - math.sin(a) ** 2
        cw, ch = (w * math.cos(a) - h * math.sin(a)) / c2, (h * math.cos(a) - w * math.sin(a)) / c2
    cx, cy = turned.width / 2, turned.height / 2
    return turned.crop((math.ceil(cx - cw / 2) + 1, math.ceil(cy - ch / 2) + 1, math.floor(cx + cw / 2) - 1, math.floor(cy + ch / 2) - 1))


def crop(im, want: float, where: str = ""):
    from core.turkish import fold
    t = fold(where)
    w, h = im.size
    if w / h > want:
        cw = round(h * want)
        x = 0 if "sol" in t else w - cw if "sag" in t else (w - cw) // 2
        return im.crop((x, 0, x + cw, h))
    ch = round(w / want)
    y = 0 if "ust" in t else h - ch if "alt" in t else (h - ch) // 2
    return im.crop((0, y, w, y + ch))


def caption(im, text: str, where: str = ""):
    """The words on a dark band at the foot (or the head), as large as reads on a sheet."""
    from PIL import Image, ImageDraw
    from core.turkish import fold
    size = max(14, round(im.width / 45))
    font = _font(size)
    band = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(band)
    while d.textlength(text, font=font) > im.width * .92 and size > 10:
        size -= 1
        font = _font(size)
    tall = round(size * 2.1)
    top = 0 if "ust" in fold(where) else im.height - tall
    d.rectangle((0, top, im.width, top + tall), fill=(12, 12, 14, 170))
    d.text((round(im.width * .04), top + tall / 2), text, font=font, fill=(255, 255, 255, 255), anchor="lm")
    return Image.alpha_composite(im.convert("RGBA"), band).convert("RGB")


def _save(im, beside: Path, tail: str, kind: str = "") -> Path:
    from core.pdf_tools import free
    ext = ".jpg" if (kind or beside.suffix.lower()) in (".jpg", ".jpeg", ".heic", ".webp") else ".png"
    out = free(beside.with_name(f"{beside.stem} {tail}{ext}"))
    im.save(out, **({"quality": 93, "subsampling": 0} if ext == ".jpg" else {}))
    return out


def touch(path: Path, p: dict) -> tuple[Path, list[str]]:
    from PIL import ImageFilter, ImageOps
    from core.turkish import number
    im, done = _load(path), []
    if max(im.size) > MOST_SIDE:
        im.thumbnail((MOST_SIDE, MOST_SIDE))

    def n(key, low=-100.0, high=100.0):
        v = p.get(key)
        v = v if isinstance(v, (int, float)) and not isinstance(v, bool) else number(str(v)) if v not in (None, "") else 0
        return max(low, min(high, float(v or 0)))
    turn = n("turn", -270, 270)
    if turn and turn % 90 == 0:
        im = im.rotate(-turn, expand=True)
        done.append(f"{turn:g} derece döndü")
    if abs(n("straighten", -20, 20)) >= .05:
        im = straighten(im, n("straighten", -20, 20))
        done.append("ufku düzeldi")
    if p.get("mirror") in (True, "true"):
        im = ImageOps.mirror(im)
        done.append("aynalandı")
    if str(p.get("ratio") or "").strip():
        want = ratio(str(p["ratio"]))
        if want is None:
            raise TouchError("kırpma oranını anlamadım; 16:9, 4:3, kare ya da a3 de")
        im = crop(im, want, str(p.get("where") or ""))
        done.append(f"{p['ratio']} kırpıldı")
    if p.get("auto") in (True, "true"):
        im = auto(im)
        done.append("ışığı dengelendi")
    values = {k: n(k) for k in ("exposure", "contrast", "shadows", "highlights", "warmth", "saturation")}
    if any(values.values()):
        im = light(im, **values)
        words = {"exposure": "ışık", "contrast": "kontrast", "shadows": "gölgeler", "highlights": "parlak yerler", "warmth": "sıcaklık", "saturation": "renk"}
        done += [f"{words[k]} {v:+.0f}" for k, v in values.items() if v]
    if p.get("grey") in (True, "true"):
        im = ImageOps.grayscale(im).convert("RGB")
        done.append("siyah beyaz oldu")
    if n("sharpen", 0, 100):
        im = im.filter(ImageFilter.UnsharpMask(radius=max(1.0, max(im.size) / 1600), percent=round(n("sharpen", 0, 100) * 2), threshold=2))
        done.append("keskinleşti")
    if str(p.get("text") or "").strip():
        im = caption(im, " ".join(str(p["text"]).split())[:160], str(p.get("where") or ""))
        done.append("yazısı kondu")
    if not done:
        raise TouchError("neyini değiştireyim? Işık, kontrast, sıcaklık, renk, kırpma, düzeltme ya da yazı")
    return _save(im, path, "rötuş"), done


def _grid(shapes: list[float], w: float, h: float, gap: float) -> list[list[int]]:
    """Rows that fill the sheet best: every picture keeps its own shape, a row is as high as its pictures allow."""
    n, best = len(shapes), None
    for rows in range(1, n + 1):
        per, at, plan = n / rows, 0, []
        for r in range(rows):
            end = round((r + 1) * per)
            plan.append(list(range(at, end)))
            at = end
        plan = [r for r in plan if r]
        heights = [(w - gap * (len(r) - 1)) / sum(shapes[i] for i in r) for r in plan]
        total = sum(heights) + gap * (len(plan) - 1)
        k = min(1.0, (h - gap * (len(plan) - 1)) / sum(heights))
        used = sum((x * k) ** 2 * sum(shapes[i] for i in r) for x, r in zip(heights, plan)) / (w * h) if k > 0 and total else 0
        if best is None or used > best[0]:
            best = (used, plan)
    return best[1]


def sheet(files: list[Path], size: str = "a3", title: str = "", names: list[str] | None = None, upright: bool = False, dark: bool = False, dpi: int = 200) -> Path:
    """The pictures in the order given on one sheet, in rows of equal height, each with its caption; as a PDF at the paper's true size."""
    from PIL import Image, ImageDraw
    if not files:
        raise TouchError("hangi resimler?")
    if len(files) > MOST_ON_SHEET:
        raise TouchError(f"bir paftaya en çok {MOST_ON_SHEET} resim sığdırırım")
    mm = SHEETS.get(size.lower().strip(), SHEETS["a3"])
    mm = mm[::-1] if upright else mm
    dpi = min(dpi, 150) if mm[0] * mm[1] > 200_000 else dpi
    px = dpi / 25.4
    W, H = round(mm[0] * px), round(mm[1] * px)
    ink, paper = ((235, 235, 235), (22, 22, 24)) if dark else ((30, 30, 30), (255, 255, 255))
    page = Image.new("RGB", (W, H), paper)
    d = ImageDraw.Draw(page)
    edge, gap, small = round(12 * px), round(5 * px), _font(round(3.4 * px))
    names = names or []
    label = round(6.5 * px) if any(names) else 0
    top = edge
    if title:
        big = _font(round(8 * px))
        d.text((edge, edge), title, font=big, fill=ink)
        top += round(13 * px)
    shapes = []
    for f in files:
        with_size = _load(f)
        shapes.append(with_size.width / with_size.height)
        del with_size
    plan = _grid(shapes, W - 2 * edge, H - top - edge, gap + label)
    heights = [(W - 2 * edge - gap * (len(r) - 1)) / sum(shapes[i] for i in r) for r in plan]
    room = H - top - edge - gap * (len(plan) - 1) - label * len(plan)
    k = min(1.0, room / sum(heights))
    y = top + max(0.0, (room - sum(heights) * k) / 2)
    for r, high in zip(plan, heights):
        high *= k
        x = (W - (sum(shapes[i] for i in r) * high + gap * (len(r) - 1))) / 2
        for i in r:
            w = shapes[i] * high
            im = _load(files[i]).resize((max(1, round(w)), max(1, round(high))), Image.Resampling.LANCZOS)
            page.paste(im, (round(x), round(y)))
            if i < len(names) and names[i]:
                d.text((round(x), round(y + high + 1.2 * px)), names[i][:90], font=small, fill=ink)
            x += w + gap
        y += high + gap + label
    from core.pdf_tools import free
    clean = re.sub(r'[\\/:*?"<>|]+', " ", title).strip()[:60]
    out = free(files[0].with_name(f"{clean or files[0].stem + ' pafta'}.pdf"))
    page.save(out, "PDF", resolution=dpi, quality=92)
    return out
