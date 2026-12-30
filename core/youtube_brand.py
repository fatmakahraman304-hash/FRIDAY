"""What a channel is and looks like: name, handle, about text, keywords, round picture, banner. FRIDAY thinks it up, draws it, puts it on.

The model chooses (words, colours, who stands in the picture); the pictures are drawn by the film engine (video_engine/src/Brand.jsx),
so the letters are always right and the channel looks like its films. Names that a channel already has are not taken.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from core.swallowed import note as _swallowed

SCENE = "import {Film} from './Film.jsx';\nexport const Scene = Film;\n"


class BrandError(RuntimeError):
    """A sentence for the user."""


def _s(v, most: int) -> str:
    return " ".join(str(v or "").replace("<", " ").replace(">", " ").split())[:most].strip()


def _colour(v, other: str) -> str:
    return v.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", str(v or "")) else other


def handle(text: str) -> str:
    """What YouTube takes as @name: Latin letters, digits, . _ - , 3 to 30."""
    from core.turkish import fold
    return re.sub(r"[^a-z0-9._-]", "", fold(str(text or "")).lower().replace(" ", ""))[:30].strip("._-")


def _about(v) -> str:
    rows = [" ".join(r.replace("<", " ").replace(">", " ").split()) for r in str(v or "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(rows)).strip()[:950]


def fit(got: dict, *, name: str = "") -> dict:
    from core import youtube_film as yf
    got = got if isinstance(got, dict) else {}
    title = _s(name or got.get("name"), 50)
    cast = []
    for c in got.get("cast") if isinstance(got.get("cast"), list) else []:
        if isinstance(c, dict) and c.get("kind") in yf.CAST and c["kind"] not in ("penguin", "person"):
            row = {"kind": c["kind"]}
            if re.fullmatch(r"#[0-9a-fA-F]{6}", str(c.get("color") or "")):
                row["color"] = c["color"]
            look = yf._outfit(c.get("outfit")) if c["kind"] in yf.HUMANS else {}
            cast.append({**row, **({"outfit": look} if look else {})})
    tag = handle(got.get("handle") or title)
    return {"name": title, "handle": tag if len(tag) >= 3 else handle(title + "kanali"), "slogan": _s(got.get("slogan"), 60), "about": _about(got.get("about")), "keywords": [k for k in dict.fromkeys(_s(k, 40) for k in (got.get("keywords") or []) if isinstance(k, str)) if k][:20],
            "theme": _s(got.get("theme"), 300), "format": got["format"] if got.get("format") in yf.FORMATS else "anlatim", "kids": got.get("kids") is True, "country": got["country"].upper() if re.fullmatch(r"[A-Za-z]{2}", str(got.get("country") or "")) else "TR",
            "main": _colour(got.get("main"), "#3a2a7a"), "second": _colour(got.get("second"), "#6b4fd4"), "accent": _colour(got.get("accent"), "#ffd44f"), "place": got["place"] if got.get("place") in yf.PLACES else "", "light": got["light"] if got.get("light") in yf.LIGHTS else "day",
            "icon": got["icon"] if got.get("icon") in yf.ICONS else "", "letters": (_s(got.get("letters"), 3) or "".join(w[0] for w in title.split()[:2])).upper(), "cast": cast[:2] or ([{"kind": "fox"}] if got.get("kids") is True else [])}


def _taken(name: str) -> bool:
    """Is there a channel of exactly this name already? Unknown counts as no: YouTube itself says so when it matters."""
    from core import youtube_channel as yc
    if not yc.connected():
        return False
    try:
        rows = yc._call("GET", "search", params={"part": "snippet", "type": "channel", "q": name, "maxResults": 10}).get("items") or []
    except yc.ChannelError as exc:
        _swallowed(exc)
        return False
    return any(" ".join(str((r.get("snippet") or {}).get("title") or "").casefold().split()) == name.casefold() for r in rows)


def words_of(accounts: list[dict], *names: str) -> set[str]:
    """What would give the owner away: the parts of his name and of his mail addresses, folded, four letters or more."""
    from core.turkish import fold
    said = [str(a.get("name") or "") for a in accounts] + [str(a.get("email") or "").split("@")[0] for a in accounts] + [str(n or "") for n in names]
    return {w for s in said for w in re.split(r"[^a-z]+", fold(s).lower()) if len(w) >= 4}


def personal(b: dict, mine: set[str]) -> bool:
    """Does the owner's name stand in the channel's name, handle, slogan, letters or about text?"""
    from core.turkish import fold
    short = re.sub(r"[^a-z]", "", fold(f"{b['name']} {b['handle']} {b['slogan']}").lower())
    text = set(re.split(r"[^a-z]+", fold(b["about"]).lower()))
    parts = [w for w in re.split(r"[^a-z]+", fold(f"{b['name']} {b['handle']}").lower()) if len(w) >= 4]
    return any(w in short or w in text for w in mine) or any(p in w for p in parts for w in mine if len(w) >= 8)


CHILDREN = ("a channel for children (about 4-10 years): cartoon friends, stories, playful true facts, riddles, songs of our own; pick ONE clear idea of these that is not full of identical channels. "
            "Name, slogan, colours and figures are such that a child loves them: a short playful name, one or two round friendly animals or figures, bright colours")


def design(wish: str, *, name: str = "", ask=None, taken=None, others: list[str] | None = None, mine: set[str] | None = None) -> dict:
    """One channel, thought through. `wish`: what the owner said, may be empty; `name`: when he chose it himself."""
    from core import youtube_film as yf
    ask, no = ask or yf._ask, list(others or [])
    for _turn in range(3):
        got = ask(
            "Design a new YouTube channel completely, for an owner who wants it to grow and later earn from ads.\n"
            f"THE OWNER'S WISH: {wish or CHILDREN}\n"
            + (f"THE NAME IS FIXED: {name}\n" if name else "") + (f"THESE NAMES ARE TAKEN OR NOT WANTED: {', '.join(no)}\n" if no else "")
            + "Nothing personal: no name, initials, picture or trace of the owner anywhere; the channel has a character of its own.\n"
            + "Language of the channel: Turkish, unless the wish says otherwise. Original: no name, figure, slogan or look of an existing channel, brand, film or person. The about text promises nothing that is not true (no team, awards, experts, numbers).\n"
            f"FORMATS it can make: {json.dumps({k: v['name'] for k, v in yf.FORMATS.items()}, ensure_ascii=False)}\n"
            'JSON only: {"name": "1-3 words, at most 22 letters, easy to say and remember", "handle": "latin letters and digits", "slogan": "at most 45 letters", "theme": "what the channel is about, one sentence in the language of the channel", "format": "its main format, a key from above", '
            '"kids": false, "about": "4-7 short lines for the About page: what you find here, for whom, how often; no links; the first sentence contains the main search words", "keywords": ["12-18 search words"], "country": "TR", '
            '"main": "#rrggbb strong ground colour", "second": "#rrggbb beside it", "accent": "#rrggbb that stands out", '
            f'"place": "one of {" | ".join(yf.PLACES)} or empty for a plain ground", "light": "{" | ".join(yf.LIGHTS)}", "icon": "{" | ".join(yf.ICONS)}", "letters": "1-2 letters", '
            f'"cast": [{{"kind": "{" | ".join(k for k in yf.CAST if k not in ("penguin", "person"))}", "color": "#rrggbb"}}]}}\n'
            "cast: 1-2 figures only if the channel is a cartoon or playful one; otherwise empty, then icon or letters make the picture. kids is true only when the channel is plainly made for small children.")
        b = fit(got, name=name)
        if not b["name"] or not b["about"]:
            continue
        if not name and (b["name"].casefold() in (x.casefold() for x in no) or (taken or _taken)(b["name"])):
            no.append(b["name"])
            continue
        if mine and not name and personal(b, mine):                    # his own name must not stand on it
            no.append(b["name"])
            continue
        return b
    raise BrandError("Kanalı tasarlayacak model kullanılabilir bir sonuç vermedi; biraz sonra yeniden dene")


def draw(b: dict, folder: Path, *, stop=None) -> dict[str, Path]:
    """{"round": 800 × 800 png, "banner": 2560 × 1440 jpg}."""
    from core import video_studio as vs
    if not vs.engine_ready():
        raise BrandError("Resimleri çizmek için önce video motoru kurulmalı")
    vs.refresh_engine()
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "profil.png"
    ok, err = vs.render(vs.engine_dir(), SCENE, {"brand": {**b, "handle": b["handle"]}, "seconds": 1, "fps": 30, "width": 1280, "height": 720}, out, brand=True, browser_exe=vs.browser(), stop=stop)
    wide = folder / "banner.png"
    if not ok or not wide.is_file():
        raise BrandError(f"Kanal resimleri çizilemedi: {err[:160]}")
    from PIL import Image
    small = folder / "banner.jpg"
    with Image.open(wide) as im:                                       # YouTube takes at most 6 MB
        im.convert("RGB").save(small, quality=92)
    wide.unlink(missing_ok=True)
    (folder / "kanal.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), "utf-8")
    return {"round": out, "banner": small}


def home() -> Path:
    from core import youtube_film as yf
    return yf.HOME / "Kanallar"


def folder_for(b: dict) -> Path:
    return home() / f"{time.strftime('%Y%m%d-%H%M%S')}-{b['handle']}"


def as_text(b: dict) -> str:
    return f"{b['name']}  (@{b['handle']})\n{b['slogan']}\n\nKonu: {b['theme']}\n\nHAKKINDA\n{b['about']}\n\nAnahtar kelimeler: {', '.join(b['keywords'])}"
