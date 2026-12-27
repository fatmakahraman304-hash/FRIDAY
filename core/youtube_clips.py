"""Real footage for a film: free stock from Pexels and Pixabay, or the owner's own videos and pictures.

The script names what is seen in each scene in a few English words. Those are searched, the candidates of all scenes are laid on one
sheet, and a model that sees picks what fits — and, in a children's film, only what is fit for children. What was used lately is
passed over, so that films do not look alike. Both services are free with a key of the owner's own; who filmed it stands in the
film's description, as they ask. Idea: harry0703/MoneyPrinterTurbo (MIT); none of its code is here.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
import urllib.parse
from pathlib import Path

from core.swallowed import note as _swallowed

VIDEO = {".mp4", ".mov", ".webm", ".m4v", ".mkv"}
PICTURE = {".jpg", ".jpeg", ".png", ".webp"}
LONGEST_CUT = 5.0                        # seconds one clip stays: then something new is seen
BIGGEST = 150 * 1024 * 1024
KEEP_DAYS = 30
ROW = 4                                  # candidates looked at for each scene
SITES = {"pexels": "Pexels", "pixabay": "Pixabay"}


class ClipError(RuntimeError):
    """A sentence for the user."""


def keys() -> dict[str, str]:
    from memory.config_manager import get_plugin_config
    cfg = get_plugin_config("youtube")
    return {s: str(cfg.get(f"{s}_key") or "").strip() for s in SITES if str(cfg.get(f"{s}_key") or "").strip()}


def save_key(site: str, key: str) -> str:
    """Try the key, then keep it; what to tell the owner."""
    from memory.config_manager import save_plugin_config
    key = "".join(str(key or "").split())
    if site not in SITES or not re.fullmatch(r"[\w-]{16,120}", key):
        return "Bu bir anahtara benzemiyor."
    try:
        _search(site, key, "nature", False, None)
    except ClipError as exc:
        return f"{exc}."
    save_plugin_config("youtube", {f"{site}_key": key})
    return f"{SITES[site]} anahtarı çalışıyor, kaydettim."


def _http():
    import httpx
    return httpx


def _search(site: str, key: str, words: str, tall: bool, cache: Path | None) -> list[dict]:
    """[{site, id, seconds, thumb, by, page, files: [(w, h, url)]}] — the same question is not sent twice within a day (Pixabay's rule)."""
    file = cache / f"ara-{hashlib.sha256(f'{site}|{words}|{tall}'.encode()).hexdigest()[:20]}.json" if cache else None
    if file and file.is_file() and time.time() - file.stat().st_mtime < 86400:
        try:
            return json.loads(file.read_text("utf-8"))
        except (OSError, ValueError) as exc:
            _swallowed(exc)
    try:
        if site == "pexels":
            r = _http().get("https://api.pexels.com/v1/videos/search", params={"query": words, "orientation": "portrait" if tall else "landscape", "size": "medium", "per_page": 15}, headers={"Authorization": key}, timeout=25)
        else:
            r = _http().get("https://pixabay.com/api/videos/", params={"key": key, "q": words[:100], "safesearch": "true", "per_page": 15}, timeout=25)
    except Exception as exc:
        raise ClipError(f"{SITES[site]} sitesine ulaşılamadı ({type(exc).__name__})") from None            # the address holds Pixabay's key: never shown
    if r.status_code == 429:
        raise ClipError(f"{SITES[site]} şu an çok istek aldı; biraz sonra yeniden dene")
    if r.status_code in (400, 401, 403):
        raise ClipError(f"{SITES[site]} anahtarı kabul etmedi")
    if r.status_code != 200:
        raise ClipError(f"{SITES[site]} cevap vermedi ({r.status_code})")
    out = []
    try:
        data = r.json()
        for v in data.get("videos" if site == "pexels" else "hits") or []:
            if site == "pexels":
                files = [(f.get("width") or 0, f.get("height") or 0, f["link"]) for f in v.get("video_files") or [] if f.get("file_type") == "video/mp4" and f.get("link")]
                out.append({"site": site, "id": f"pexels-{v['id']}", "seconds": float(v.get("duration") or 0), "thumb": v.get("image") or "", "by": str((v.get("user") or {}).get("name") or ""), "page": v.get("url") or "", "files": files})
            else:
                kinds = [f for f in (v.get("videos") or {}).values() if f.get("url")]
                out.append({"site": site, "id": f"pixabay-{v['id']}", "seconds": float(v.get("duration") or 0), "thumb": next((f["thumbnail"] for f in kinds if f.get("thumbnail")), ""), "by": str(v.get("user") or ""), "page": v.get("pageURL") or "",
                            "files": [(f.get("width") or 0, f.get("height") or 0, f["url"]) for f in kinds]})
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ClipError(f"{SITES[site]} beklenmeyen bir cevap verdi ({type(exc).__name__})") from None
    out = [v for v in out if v["files"] and v["seconds"] >= 2]
    if file:
        cache.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(out), "utf-8")
    return out


def _best_file(files: list, w: int, h: int) -> str:
    """The smallest copy that still fills the picture; the largest one when none does. 4K would only slow the work down."""
    fills = lambda f: min(f[0] / w, f[1] / h)                                                                         # noqa: E731
    good = [f for f in files if fills(f) >= 0.66]
    return (min(good, key=lambda f: f[0] * f[1]) if good else max(files, key=lambda f: f[0] * f[1]))[2]


def _fetch(url: str, out: Path, most: int = BIGGEST) -> Path:
    host = urllib.parse.urlsplit(url)
    if host.scheme != "https" or not any((host.hostname or "") == d or (host.hostname or "").endswith("." + d) for d in ("pexels.com", "pixabay.com")):
        raise ClipError("Görüntü beklenmeyen bir adresten geldi")
    if out.is_file() and out.stat().st_size > 1000:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".yarim")
    try:
        size = 0
        with _http().stream("GET", url, timeout=60, follow_redirects=False) as r, part.open("wb") as f:
            if r.status_code != 200:
                raise ClipError(f"görüntü indirilemedi ({r.status_code})")
            for bit in r.iter_bytes():
                size += len(bit)
                if size > most:
                    raise ClipError("görüntü çok büyük")
                f.write(bit)
        if size < 1000:
            raise ClipError("görüntü boş geldi")
        part.replace(out)
        return out
    except ClipError:
        raise
    except Exception as exc:
        raise ClipError(f"görüntü indirilemedi ({type(exc).__name__})") from None
    finally:
        part.unlink(missing_ok=True)


def _sheet(rows: list[tuple[dict, list[dict]]], cache: Path) -> tuple[object, dict[str, dict]]:
    """The candidates of all scenes on one picture, each with its number (scene.candidate)."""
    from PIL import Image, ImageDraw
    cw, ch = 300, 190
    im = Image.new("RGB", (cw * ROW, ch * len(rows)), "#20222a")
    draw, named = ImageDraw.Draw(im), {}
    for y, (_sc, found) in enumerate(rows):
        for x, v in enumerate(found[:ROW]):
            try:
                p = _fetch(v["thumb"], cache / f"{v['id']}.jpg", 8 * 1024 * 1024)
                with Image.open(p) as t:
                    t = t.convert("RGB")
                    t.thumbnail((cw - 8, ch - 8))
                    im.paste(t, (x * cw + 4, y * ch + 4))
            except (ClipError, OSError, ValueError) as exc:
                _swallowed(exc)
                continue
            name = f"{y + 1}.{x + 1}"
            draw.rectangle((x * cw + 4, y * ch + 4, x * cw + 60, y * ch + 26), fill="black")
            draw.text((x * cw + 10, y * ch + 8), name, fill="white")
            named[name] = v
    return im, named


def _pick(rows, cache: Path, kids: bool, ask=None) -> dict[int, list[dict]] | None:
    """For each scene the candidates that fit, best first. None = nobody could look."""
    try:
        im, named = _sheet(rows, cache)
        if not named:
            return None
        said = (ask or _see)(["Stock footage for a film. Each row is one scene; the pictures are numbered scene.candidate. The scenes:\n"
                             + "\n".join(f"{i + 1}: {sc['search']} — spoken: {' '.join(x['text'] for x in sc['lines'])[:200]}" for i, (sc, _f) in enumerate(rows))
                             + "\nName for each scene the candidates that show what is meant, best first. Leave out what does not fit, written advertising, brands"
                             + (", and everything unfit for small children: alcohol, smoking, weapons, blood, fear, bare skin" if kids else "")
                             + '. JSON only: {"1": ["1.2", "1.1"], "2": []}', im])
        from core import gemini
        got = gemini.parse_json(said, default=None)
    except Exception as exc:
        _swallowed(exc)
        return None
    if not isinstance(got, dict):
        return None
    return {i: [named[str(n)] for n in got.get(str(i + 1)) or [] if str(n) in named and str(n).startswith(f"{i + 1}.")] if isinstance(got.get(str(i + 1)), list) else [] for i in range(len(rows))}


def _see(contents) -> str:
    from core import gemini
    return gemini.text(contents, tier=gemini.SMART, timeout_ms=120_000) or ""


def own(folder: Path) -> list[Path]:
    """The owner's own material, in the order of its names."""
    return sorted((p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in VIDEO | PICTURE and not p.name.startswith(".")), key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())])[:60]


def _seconds(path: Path) -> float:
    try:
        from core import media
        return media.probe(path).seconds
    except Exception as exc:                                          # no ffmpeg here: the film engine reads it all the same
        _swallowed(exc)
        return 0.0


def fill(film: dict, public: Path, shelf: Path, tall: bool, *, kids: bool, folder: str = "", stage=lambda t: None, say=lambda t: None, ask=None, stop=None) -> None:
    """Find the footage of every kind=clip scene and put it into `public`. A scene without any becomes a picture to be drawn."""
    want = [s for s in film["scenes"] if s["kind"] == "clip"]
    if not want:
        return
    cache = shelf / "Klipler"
    credits: dict[str, set] = {}
    if folder:
        mine = own(Path(folder))
        if not mine:
            raise ClipError("O klasörde video ya da resim yok")
        stage("görüntüler hazırlanıyor")
        for i, sc in enumerate(want):
            src = mine[i % len(mine)]
            name = f"klip{i % len(mine) + 1}{src.suffix.lower()}"
            if not (public / name).is_file():
                shutil.copy2(src, public / name)
            sc["found"] = [{"file": name, "still": src.suffix.lower() in PICTURE, "seconds": 0.0 if src.suffix.lower() in PICTURE else _seconds(src)}]
        if any(p.suffix.lower() in PICTURE for p in mine[:1]):
            film["cover"].update(picture=want[0]["found"][0]["file"], actor=None)
        say(f"Klasöründeki {len(mine)} dosyadan {min(len(mine), len(want))} tanesini kullandım.")
        return
    have = keys()
    if not have:
        raise ClipError("Gerçek görüntü için ücretsiz Pexels ya da Pixabay anahtarı gerekiyor; YouTube ekranında Kurulum'dan ekleyebilir ya da kendi klasörünü seçebilirsin")
    used_file = cache / "kullanilan.json"
    try:
        used = list(json.loads(used_file.read_text("utf-8")))[-300:] if used_file.is_file() else []
    except (OSError, ValueError, TypeError) as exc:
        _swallowed(exc)
        used = []
    size, rows, trouble = ((1080, 1920) if tall else (1920, 1080)), [], ""
    for i, sc in enumerate(want):
        if stop is not None and stop.is_set():
            raise ClipError("Durdurdun; video yarım kaldı")
        stage(f"görüntü aranıyor {i + 1}/{len(want)}: {sc['search'][:40]}")
        found: list[dict] = []
        for site, key in have.items():
            try:
                found += _search(site, key, sc["search"], tall, cache)
            except ClipError as exc:
                trouble = str(exc)
                say(f"{exc}.")
            if len([v for v in found if v["id"] not in used]) >= ROW:
                break
        taken = {v["id"] for _s, f in rows for v in f}
        rows.append((sc, sorted((v for v in found if v["id"] not in taken), key=lambda v: v["id"] in used)[:ROW]))          # new ones first; sorting keeps the site's order
    if not any(f for _s, f in rows):
        raise ClipError(trouble or "Bu konuya uygun görüntü bulunamadı")
    chosen: dict[int, list[dict]] = {}
    for a in range(0, len(rows), 8):                                  # eight scenes on one sheet can still be read
        stage("görüntüler seçiliyor")
        got = _pick(rows[a: a + 8], cache, kids, ask)
        if got is None:
            if kids:
                raise ClipError("Görüntülere bakacak model cevap vermedi; çocuk videosuna denetlenmemiş görüntü koymuyorum")
            say("Görüntülere bakacak model cevap vermedi; sitenin sırasını kullandım, izlerken sen bak.")
            got = {i: f for i, (_s, f) in enumerate(rows[a: a + 8])}
        chosen.update({a + i: f for i, f in got.items()})
    for i, sc in enumerate(want):
        sc["found"] = []
        for v in chosen.get(i, [])[:2]:
            stage(f"görüntü indiriliyor {i + 1}/{len(want)}")
            try:
                p = _fetch(_best_file(v["files"], *size), cache / f"{v['id']}-{'dik' if tall else 'yatay'}.mp4")
            except ClipError as exc:
                say(f"{v['id']}: {exc}")
                continue
            shutil.copy2(p, public / f"{v['id']}.mp4")
            sc["found"].append({"file": f"{v['id']}.mp4", "still": False, "seconds": v["seconds"]})
            credits.setdefault(SITES[v["site"]], set()).add(v["by"])
            used.append(v["id"])
            if not film["cover"].get("picture") and (cache / f"{v['id']}.jpg").is_file():
                shutil.copy2(cache / f"{v['id']}.jpg", public / "kapak-kare.jpg")
                film["cover"].update(picture="kapak-kare.jpg", actor=None)
        if not sc["found"]:
            say(f"'{sc['search']}' için uygun görüntü yok; bu sahneyi çizdiriyorum.")
            sc.update(kind="picture", draw=sc["search"])
    if sum(s["kind"] == "clip" for s in want) < max(1, len(want) // 2):
        raise ClipError(f"{len(want)} sahnenin yalnız {sum(s['kind'] == 'clip' for s in want)} tanesine uygun görüntü bulundu; konuyu biraz daha somut yazar mısın")
    film["credits"] = "Görüntüler: " + "; ".join(f"{site} ({', '.join(sorted(n for n in names if n)[:12])})" for site, names in credits.items())
    cache.mkdir(parents=True, exist_ok=True)
    used_file.write_text(json.dumps(used[-300:]), "utf-8")
    for old in cache.iterdir():
        if old.is_file() and old != used_file and time.time() - old.stat().st_mtime > KEEP_DAYS * 86400:
            old.unlink(missing_ok=True)


def cut(film: dict) -> None:
    """Once the voices gave the scenes their length: which clip is seen from when to when."""
    for i, sc in enumerate(film["scenes"]):
        if sc["kind"] != "clip":
            continue
        found, t, k = sc.pop("found"), 0.0, 0
        parts = max(1, round(sc["dur"] / LONGEST_CUT)) if len(found) > 1 or sc["dur"] > LONGEST_CUT * 1.6 else 1
        each = sc["dur"] / parts
        shown: dict[str, float] = {}
        sc["clips"] = []
        while k < parts:
            v = found[k % len(found)]
            start = shown.get(v["file"], 0.0)
            if not v["still"] and v["seconds"] and start + each > v["seconds"]:
                start = 0.0
            slow = min(1.0, v["seconds"] / (each + 0.5)) if v["seconds"] and v["seconds"] < each + 0.5 else 1.0          # a short clip runs slower instead of freezing
            sc["clips"].append({"file": v["file"], "still": v["still"], "from": round(t, 3), "dur": round(each, 3), "start": round(start, 2), "rate": round(max(0.4, slow), 3), "way": (i + k) % 4})
            shown[v["file"]] = start + each
            t += each
            k += 1
