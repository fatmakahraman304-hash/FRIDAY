"""Painted films: every scene a picture of its own in ONE look, a character of the film's own in front of it, and a camera that goes to
what is being said (video_engine/src/Paint.jsx).

    hero       the film's character once, in six poses on plain green; cut out, so that it is the same figure in every scene
    pictures   one for each scene, painted by core/image_studio.py; kept, so a film that is resumed or changed does not paint them again
    look       a model that sees finds the places the words speak of, and says when a picture is wrong; then it is painted once more
    direct     when the voices are there: which place is seen while which words are said
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from core.swallowed import note as _swallowed

POSES = ("talk", "point", "surprised", "think", "happy", "worried")
ALIVE = ("water", "leaves", "cloth", "lamp", "fire", "smoke", "animal", "people")       # what in a picture can move by itself
AIR = ("dust", "rain", "snow", "sparks", "leaves", "bubbles", "steam")
# the looks: "world" goes into every picture, "hero" draws the character; "" = this look has no host
STYLES = {
    "sinema": {"world": "Richly painted cinematic 2D animation background: atmospheric evening light, deep shadows, warm lamps against a cool blue night, worn textures, brick, wet reflections, fine detail, storybook mood",
               "hero": "a simple hand-drawn 2D cartoon figure: round white head, tiny expressive ink eyes, thin black limbs, thick black outline, dressed in detailed coloured clothes"},
    "kesit": {"world": "Clean flat 2D cartoon illustration with even black outlines, bright solid colours and soft cell shading, shown as a CUTAWAY: the inside of the object, ground, body or machine is cut open so that one sees how it works",
              "hero": "a friendly flat 2D cartoon person with clean black outlines, bright solid colours and a big head"},
    "oyuncak": {"world": "Charming 3D render of a miniature toy world made of clay and painted wood: rounded chunky shapes, soft warm sunlight, gentle shadows, saturated colours, shallow depth, looks touchable",
                "hero": "a chunky 3D clay toy figure with a big round head, large glossy eyes, small hands and carefully made clothes, soft studio light"},
    "bilim3b": {"world": "Highly detailed 3D scientific visualisation, clean cutaway render, smooth materials with subtle gloss, clearly separated parts each in its own strong colour, soft studio light, macro lens, neutral bright background, educational and not bloody", "hero": ""},
    "kagit": {"world": "Layered paper-cut diorama: cut coloured cardboard in many depth layers, visible paper grain, soft shadows between the layers, warm backlight",
              "hero": "a paper-cut puppet figure of coloured cardboard with simple joints and an expressive face"},
}
RULE = " No text, no letters, no numbers, no logo, no watermark, no brand, no known character, no real person."
GREEN = 60                                 # how much greener than red and blue a pixel of the ground is
TALL_ROOM = "Vertical composition: the important thing stands in the middle third of the height; the lowest fifth holds only ground or shadow."


class PaintError(RuntimeError):
    """A sentence for the user."""


def _make(prompt: str, aspect: str, say):
    from core import image_studio
    return image_studio.make(prompt, aspect=aspect, say=say)


def _see(picture: Path, prompt: str):
    from core import gemini
    if not gemini.api_key():
        return None
    from google.genai import types
    kind = "image/png" if picture.suffix.lower() == ".png" else "image/webp" if picture.suffix.lower() == ".webp" else "image/jpeg"
    return gemini.as_json([types.Part(inline_data=types.Blob(data=picture.read_bytes(), mime_type=kind)), types.Part(text=prompt)], tier=gemini.SMART, timeout_ms=120_000)


def _kept(shelf: Path, prompt: str, aspect: str) -> Path:
    return shelf / "Sahneler" / (hashlib.sha256(f"{aspect}|{prompt}".encode("utf-8")).hexdigest()[:24] + ".png")


def _paint(prompt: str, aspect: str, shelf: Path, make, say, again: str = "") -> tuple[Path | None, str]:
    """The picture for this prompt: from the shelf, or painted now and put there."""
    from PIL import Image
    out = _kept(shelf, prompt, aspect)
    if out.is_file() and not again:
        return out, ""
    try:
        got, why = make(prompt + (f" IMPORTANT, the last try was wrong: {again}." if again else ""), aspect, say)
    except Exception as exc:
        _swallowed(exc)
        got, why = None, str(exc)
    if not got or not Path(got).is_file():
        return None, str(why)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(got) as im:
            im.convert("RGB").save(out)
    except OSError as exc:
        out.unlink(missing_ok=True)
        return None, f"resim açılmadı: {exc}"
    out.with_suffix(".json").unlink(missing_ok=True)
    return out, ""


# ── the character ───────────────────────────────────────────────────────────
def _seam(gone, at: int, reach: int) -> int:
    """Where between two figures there is the least of either."""
    a, b = max(1, at - reach), min(len(gone) - 1, at + reach)
    part = gone[a:b]
    low = part.min()
    here = [a + i for i, v in enumerate(part) if v <= low]
    return min(here, key=lambda i: abs(i - at))


def cut_out(sheet: Path, folder: Path, poses=POSES) -> dict[str, str]:
    """Six figures on green (three beside each other, two rows) → {pose: file}. {} when the sheet is not what was asked for."""
    import numpy as np
    from PIL import Image
    with Image.open(sheet) as im:
        px = np.asarray(im.convert("RGB")).astype(np.int16)
    h, w = px.shape[:2]
    green = px[:, :, 1] - np.maximum(px[:, :, 0], px[:, :, 2])
    edge = np.concatenate([green[:4].ravel(), green[-4:].ravel(), green[:, :4].ravel(), green[:, -4:].ravel()])
    if (edge > GREEN).mean() < 0.85:
        return {}
    alpha = 1 - np.clip((green - 18) / 60, 0, 1)
    solid = alpha > 0.5
    row = _seam(solid.sum(axis=1), h // 2, h // 9)
    out: dict[str, str] = {}
    for r, (y0, y1) in enumerate(((0, row), (row, h))):
        across = solid[y0:y1].sum(axis=0)
        x = [0, _seam(across, w // 3, w // 12), _seam(across, 2 * w // 3, w // 12), w]
        for c in range(3):
            part = solid[y0:y1, x[c]:x[c + 1]]
            ys, xs = np.where(part.sum(axis=1) > 2)[0], np.where(part.sum(axis=0) > 2)[0]
            if not len(ys) or not len(xs) or ys[-1] - ys[0] < (y1 - y0) * 0.4 or part.mean() < 0.03:
                continue
            a, b, e, f = y0 + ys[0], y0 + ys[-1] + 1, x[c] + xs[0], x[c] + xs[-1] + 1
            rgb, al = px[a:b, e:f].copy(), alpha[a:b, e:f]
            rgb[:, :, 1] = np.minimum(rgb[:, :, 1], np.maximum(rgb[:, :, 0], rgb[:, :, 2]) + (8 * al).astype(np.int16))        # no green rim
            name = f"kahraman-{poses[r * 3 + c]}.png"
            Image.fromarray(np.dstack([rgb, (al * 255)]).clip(0, 255).astype(np.uint8), "RGBA").save(folder / name)
            out[poses[r * 3 + c]] = name
    return out if len(out) >= 4 else {}


def hero(film: dict, style: str, public: Path, shelf: Path, make, say) -> dict[str, str]:
    look = STYLES[style]["hero"]
    if not look or not film.get("hero"):
        return {}
    ask = (f"Character sheet of ONE and the same figure, {look}. The figure: {film['hero']}. Exactly six full-body poses in a grid of three columns and two rows, all the same size, facing the viewer, head to feet visible, wide empty gaps between them. "
           "Top row: talking with an open hand; pointing to the side with a stretched arm; surprised with raised hands. Bottom row: thinking with a hand at the chin; laughing happily; worried. "
           "Background: one perfectly flat pure green #00FF00 everywhere, no floor, no shadow, no lines between the poses. Nothing on the figure is green." + RULE)
    for again in ("", "the ground must be one flat pure green and the six figures must not touch each other"):
        pic, why = _paint(ask, "3:2", shelf, make, say, again)
        got = cut_out(pic, public) if pic else {}
        if got:
            return got
        if not pic:
            break
    say(f"Karakter ayrı çizilemedi ({why[:80] or 'zemini temiz çıkmadı'}); resimlerin içinde olacak.")
    return {}


# ── the pictures ────────────────────────────────────────────────────────────
def _places(pic: Path, want: list[str], what: str, see) -> dict:
    """{"wrong": what is wrong, "at": {name: [x, y, width, height]}} with numbers from 0 to 1; kept beside the picture."""
    note = pic.with_suffix(".json")
    from core import statefile
    old = statefile.read(note, {}) if note.is_file() else {}
    if isinstance(old, dict) and isinstance(old.get("at"), dict) and isinstance(old.get("alive"), list) and isinstance(old.get("wrong"), str) and all(n in (old.get("asked") or []) for n in want) and "asked" in old:
        return old
    got = see(pic, "This picture belongs to an educational film. It should show: " + what[:500] + '\nJSON only: {"wrong": "empty, or in English what is really wrong: another thing than asked, garbled letters, a body or machine that is plainly false, something unfit to publish", '
              '"places": [{"name": "exactly as given below", "box": [ymin, xmin, ymax, xmax] from 0 to 1000}], "alive": [{"kind": "' + " | ".join(ALIVE) + '", "box": [the same way]}]}\nalive: up to 5 parts of the background that would move in real life, each with a tight box. Leave out what cannot be seen. NAMES: ' + json.dumps(want, ensure_ascii=False))
    out: dict = {"wrong": "", "at": {}, "alive": [], "asked": want}
    if not isinstance(got, dict):
        return out
    out["wrong"] = " ".join(str(got.get("wrong") or "").split())[:200]
    for p in [x for k in ("places", "alive") if isinstance(got.get(k), list) for x in got[k]]:
        try:
            y0, x0, y1, x1 = (max(0.0, min(1.0, float(v) / 1000)) for v in p["box"])
        except (TypeError, ValueError, KeyError):
            continue
        if p.get("kind") in ALIVE and x1 > x0 and y1 > y0 and len(out["alive"]) < 5:
            out["alive"].append({"kind": p["kind"], "x": round((x0 + x1) / 2, 4), "y": round((y0 + y1) / 2, 4), "w": round(x1 - x0, 4), "h": round(y1 - y0, 4)})
        if p.get("name") in want and x1 > x0 and y1 > y0:
            out["at"][p["name"]] = [round((x0 + x1) / 2, 4), round((y0 + y1) / 2, 4), round(x1 - x0, 4), round(y1 - y0, 4)]
    note.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    return out


def fill(film: dict, public: Path, shelf: Path, tall: bool, *, style: str, stage=lambda t: None, say=lambda t: None, make=None, see=None, stop=None) -> None:
    want = [s for s in film["scenes"] if s["kind"] == "paint"]
    if not want:
        return
    make, see, aspect = make or _make, see or _see, "9:16" if tall else "16:9"
    stage("karakter çiziliyor")
    poses = hero(film, style, public, shelf, make, say)
    done = 0
    for i, sc in enumerate(want):
        if stop is not None and stop.is_set():
            raise PaintError("Durdurdun; video yarım kaldı")
        stage(f"sahne {i + 1}/{len(want)} boyanıyor")
        host = sc.pop("hero", None)
        what = sc["draw"]
        if host and poses:
            side = "right" if host["x"] >= 0.5 else "left"
            what += f". No person or main character in the picture; free floor in the {side} part, where a figure will be added"
        elif host and film.get("hero"):
            what += f". In it, {STYLES[style]['hero']}: {film['hero']}"
        prompt = f"{STYLES[style]['world']}. Scene: {what}. {TALL_ROOM if tall else 'Wide composition.'}{RULE}"
        names = list(dict.fromkeys([x["look"] for x in sc["lines"] if x.get("look")] + [m["place"] for m in sc["marks"]]))
        pic, why = _paint(prompt, aspect, shelf, make, say)
        seen = _places(pic, names, what, see) if pic else {}
        if pic and seen["wrong"] and not seen.get("settled"):
            say(f"Sahne {i + 1} yeniden boyanıyor: {seen['wrong'][:120]}")
            better, _why = _paint(prompt, aspect, shelf, make, say, seen["wrong"])
            pic, seen = better, _places(better, names, what, see) if better else {}
            if pic and seen["wrong"]:
                pic.with_suffix(".json").write_text(json.dumps({**seen, "settled": True}, ensure_ascii=False), "utf-8")        # twice is enough; not again on every resume
                say(f"Sahne {i + 1} yine tam olmadı ({seen['wrong'][:100]}); izlerken bak.")
        if not pic:
            say(f"Sahne {i + 1} boyanamadı ({why[:100]}).")
            continue
        file = f"sahne{i + 1}.png"
        shutil.copy2(pic, public / file)
        done += 1
        at = seen["at"]
        sc.update(picture=file, alive=seen["alive"], marks=[{"text": m["text"], "place": m["place"], "x": at[m["place"]][0], "y": at[m["place"]][1], "at": 0.6} for m in sc["marks"] if m["place"] in at])
        for x in sc["lines"]:
            if x.get("look") in at:
                x["spot"] = at[x["look"]]
        if host and poses:
            sc["hero"] = {**host, "poses": poses, "pose": host["pose"] if host["pose"] in poses else next(iter(poses))}
            for x in sc["lines"]:
                if x.get("pose") not in poses:
                    x["pose"] = sc["hero"]["pose"]
    if done < max(2, len(want) * 0.6):
        raise PaintError(f"{len(want)} sahneden yalnız {done} tanesi boyanabildi; yarım video yapmadım. Boyananlar saklandı, 'yarım kalana devam et' deyince kaldığı yerden sürer")
    ready = [s["picture"] for s in want if s.get("picture")]
    for i, sc in enumerate(want):                                      # a scene without its own picture shows its neighbour's from elsewhere
        if not sc.get("picture"):
            k = min(i, len(ready) - 1)
            sc.update(picture=ready[k], alive=next(s["alive"] for s in want if s.get("picture") == ready[k]), marks=[])
    film["cover"].update(picture=ready[0], actor=None)


# ── the camera ──────────────────────────────────────────────────────────────
WIDE = ((0.5, 0.5, 1.0), (0.42, 0.42, 1.3), (0.6, 0.5, 1.22), (0.5, 0.38, 1.38), (0.38, 0.55, 1.26))


def _shot(spot) -> tuple[float, float, float]:
    x, y, w, h = spot
    return x, y, max(1.15, min(1.75, 0.6 / max(w, h * 0.8, 0.05)))


def direct(film: dict) -> None:
    """A cut every two to four seconds: to the place a line speaks of, otherwise to another part of the picture."""
    turn = 0
    for sc in film["scenes"]:
        if sc["kind"] != "paint":
            continue
        marks: list[tuple[float, tuple]] = []
        for j, x in enumerate(sc["lines"]):
            parts = max(1, round(x["dur"] / 3.2))
            for k in range(parts):
                turn += 1
                spot = _shot(x["spot"]) if x.get("spot") and k == 0 else WIDE[0] if (not j and not k) else WIDE[turn % len(WIDE)]
                aside = bool(sc.get("hero") and x.get("spot") and k == 0 and abs(sc["hero"]["x"] - x["spot"][0]) < 0.42)        # he does not stand before what is shown
                if sc.get("hero") and not x.get("spot"):               # the one who speaks stays in the picture
                    spot = (0.5 + (sc["hero"]["x"] - 0.5) * 0.6, 0.55, min(spot[2], 1.22))
                marks.append((0.0 if not marks else x["from"] + k * x["dur"] / parts - 0.05, (*spot, aside)))
        marks = marks or [(0.0, (*WIDE[0], False))]
        ends = [m[0] for m in marks[1:]] + [sc["dur"] + 0.4]
        sc["cuts"] = [{"from": round(t, 3), "dur": round(max(0.2, e - t), 3), "x": s[0], "y": s[1], "zoom": round(s[2], 3), "aside": s[3]} for (t, s), e in zip(marks, ends)]
        for i, m in enumerate(sc["marks"]):
            line = next((x for x in sc["lines"] if x.get("look") == m["place"]), None)
            m["at"] = round(line["from"] + 0.25 if line else 0.6 + i * 0.7, 2)
