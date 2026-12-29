"""Drawings for one topic: a dinosaur, an old market, a coin — whatever the film needs and FRIDAY's own set does not have.

The model draws in SVG, which is taken apart here and rebuilt from a short list of shapes and attributes (`clean`): what comes out is
data for video_engine/src/Drawn.jsx, never code, an address or a letter. The new drawings are then laid side by side, looked at
by a model that sees (`look`), and the bad ones drawn once more. What is good is kept in the library, so the next film about the
same thing has it at once.
"""
from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from core.swallowed import note as _swallowed

MOST = 6                                 # new drawings in one film
MOVES = ("sway", "bob", "spin", "pulse", "drift", "blink")
_SHAPES = {"g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "linearGradient", "radialGradient", "stop", "defs"}
_NUM = r"-?\d*\.?\d+(?:e-?\d+)?%?"
_NUMBERS = {"x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "width", "height", "opacity", "fill-opacity", "stroke-opacity", "stroke-width", "offset", "stop-opacity", "stroke-dashoffset"}
_WORDS = {"stroke-linecap": {"round", "butt", "square"}, "stroke-linejoin": {"round", "miter", "bevel"}, "fill-rule": {"evenodd", "nonzero"}, "gradientUnits": {"userSpaceOnUse", "objectBoundingBox"}}
_COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}|none|white|black|transparent|rgba?\([\d., %]{3,40}\)")
_TRANSFORM = re.compile(rf"(?:\s*(?:translate|scale|rotate|skewX|skewY|matrix)\(\s*{_NUM}(?:[\s,]+{_NUM}){{0,5}}\s*\)\s*)+")


class DrawError(ValueError):
    pass


def _camel(name: str) -> str:
    return re.sub(r"-([a-z])", lambda m: m.group(1).upper(), name)


def clean(svg: str, prefix: str) -> list:
    """The drawing as [tag, attributes, children, movement] — only what is on the lists above. DrawError when nothing usable is left."""
    m = re.search(r"<svg\b.*</svg>", str(svg or ""), re.S)
    if not m:
        raise DrawError("no <svg> in the answer")
    text = m.group(0)
    if len(text) > 90_000 or "<!" in text or "<?" in text or "&" in text:
        raise DrawError("too large, or with declarations")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise DrawError(f"not well-formed: {exc}") from None
    count = [0]

    def value(k: str, v: str):
        v = " ".join(v.split())
        if k in _NUMBERS:
            return v if re.fullmatch(_NUM, v) else None
        if k in ("fill", "stroke", "stop-color"):
            ref = re.fullmatch(r"url\(#([\w-]{1,40})\)", v)
            return f"url(#{prefix}-{ref.group(1)})" if ref else v if _COLOUR.fullmatch(v) else None
        if k == "d":
            return v if re.fullmatch(r"[MmLlHhVvCcSsQqTtAaZz\d\s,.eE+-]{2,12000}", v) else None
        if k == "points":
            return v if re.fullmatch(r"[\d\s,.eE+-]{3,6000}", v) else None
        if k in ("transform", "gradientTransform"):
            return v if len(v) < 300 and _TRANSFORM.fullmatch(v) else None
        if k == "stroke-dasharray":
            return v if re.fullmatch(r"[\d\s,.]{1,60}", v) else None
        if k == "id":
            return f"{prefix}-{v}" if re.fullmatch(r"[\w-]{1,40}", v) else None
        return v if v in _WORDS.get(k, ()) else None

    def node(e, depth: int):
        tag = e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""
        if tag not in _SHAPES or depth > 14:
            return None
        count[0] += 1
        if count[0] > 700:
            raise DrawError("too many shapes")
        attrs = {}
        for k, v in e.attrib.items():
            k = k.rsplit("}", 1)[-1]
            if k == "style":                                           # "fill:#abc;stroke-width:3" → the same attributes
                for bit in v.split(";"):
                    a, _, b = bit.partition(":")
                    got = value(a.strip(), b.strip())
                    if got is not None:
                        attrs[_camel(a.strip())] = got
                continue
            got = value(k, v)
            if got is not None:
                attrs[_camel(k)] = got
        kids = [n for n in (node(c, depth + 1) for c in e) if n]
        if tag == "g" and not kids:
            return None
        how = None
        if e.get("data-move") in MOVES:
            at = re.findall(r"-?\d+\.?\d*", e.get("data-at") or "")
            how = {"move": e.get("data-move"), "at": [float(at[0]), float(at[1])] if len(at) >= 2 else [0.0, 0.0]}
        return [tag, attrs, kids, how]
    tree = [n for n in (node(c, 0) for c in root) if n]
    if count[0] < 4:
        raise DrawError("hardly anything is drawn")
    return tree


def _ask(contents):
    from core import gemini
    return gemini.text(contents, tier=gemini.SMART, timeout_ms=180_000) or ""


def draw(want: dict, w: int, h: int, ground: int, *, wrong: str = "", ask=None) -> dict:
    """One drawing: {"kind", "what", "tree", "w", "h"}. DrawError when it did not become one."""
    place = want["kind"] == "place"
    p = (("You draw ONE background for a hand-drawn cartoon as SVG.\n"
          f'<svg viewBox="0 0 {w} {h}">: the whole area is filled, edge to edge. The ground on which characters stand begins at y={ground}; the middle of the picture (x {w * .2:.0f}-{w * .8:.0f}, y {ground - h * .28:.0f}-{ground + 60}) '
          "stays calm, because characters stand there. Depth in three layers: far, middle, near; important things left, right and above.\n") if place else
         ("You draw ONE thing or animal for a hand-drawn cartoon as SVG.\n"
          '<svg viewBox="-100 -100 200 200">: centred, it fills the area, feet or base at y=88, NO background. Recognisable at once by its outline; friendly; eyes with a highlight when it lives.\n'))
    p += (f"WHAT: {want['what']}\nSTYLE: a warm children's-book cartoon, flat colours with one darker shade for shadow, dark outline (stroke #241a16, width {5 if place else 3}, round), rich detail, original.\n"
          "ALLOWED ONLY: g, path, rect, circle, ellipse, line, polyline, polygon, linearGradient, radialGradient, stop, defs. No text, no image, no style element, no filter, no script.\n"
          f'A group may live: <g data-move="{"|".join(MOVES)}" data-at="x,y"> (the point it turns around); a place needs three to six of them (leaves, water, smoke, a sign, a lamp, an animal far away): nothing behind the characters stands still.\n'
          f"{40 if place else 15}-{160 if place else 70} shapes. Reply with the <svg> only.")
    if wrong:
        p += f"\n\nThe last try had this fault; draw it anew without it: {wrong}"
    svg = (ask or _ask)(p)
    tree = clean(svg, "d" + re.sub(r"[^a-z0-9]", "", want["id"])[:20])
    return {"kind": want["kind"], "what": want["what"], "tree": tree, "w": w, "h": h}


def look(picture: Path, drawings: dict, ask=None) -> dict[str, str] | None:
    """What is wrong with each drawing on the sheet: {id: fault}. None = nobody could look."""
    try:
        from PIL import Image
        with Image.open(picture) as im:
            image = im.convert("RGB")
        said = (ask or _ask)([
            "These are drawings for a children's cartoon, each with its id at the top left. For each, compare with what it should be:\n"
            + "\n".join(f"{k}: {d['what']} ({'background with a calm middle for characters' if d['kind'] == 'place' else 'single thing without background'})" for k, d in drawings.items())
            + '\nName only clear faults: not recognisable, parts loose or in the wrong place, nearly empty, ugly overlaps, letters, frightening. '
              'Reply with JSON only: {"id": "fault in one sentence"} for the bad ones; {} when all are good.', image])
        from core import gemini
        got = gemini.parse_json(said, default=None)
    except Exception as exc:
        _swallowed(exc)
        return None
    return {str(k): str(v)[:300] for k, v in got.items() if k in drawings and v} if isinstance(got, dict) else None


# ── the library ─────────────────────────────────────────────────────────────
def shelf(home: Path) -> Path:
    return home / "Çizimler"


def stored(home: Path, tall: bool | None = None) -> dict[str, dict]:
    """Everything drawn before that fits: a background belongs to one shape of picture, a thing to both."""
    out = {}
    if shelf(home).is_dir():
        for p in sorted(shelf(home).glob("*.json"), key=lambda p: -p.stat().st_mtime)[:200]:
            try:
                d = json.loads(p.read_text("utf-8"))
                if d["kind"] in ("place", "thing") and isinstance(d["tree"], list) and (tall is None or d["kind"] == "thing" or (d["h"] > d["w"]) == tall):
                    out.setdefault(str(d["id"]), d)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                _swallowed(exc)
    return out


def store(home: Path, did: str, d: dict) -> None:
    shelf(home).mkdir(parents=True, exist_ok=True)
    side = "" if d["kind"] == "thing" else "-dik" if d["h"] > d["w"] else "-yatay"
    (shelf(home) / f"{did}{side}.json").write_text(json.dumps({**d, "id": did, "at": time.strftime("%Y-%m-%d")}, ensure_ascii=False), "utf-8")


def all_for(film: dict, w: int, h: int, ground: int, home: Path, sheet, *, stage=lambda t: None, say=lambda t: None, ask=None, stop=None) -> dict[str, dict]:
    """Every drawing the film names: from the library, or drawn, looked at and, if need be, drawn once more."""
    have = stored(home, h > w)
    out, new, left = {}, {}, []
    for want in film.get("drawings") or []:
        if want["id"] in have:
            out[want["id"]] = have[want["id"]]
            say(f"[{want['id']}] kütüphanede var")
        else:
            left.append(want)
    wrong: dict[str, str] = {}
    for turn in range(2):
        for i, want in enumerate(left):
            if stop is not None and stop.is_set():
                return out
            stage(f"çizim {i + 1}/{len(left)}: {want['id']}" + (" yeniden" if turn else ""))
            try:
                new[want["id"]] = draw(want, w, h, ground, wrong=wrong.get(want["id"], ""), ask=ask)
                say(f"[{want['id']}] çizildi")
            except DrawError as exc:
                new.pop(want["id"], None)
                wrong[want["id"]] = str(exc)
                say(f"[{want['id']}] çizim kullanılamadı: {exc}")
        if new:
            stage("çizimler denetleniyor")
            picture = sheet(new)
            seen = look(picture, new, ask) if picture else None
            if seen is None:
                say("Çizimlere bakacak model cevap vermedi; onlara videoda sen bak.")
            for k, why in (seen or {}).items():
                wrong[k] = why
                say(f"[{k}] kusurlu: {why}")
                new.pop(k, None)
            for k in list(new):
                if seen is not None:
                    store(home, k, new[k])
                    say(f"[{k}] onaylandı, kütüphaneye kaydedildi")
                out[k] = new.pop(k)
        left = [x for x in left if x["id"] not in out]
        if not left:
            break
    for x in left:
        say(f"[{x['id']}] iki denemede de olmadı; onsuz devam ediyorum")
    return out
