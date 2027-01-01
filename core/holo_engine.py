"""Whatever the user wants on the Holo Masa: found, fetched, made or drawn.

    bring(said, english, how)  -> Thing        the first way that works, best first:
        ready     a model that is already here: FRIDAY's own drawings, or one that was brought before
        library   a real model people made and share freely: Sketchfab, Objaverse (Sketchfab's open copy), Poly Haven
        generate  a picture of it, then a 3D model of the picture (Hugging Face; a key only gives more time)
        parts     a language model draws it as separate, named parts: for what must be taken apart and understood
    change(ref, said), undo(ref)               a drawing on the table is changed in words, and put back
    another(n)                 -> Thing        the nth of the other models found for the last wish
    find_parts(path, title)    -> Thing        a model of one skin, divided into its real parts (core/holo_parts.py)
    open_file(path)            -> Thing        the user's own file: GLB, glTF, OBJ, STL, PLY, FBX, DAE, 3MF, BLEND, DXF, a picture
    shelf()                                    what was brought before; it stays on this computer and opens without the internet

A Thing is what web/holo/holo.js puts on the table. Everything here runs on worker threads and touches no window.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.swallowed import note as _swallowed

NAMESPACE = "hologram"
AGENT = {"User-Agent": "FRIDAY-Holo-Masa/1.0 (personal desktop assistant; 3D table)"}
SKETCHFAB, POLY, HF = "https://api.sketchfab.com/v3", "https://api.polyhaven.com", "https://huggingface.co/datasets/allenai/objaverse/resolve/main"
MOST_MB, KEEP, FACES = 160, 60, 1_200_000
WAYS = ("auto", "library", "generate", "parts", "pieces")
_lock = threading.Lock()
_drawings: dict[str, dict] = {}                                                 # ref of a drawing on the table → {"plan", "past": [earlier plans], "last": what was said}
_found: list[dict] = []                                                          # the models found for the last wish, best first


class Nothing(LookupError):
    """This way has nothing for the wish; the sentence is for the user."""


# ── places and settings ──────────────────────────────────────────────────────
def folder() -> Path:
    from core.holo_model import models_dir
    return models_dir()


def _setting(name: str) -> str:
    try:
        from memory.config_manager import get_plugin_setting
        return str(get_plugin_setting(NAMESPACE, name, "") or "").strip()
    except Exception as exc:
        _swallowed(exc)
        return ""


def save_sketchfab(key: str) -> None:
    from memory.config_manager import save_plugin_config
    save_plugin_config(NAMESPACE, {"sketchfab_token": key.strip()})


def _get(url: str, *, limit_mb: float = 8, seconds: float = 20, headers: dict | None = None, log=None, params=None) -> bytes:
    """A file from the internet, no larger than it may be and never half of one."""
    import requests
    with requests.get(url, params=params, headers={**AGENT, **(headers or {})}, timeout=(10, seconds), stream=True) as r:
        r.raise_for_status()
        size, got, at, end = int(r.headers.get("content-length") or 0), bytearray(), time.monotonic(), time.monotonic() + max(seconds, 420 if limit_mb > 20 else 0)
        for piece in r.iter_content(1 << 18):
            got += piece
            if len(got) > limit_mb * 1e6:
                raise ValueError("Dosya çok büyük.")
            if time.monotonic() > end:
                raise TimeoutError("İndirme çok uzun sürdü.")
            if log and time.monotonic() - at > .7:
                at = time.monotonic()
                log(f"Model iniyor… {len(got) / 1e6:.0f}{f' / {size / 1e6:.0f}' if size else ''} MB")
        if size and not r.headers.get("content-encoding") and len(got) != size:
            raise ValueError("Dosya yarım indi.")
        return bytes(got)


def _json(url: str, **params):
    return json.loads(_get(url, params=params or None))


# ── the shelf: everything that was brought ───────────────────────────────────
def _index() -> Path:
    return folder() / "shelf.json"


def _rows() -> list[dict]:
    try:
        rows = json.loads(_index().read_text(encoding="utf-8"))
        return [r for r in rows if isinstance(r, dict) and re.fullmatch(r"[\w.-]+", str(r.get("file", ""))) and (folder() / r["file"]).is_file()]
    except (OSError, ValueError):
        return []


def _write(rows: list[dict]) -> None:
    from core import statefile
    if not statefile.write(_index(), rows):
        raise OSError("Holo Masa rafı kaydedilemedi.")


def _keep(thing: dict, path: Path, asked: str = "") -> dict:
    """Remembers a model file; the oldest leave when there are too many."""
    from core import holo_shop
    key = path.stem
    with _lock:
        rows = [r for r in _rows() if r["file"] != path.name]
        rows.insert(0, {"key": key, "file": path.name, "title": thing["title"], "credit": thing.get("credit", ""), "info": thing.get("info", ""), "size_m": thing.get("size_m", 0), "asked": asked[:120], "at": int(time.time()),
                        **{k: thing[k] for k in ("bare", "names", "src", "space", "of") if thing.get(k)}})
        for r in rows[KEEP:]:
            for old in (folder() / r["file"], folder() / f"{r['key']}.thumb.jpg"):
                old.unlink(missing_ok=True)
            holo_shop.forget(r["key"])
            if r.get("src") and not any(k.get("src") == r["src"] for k in rows[:KEEP]):
                (folder() / r["src"]).unlink(missing_ok=True)
        _write(rows[:KEEP])
    return {**thing, "key": key, "thumb": True}


def _thing(path: Path, title: str, **more) -> dict:
    return {"kind": "glb" if path.suffix.lower() == ".glb" else path.suffix.lower().lstrip("."), "file": str(path), "title": title[:60], **more}


def shelf() -> list[dict]:
    return [{"key": r["key"], "title": r["title"], "thumb": str(folder() / f"{r['key']}.thumb.jpg") if (folder() / f"{r['key']}.thumb.jpg").is_file() else ""} for r in _rows()]


def from_shelf(key: str) -> dict:
    row = next((r for r in _rows() if r["key"] == key), None)
    if row is None:
        from core import holo_ready                         # one of FRIDAY's own drawings is known by its name
        own = next((k for k in holo_ready.READY if _own_ref(holo_ready.plan(k)["title"]) == key), None)
        if own:
            return ready(own)
        raise Nothing("Bu model artık rafta değil.")
    path = folder() / row["file"]
    more = {"key": key, "credit": row.get("credit", ""), "info": row.get("info", ""), "size_m": row.get("size_m", 0), **{k: row[k] for k in ("bare", "names", "src", "of") if row.get(k)}, "thumb": not (folder() / f"{key}.thumb.jpg").is_file()}
    if path.suffix == ".json":
        return _drawn(json.loads(path.read_text(encoding="utf-8")), **{k: v for k, v in more.items() if k in ("key", "credit", "thumb", "of")})
    return _thing(path, row["title"], **more)


def save_thumb(key: str, jpeg: bytes) -> None:
    if any(r["key"] == key for r in _rows()) and jpeg[:2] == b"\xff\xd8" and len(jpeg) < 400_000:
        (folder() / f"{key}.thumb.jpg").write_bytes(jpeg)


def _own_ref(title: str) -> str:
    return "hazir-" + hashlib.sha256(title.encode()).hexdigest()[:10]


def _drawn(plan: dict, **more) -> dict:
    from core.holo_blueprint import check
    plan = check(plan)
    ref = more.get("key") or _own_ref(plan["title"])
    if _drawings.get(ref, {}).get("plan") != plan:
        _drawings[ref] = {"plan": plan, "past": [], "last": ""}
    return {"kind": "plan", "plan": plan, "title": plan["title"], "info": plan["info"], "size_m": plan["size_m"], "turn": plan["turn"], "ref": ref, "undo": bool(_drawings[ref]["past"]), **more}


def ready(key: str) -> dict:
    from core import holo_ready
    return _drawn(holo_ready.plan(key))


# ── words ────────────────────────────────────────────────────────────────────
_SMALL = {"a", "an", "the", "of", "with", "and", "in", "on", "for", "3d", "model", "realistic", "real", "detailed", "high", "quality", "modern", "big", "old", "new", "one"}


def _tokens(text: str) -> list[str]:
    from core.turkish import fold
    out = []
    for w in re.findall(r"[a-z0-9]+", fold(text)):
        out.append(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def fits(wish: str, name: str, tags=()) -> float:
    """0…1: how much of the wish is in the model's name; the last word (what the thing is) must be there."""
    want = [t for t in _tokens(wish) if t not in _SMALL]
    if not want:
        return 0.0
    here, near = set(_tokens(name)), set(_tokens(" ".join(map(str, tags))))
    glued = "".join(_tokens(name))
    has = [1.0 if t in here or len(t) > 3 and t in glued else .7 if t in near else 0.0 for t in want]
    return sum(has) / len(has) if has[-1] else 0.0


def english(said: str) -> str:
    """The wish in a few English words: the libraries are in English."""
    if re.fullmatch(r"[\x00-\x7f]+", said) and len(said.split()) > 1 and re.search(r"\b(the|a|of|engine|car|house|human)\b", said, re.I):
        return said
    from core import gemini
    got = gemini.text(f"Translate this name of a physical thing into the 1-4 English words people use to name its 3D model. Only the words, no quotes, no 'model': {said!r}", tier=gemini.FAST)
    got = re.sub(r"[^\w\s-]", " ", (got or "").strip().splitlines()[0] if (got or "").strip() else "").strip()
    return got if got and len(got.split()) <= 7 else said


# ── the free libraries ───────────────────────────────────────────────────────
def _sketchfab_rows(wish: str) -> list[dict]:
    """Sketchfab's own search: free to ask; which of the found models can be fetched is decided afterwards."""
    data = _json(f"{SKETCHFAB}/search", type="models", q=wish, downloadable="true", count=24)
    rows = []
    for m in data.get("results") or []:
        uid = str(m.get("uid") or "")
        if not re.fullmatch(r"[0-9a-f]{32}", uid) or m.get("isAgeRestricted"):
            continue
        rows.append(_card(m, uid))
    return rows


def _card(m: dict, uid: str) -> dict:
    pics = sorted(((p.get("width") or 0, p.get("url") or "") for p in (m.get("thumbnails") or {}).get("images") or []), key=lambda p: abs(p[0] - 400))
    lic = m.get("license")
    lic = lic if isinstance(lic, str) else (lic or {}).get("label") or (lic or {}).get("slug") or ""
    kinds = m.get("archives") or {}
    faces = m.get("faceCount") or next((v.get("faceCount") for v in kinds.values() if isinstance(v, dict) and v.get("faceCount")), 0) or 0
    return {"from": "sketchfab", "id": uid, "title": str(m.get("name") or "Model")[:80], "by": str((m.get("user") or {}).get("displayName") or "")[:60], "license": str(lic)[:60], "likes": int(m.get("likeCount") or 0),
            "faces": int(faces), "img": next((u for _w, u in pics if u.startswith("https://media.sketchfab.com/")), ""), "tags": [t.get("name", "") for t in m.get("tags") or [] if isinstance(t, dict)]}


def _open_copy() -> Path:
    """Where each openly shared model stands in Objaverse: fetched once (20 MB), kept as a small database."""
    import sqlite3
    path = folder().parent / "objaverse.db"
    if path.is_file():
        return path
    rows = json.loads(gzip.decompress(_get(f"{HF}/object-paths.json.gz", limit_mb=60, seconds=60)))
    kinds = json.loads(gzip.decompress(_get(f"{HF}/lvis-annotations.json.gz", limit_mb=20, seconds=60)))
    part = path.with_suffix(".part")
    part.unlink(missing_ok=True)
    db = sqlite3.connect(part)
    try:
        db.execute("create table at(uid text primary key, path text) without rowid")
        db.executemany("insert or ignore into at values(?,?)", ((u, p) for u, p in rows.items() if re.fullmatch(r"glbs/[\w-]+/[0-9a-f]{32}\.glb", str(p))))
        db.execute("create table kind(name text, uid text)")
        db.executemany("insert into kind values(?,?)", ((k.replace("_", " ").lower(), u) for k, us in kinds.items() for u in us))
        db.execute("create index named on kind(name)")
        db.commit()
    finally:
        db.close()
    part.replace(path)
    return path


def _copies(uids: list[str]) -> dict[str, str]:
    import sqlite3
    db = sqlite3.connect(f"file:{_open_copy().as_posix()}?mode=ro", uri=True)
    try:
        return dict(db.execute(f"select uid, path from at where uid in ({','.join('?' * len(uids))})", uids)) if uids else {}
    finally:
        db.close()


def _kinds(wish: str) -> list[str]:
    """Models people sorted by hand into 1156 everyday kinds ("chair", "motorcycle"): the kind that is the wish itself."""
    import sqlite3
    want = " ".join(t for t in _tokens(wish) if t not in _SMALL)
    db = sqlite3.connect(f"file:{_open_copy().as_posix()}?mode=ro", uri=True)
    try:
        names = [n for (n,) in db.execute("select distinct name from kind")]
        name = next((n for n in names if want and " ".join(_tokens(re.sub(r"\(.*?\)", "", n))) == want), None)
        return [u for (u,) in db.execute("select uid from kind where name = ? order by uid limit 14", (name,))] if name else []
    finally:
        db.close()


def _poly_rows(wish: str) -> list[dict]:
    rows, known = [], None
    for r in (_json(f"{POLY}/search", q=wish.lower()[:100], t="models", limit=8).get("results") or []):
        slug = str(r.get("slug") or r.get("id") or "") if isinstance(r, dict) else str(r)
        if not re.fullmatch(r"[\w-]+", slug):
            continue
        known = known if known is not None else _json(f"{POLY}/assets", type="models")
        a = known.get(slug) or {}
        rows.append({"from": "poly", "id": slug, "title": str(a.get("name") or slug.replace("_", " "))[:80], "by": ", ".join((a.get("authors") or {}).keys())[:60], "license": "CC0", "likes": 400, "faces": int(a.get("polycount") or 0),
                     "img": f"https://cdn.polyhaven.com/asset_img/thumbs/{slug}.png?width=320&height=200", "tags": [*(a.get("tags") or []), *(a.get("categories") or [])]})
    return rows


def search(wish: str, log=print) -> list[dict]:
    """What the open libraries have for the wish, best first. Raises Nothing when it is nowhere, ConnectionError when none answered."""
    log("Açık 3D kütüphanelerinde arıyorum…")
    key, down, rows = _setting("sketchfab_token"), [], []

    def ask(name, fn):
        try:
            return fn()
        except Exception as exc:                          # one library being away must not hide the others
            _swallowed(exc)
            down.append(name)
            return []
    with ThreadPoolExecutor(3, thread_name_prefix="friday-holo-ara") as pool:
        a, b, c = pool.submit(ask, "Sketchfab", lambda: _sketchfab_rows(wish)), pool.submit(ask, "Poly Haven", lambda: _poly_rows(wish)), pool.submit(ask, "Objaverse", lambda: _kinds(wish))
        sk, poly, kinds = a.result(), b.result(), c.result()

        def look_up(uid):
            try:
                return {**_card(_json(f"{SKETCHFAB}/models/{uid}"), uid), "sorted": True}
            except Exception as exc:                      # taken off Sketchfab since; not offered
                _swallowed(exc)
                return None
        sk += [r for r in pool.map(look_up, kinds[:10]) if r and r["id"] not in {x["id"] for x in sk}]
    if len(down) == 3:
        raise ConnectionError("3D kütüphanelerine ulaşamadım; internet bağlantısını kontrol et.")
    try:
        where = _copies([r["id"] for r in sk]) if sk else {}
    except Exception as exc:
        _swallowed(exc)
        where = {}
    for r in sk:
        r["path"] = where.get(r["id"], "")
        if (r["path"] or key) and not (r["faces"] and r["faces"] > FACES):
            rows.append(r)
    rows += poly
    for r in rows:
        fit = max(fits(wish, r["title"], r["tags"]), .9 if r.get("sorted") else 0)
        rich = min(1.0, math.log10(max(r["faces"], 1) + 1) / 5.2)                 # a model of 300 triangles is a toy
        r["score"] = 0 if fit < .6 else fit * 3 + math.log10(r["likes"] + 1) * .55 + rich
    rows = sorted((r for r in rows if r["score"]), key=lambda r: -r["score"])[:8]
    if not rows:
        raise Nothing("Açık kütüphanelerde bunun iyi bir modeli yok." + ("" if key else " (Ücretsiz Sketchfab anahtarını eklersen çok daha fazlası açılır.)"))
    return _look(wish, rows, log)


def _look(wish: str, rows: list[dict], log) -> list[dict]:
    """The pictures of the best ones are looked at: is it really the thing, whole and well made? Without an answer the order stays."""
    import io

    def picture(r):
        try:
            r["pic"] = _get(r["img"], limit_mb=3, seconds=8) if r["img"] else b""
        except Exception as exc:
            _swallowed(exc)
            r["pic"] = b""
    with ThreadPoolExecutor(6, thread_name_prefix="friday-holo-resim") as pool:
        list(pool.map(picture, rows))
    seen = [r for r in rows if r["pic"]][:6]
    if len(seen) < 2:
        return rows
    log("Bulduklarıma bakıp en iyisini seçiyorum…")
    try:
        from PIL import Image

        from core import gemini
        got = gemini.as_json([f"These {len(seen)} pictures, in order, show 3D models found for the wish {wish!r}. Which show really that thing, whole, realistic and carefully made (not a toy, a sketch, a scene full of other things, a logo or a single small part)? "
                              'Answer only JSON: {"order": [picture numbers from best to worst, starting at 1, leaving out those that are not the thing]}', *[Image.open(io.BytesIO(r["pic"])).convert("RGB") for r in seen]],
                             tier=gemini.FAST, timeout_ms=25_000) or {}
        order = [int(n) - 1 for n in got.get("order", []) if str(n).isdigit() and 0 < int(n) <= len(seen)]
        best = [seen[i] for i in dict.fromkeys(order)]
        return best + [r for r in rows if r not in best] if best else rows
    except Exception as exc:
        _swallowed(exc)
        return rows


def fetch(row: dict, log=print, title: str = "", asked: str = "") -> dict:
    """One found model, on this computer and ready for the table."""
    from core import holo_glb
    out = folder() / f"{row['from']}-{row['id']}.glb"
    credit = " · ".join(x for x in (f"“{row['title']}”", row.get("by"), row.get("license"), "Sketchfab" if row["from"] == "sketchfab" else "Powered by Poly Haven") if x)
    if not out.is_file():
        log("Model iniyor…")
        with tempfile.TemporaryDirectory(prefix="friday-holo-") as tmp:
            tmp = Path(tmp)
            if row["from"] == "poly":
                got = _poly_file(row["id"], tmp)
            elif row.get("path"):
                got = tmp / "model.glb"
                got.write_bytes(_get(f"{HF}/{row['path']}", limit_mb=MOST_MB, seconds=60, log=log))
            else:
                got = _sketchfab_file(row["id"], tmp, log)
            holo_glb.settle(got, out)
    return _keep(_thing(out, title or row["title"], credit=credit), out, asked)


def _sketchfab_file(uid: str, tmp: Path, log) -> Path:
    from core import holo_glb
    links = json.loads(_get(f"{SKETCHFAB}/models/{uid}/download", headers={"Authorization": f"Token {_setting('sketchfab_token')}"}))
    one = links.get("glb") or {}
    if str(one.get("url", "")).startswith("https://"):
        path = tmp / "model.glb"
        path.write_bytes(_get(one["url"], limit_mb=MOST_MB, seconds=60, log=log))
        return path
    url = str((links.get("gltf") or {}).get("url") or "")
    if not url.startswith("https://"):
        raise ValueError("Sketchfab bu modelin dosyasını vermedi.")
    return holo_glb.unzip(_get(url, limit_mb=MOST_MB, seconds=60, log=log), tmp)


def _poly_file(slug: str, tmp: Path) -> Path:
    sizes = _json(f"{POLY}/files/{slug}").get("gltf") or {}
    one = (sizes.get("2k") or sizes.get("1k") or next(iter(sizes.values()), {})).get("gltf") or {}
    files = {f"{slug}.gltf": one, **(one.get("include") or {})}
    for name, f in files.items():
        to, url = (tmp / name).resolve(), str(f.get("url") or "")
        if not to.is_relative_to(tmp.resolve()) or not re.match(r"https://[\w-]+\.polyhaven\.(org|com)/", url):
            raise ValueError("Poly Haven beklenmeyen bir dosya adı verdi.")
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(_get(url, limit_mb=60, seconds=60))
    return tmp / f"{slug}.gltf"


# ── made on the spot ─────────────────────────────────────────────────────────
def _made(images, title: str, asked: str, log, engine: str = "", quality: str = "", src: str = "") -> dict:
    """Pictures → a model on the shelf. Its picture stays beside it, so that another engine can be tried with the same one."""
    import shutil

    from core import holo_engines, holo_glb, holo_model
    made, space = holo_model.build(images, log, engine, quality)
    out = folder() / f"yapay-{time.strftime('%Y%m%d-%H%M%S')}.glb"
    if made.suffix.lower() == ".glb":
        holo_glb.settle(made, out)
        made.unlink(missing_ok=True)
    else:
        out = made
    if not src and len(images) == 1:
        src = f"{out.stem}.kaynak{Path(images[0]).suffix.lower() or '.png'}"
        shutil.copyfile(images[0], folder() / src)
    credit = f"{holo_engines.named(space)} üretti; ölçüleri ve içi gerçek değildir"
    if space == holo_engines.MANY["space"]:
        credit += ". Bu motorun modeli ticari işte kullanılamaz"
    return _keep(_thing(out, title, credit=credit, src=src, space=space), out, asked)


def generate(said: str, wish: str, log=print, engine: str = "", quality: str = "") -> dict:
    """Words → a clean studio picture → a textured 3D model of it."""
    from core import holo_model, image_studio
    holo_model.spaces(engine)                               # an engine that may not be used is said before a picture is made
    log("Önce resmini hazırlıyorum…")
    picture, why = image_studio.make(f"A single {wish}, the whole object in view, centred, three-quarter view from slightly above, plain white background, soft even studio light, no shadow, no text, photorealistic, highly detailed", aspect="1:1", say=log)
    if picture is None:
        raise RuntimeError(f"Resmi hazırlayamadım: {why}")
    return _made([picture], said, said, log, engine, quality)


def photos(paths, title: str = "", log=print, engine: str = "", quality: str = "") -> dict:
    """The user's own photo, or two to six photos of the same thing from different sides."""
    paths = [Path(p) for p in list(paths)[:6]]
    if not paths or not all(p.is_file() for p in paths):
        raise ValueError("Fotoğrafı bulamadım.")
    return _made(paths, title or "Fotoğraftan model", "", log, engine, quality)


def again(key: str, engine: str = "", quality: str = "", log=print) -> dict:
    """The same picture given to another engine; the earlier model stays, so that the two can be compared."""
    from core import holo_engines, holo_model
    row = next((r for r in _rows() if r["key"] == key), {})
    picture = folder() / row.get("src", "") if row.get("src") else None
    if picture is None or not picture.is_file():
        raise Nothing("Bu model bir resimden üretilmedi; başka motorla denenemez.")
    if not engine and not quality:
        spaces = {r.get("space") for r in _rows() if r.get("src") == row["src"]}
        tried = {e["id"].split("_")[0] for e in holo_engines.MAKERS if e["space"] in spaces}                  # trellis2 and trellis2_ms are the same engine
        engine = next((e["id"] for e in holo_engines.MAKERS if e["id"].split("_")[0] not in tried and (not e["space"].startswith("tencent/") or holo_model.tencent_allowed())), "")
        if not engine:
            raise Nothing("Bütün motorları denedik. Motorlar listesinden birini seçip yeniden deneyebilirsin.")
    return _made([picture], row["title"], "", log, engine, quality, row["src"])


def dress(path: str, title: str, said: str, photo: bytes, key: str = "", log=print, quality: str = "") -> dict:
    """The model on the table with another surface: its photo is repainted as the user said, and the model is dressed after it."""
    import io

    from PIL import Image

    from core import holo_glb, holo_model, image_studio
    if not said.strip():
        raise ValueError("Nasıl görünsün? Örneğin: ceviz ağacı, kırmızı deri, paslı demir.")
    row = next((r for r in _rows() if r["key"] == key), {})
    seen = Image.open(io.BytesIO(photo)).convert("RGB")
    before = folder() / "giydirilecek.png"
    seen.crop((0, 0, seen.width // 2, seen.height // 2)).save(before)            # the first of the four sides
    log("Önce resminde deniyorum…")
    picture, why = image_studio.make(f"This is a photo of a 3D model: {title}. Repaint its surface as follows: {said.strip()[:400]}. Keep exactly the same object, shape, proportions, view and size in the frame. Plain white background, soft even light, no text, photorealistic materials.", edit_from=before, say=log)
    if picture is None:
        raise RuntimeError(f"Yeni görünüşün resmini hazırlayamadım: {why}")
    made = holo_model.dress(path, picture, log, quality)
    out = folder() / f"yuzey-{time.strftime('%Y%m%d-%H%M%S')}.glb"
    holo_glb.settle(made, out)
    made.unlink(missing_ok=True)
    credit = " · ".join(x for x in (row.get("credit"), "yüzeyini TRELLIS.2 yeniledi") if x)
    return {**_keep(_thing(out, title, credit=credit, size_m=row.get("size_m", 0)), out, f"{title} {said}"), "show": "real", "did": "Yüzeyi yenilendi; şekli aynı. Eski hali rafta duruyor."}


def craft(said: str, wish: str, log=print, picture: str = "", n: int = 8) -> dict:
    """A picture → a model made of whole, separate parts; the picture is made first when there is none."""
    from core import holo_parts, image_studio
    if not picture:
        log("Önce resmini hazırlıyorum…")
        made, why = image_studio.make(f"A single {wish or said}, the whole object in view, centred, three-quarter view from slightly above, its separate parts clearly visible, plain white background, soft even studio light, no text, photorealistic", aspect="1:1", say=log)
        if made is None:
            raise RuntimeError(f"Resmi hazırlayamadım: {why}")
        picture = str(made)
    title = said or "Resimdeki nesne"
    try:
        out, count, who = holo_parts.craft(picture, folder() / f"parcali-{time.strftime('%Y%m%d-%H%M%S')}.glb", n, log)
    except (RuntimeError, ValueError) as exc:                                   # its page is away: made whole, then taken apart here
        _swallowed(exc)
        log("PartCrafter kapalı; modeli bütün üretip parçalarına ben ayırıyorum…")
        whole = _made([picture], title, title, log)
        try:
            return find_parts(whole["file"], title, whole["key"], log, n)
        except (RuntimeError, ValueError) as no:
            _swallowed(no)
            return {**whole, "did": "Model hazır ama şeklinden ayrı parça çıkmadı; tek parça olarak masada."}
    return {**_keep(_thing(out, title, credit=f"{who} {count} parça halinde üretti; ölçüleri gerçek değildir", bare=True), out, title), "name_parts": True}


def find_parts(path: str, title: str, key: str = "", log=print, n: int = 0) -> dict:
    """The model on the table, divided into its real parts; the undivided one stays on the shelf."""
    from core import holo_parts
    row = next((r for r in _rows() if r["key"] == key), {})
    out, count, who = holo_parts.find(path, folder() / f"parcali-{time.strftime('%Y%m%d-%H%M%S')}.glb", log, n)
    credit = " · ".join(x for x in (row.get("credit"), f"parçalarını {who} buldu") if x)
    return {**_keep(_thing(out, title, credit=credit, size_m=row.get("size_m", 0)), out, f"{title} parçalı"), "name_parts": True, "did": f"{count} parça bulundu" + ("; şekline bakarak ayırdım." if who == "FRIDAY" else ".")}


def name_parts(key: str, title: str, picture: bytes, count: int, bare: bool = False) -> list[dict]:
    """What the parts are, by looking at them; kept with the model on the shelf."""
    import io

    from PIL import Image

    from core import holo_parts
    found = holo_parts.names(title, Image.open(io.BytesIO(picture)).convert("RGB"), count, bare)
    if found:
        with _lock:
            rows = _rows()
            for r in rows:
                if r["key"] == key:
                    r["names"] = {"count": count, "list": found}
                    _write(rows)
    return found


def draw(said: str, log=print, picture: str = "", of: dict | None = None) -> dict:
    """A drawing from words, or from a picture and words. of: the bigger thing this is a part of."""
    from core import holo_blueprint
    from core import statefile
    seen = None
    if picture:
        from PIL import Image, ImageOps
        try:
            seen = ImageOps.exif_transpose(Image.open(Path(picture))).convert("RGB")
            seen.thumbnail((1600, 1600))
        except OSError:
            raise ValueError("Bakacağım resmi açamadım.") from None
        said = said or "Resimdeki nesne"
    plan = holo_blueprint.compose(said, log, seen)
    if of:
        plan["title"] = of["part"]
    out = folder() / f"cizim-{time.strftime('%Y%m%d-%H%M%S')}.json"
    statefile.write(out, plan)
    return {**_keep(_drawn(plan, key=out.stem, credit=DRAWN, **({"of": of} if of else {})), out, "" if of else said), "look_again": said}


def inside(key: str, title: str, part: str, info: str = "", log=print) -> dict:
    """A part of the thing on the table, alone and opened to its smallest pieces; it can be opened further in the same way."""
    if not key:
        raise Nothing("Bu model rafta durmuyor; önce parça parça çizdir, sonra parçaların içini açarım.")
    if not part.strip():
        raise ValueError("Hangi parçanın içini açayım? Üstüne tıkla ya da adını söyle.")
    if re.fullmatch(r"(Parça|Bölüm) \d+", part.strip()):
        raise Nothing("Bu parçanın ne olduğu belli değil. Önce ‘parçaların adını bul’ de.")
    old = next((r for r in _rows() if (r.get("of") or {}).get("key") == key and r["of"].get("part") == part), None)
    if old:
        return {**from_shelf(old["key"]), "replace": True, "open": True}
    log(f"{part} en küçük parçalarına kadar açılıyor…")
    said = (f"{part}: a part of “{title}”. {info} Show ONLY this part, alone and enlarged, opened down to its smallest real pieces, as a repair technician lays them out: every layer, housing, screw, spring, contact, seal, wire, chip, bearing and connector that is really in it. "
            "15 to 40 pieces, each with its own name, what it does and what it is made of.")
    return {**draw(said, log, of={"key": key, "title": title, "part": part}), "replace": True, "open": True}


def outside(of: dict) -> dict:
    """Back to the thing this part belongs to."""
    if not of.get("key"):
        raise Nothing("Masadaki zaten bütün hali.")
    return {**from_shelf(str(of["key"])), "replace": True}


DRAWN = "FRIDAY parça parça çizdi; ölçüler yaklaşıktır"
STANDS = ("Masadaki hazır bir model; şekli sözle değişmez. Parçalarını gizleyebilir, çıkarabilir, kesebilirim. Yüzeyini yenileyebilirim (‘bunu ceviz ağacı yap’). İstersen aynısını parça parça çizerim, onu dilediğin gibi değiştirirsin.")


def _redrawn(ref: str, plan: dict, past: list[dict], last: str) -> dict:
    """The changed drawing takes the place of the old one; one of FRIDAY's own ready models is left as it was and a copy is changed."""
    from core import holo_guide, holo_shop, statefile
    key = ref if any(r["key"] == ref for r in _rows()) else f"cizim-{time.strftime('%Y%m%d-%H%M%S')}"
    out = folder() / f"{key}.json"
    if not statefile.write(out, plan):
        raise OSError("Değişiklik kaydedilemedi; masadaki eski hali duruyor.")
    _drawings[key] = {"plan": plan, "past": past[-30:], "last": last}
    row = next((r for r in _rows() if r["key"] == key), {})
    holo_guide.follow(ref, key)
    holo_shop.follow(ref, key)
    return {**_keep(_drawn(plan, key=key, credit=DRAWN, **({"of": row["of"]} if row.get("of") else {})), out, row.get("asked", "")), "replaces": ref}


def change(ref: str, said: str, picked: str = "", log=print) -> dict:
    """The drawing on the table, changed as the user said."""
    from core import holo_blueprint
    now = _drawings.get(ref)
    if now is None:
        raise Nothing(STANDS)
    if not said.strip():
        raise ValueError("Neyi değiştireyim?")
    plan, did, names = holo_blueprint.change(now["plan"], said.strip()[:600], picked, now["last"], log)
    return {**_redrawn(ref, plan, [*now["past"], now["plan"]], said), "did": did, "changed": names}


def undo(ref: str) -> dict:
    now = _drawings.get(ref)
    if now is None or not now["past"]:
        raise Nothing("Bu çizimde geri alınacak bir değişiklik yok.")
    return {**_redrawn(ref, now["past"][-1], now["past"][:-1], ""), "did": "Son değişiklik geri alındı.", "changed": []}


def adjust(ref: str, part: str, **how) -> dict:
    """A part set by hand: size, place, colour or material. The same undo as for a change in words."""
    from core import holo_blueprint
    now = _drawings.get(ref)
    if now is None:
        raise Nothing(STANDS)
    plan = holo_blueprint.adjusted(now["plan"], part, **how)
    return {**_redrawn(ref, plan, [*now["past"], now["plan"]], now["last"]), "did": "", "changed": [part], "keep": True}


def save(data: bytes, title: str, kind: str, path: str = "") -> Path:
    """What stands on the table as a file for other programs; never over an older one."""
    from core import image_studio
    if path:
        out = Path(path)
    else:
        name = re.sub(r"[^\w -]", "", title).strip()[:50] or "Model"
        out = image_studio.out_dir() / f"{name}.{kind}"
        n = 2
        while out.exists():
            out, n = out.with_name(f"{name} {n}.{kind}"), n + 1
    part = out.with_name(out.name + ".part")
    part.write_bytes(data)
    part.replace(out)
    return out


def to_blender(path: Path) -> None:
    """Opens the saved model in the user's Blender."""
    import subprocess

    from plugins import blender_studio
    code = ("import bpy\nfor o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)\n" f"bpy.ops.import_scene.gltf(filepath={json.dumps(str(path))})\n")
    subprocess.Popen([blender_studio.executable(), "--disable-autoexec", "--python-expr", code], env=blender_studio.blender_env())


def look_again(ref: str, said: str, png: bytes, loose=()) -> dict | None:
    """FRIDAY looks at what it has just drawn, from four sides, and mends what is wrong. None: it stays."""
    import io

    from PIL import Image

    from core import holo_blueprint
    now = _drawings.get(ref)
    better = holo_blueprint.improve(now["plan"], said, Image.open(io.BytesIO(png)).convert("RGB"), loose) if now else None
    return _redrawn(ref, better, now["past"], "") if better else None


# ── the wish ─────────────────────────────────────────────────────────────────
_INSIDE = re.compile(r"\b(parcalar\w*|parca parca|ic yapi\w*|icini|ici|icindeki\w*|mekanizma\w*|kesiti|anatomi\w*|nasil calis\w*|patlatilmis|exploded|inside|cutaway|anatomy|mechanism|internal\w*)\b")


def bring(said: str, wish: str = "", how: str = "auto", log=print, engine: str = "", quality: str = "") -> dict:
    """The thing on the table, by the first way that works. The reasons of the others are told when none does."""
    from core import holo_ready
    from core.turkish import fold
    said = re.sub(r"\s+", " ", said).strip()[:300]
    if not said:
        raise ValueError("Ne getireyim? Bir ad söyle.")
    how = "generate" if engine or quality else how if how in WAYS else "auto"    # an engine is only named for a new model
    _found.clear()
    if how == "auto":
        key = holo_ready.match(said) or wish and holo_ready.match(wish)
        if key:
            return ready(key)
        old = next((r for r in _rows() if not r.get("of") and fold(said) in (fold(r.get("asked", "")), fold(r["title"]))), None)
        if old:
            return from_shelf(old["key"])
    want = "library generate parts".split() if how == "auto" else [how]
    if how == "auto" and _INSIDE.search(fold(f"{said} {wish}")):
        want = ["parts", "library", "generate"]
    said_why, wish = [], wish.strip() or (english(said) if want != ["parts"] else "")
    for way in want:
        try:
            if way == "library":
                return _from_library(said, wish, log)
            if way == "pieces":
                return craft(said, wish, log)
            if way == "generate":
                return generate(said, wish, log, engine, quality)
            return draw(f"{said} ({wish})" if wish and wish != said else said, log)
        except Exception as exc:
            _swallowed(exc)
            why = str(exc).strip().splitlines()[0][:220] if str(exc).strip() else type(exc).__name__
            said_why.append(why)
            log(why)
    raise RuntimeError(f"“{said}” için model çıkaramadım. " + " ".join(dict.fromkeys(said_why)))


def _from_library(said: str, wish: str, log) -> dict:
    rows = search(wish, log)
    last: Exception | None = None
    for i, row in enumerate(rows[:4]):
        try:
            thing = fetch(row, log, title=said[:1].upper() + said[1:], asked=said)
            _found[:] = rows
            return {**thing, "others": others(i)}
        except Exception as exc:                          # this one cannot be fetched or opened: the next one
            _swallowed(exc)
            last = exc
    raise RuntimeError(f"Bulduğum modeller inmedi: {last}")


def others(chosen: int) -> list[dict]:
    import base64
    out = []
    for i, r in enumerate(_found or []):
        pic = r.get("pic") or b""
        mime = "png" if pic[:4] == b"\x89PNG" else "webp" if pic[8:12] == b"WEBP" else "jpeg"
        out.append({"title": r["title"], "by": r.get("by", ""), "on": i == chosen, "img": f"data:image/{mime};base64,{base64.b64encode(pic).decode()}" if pic else ""})
    return out[:6]


def another(n: int | None = None, now: int = 0, log=print) -> dict:
    """The nth model found for the last wish, or the one after the one that is shown."""
    if len(_found) < 2:
        raise Nothing("Elimde bunun başka bir modeli yok. Başka bir adla istersen yeniden ararım.")
    n = (now + 1) % min(6, len(_found)) if n is None else n
    if not 0 <= n < len(_found):
        raise Nothing(f"Bulduğum {len(_found)} model var.")
    return {**fetch(_found[n], log), "others": others(n), "n": n}


# ── the user's own files ─────────────────────────────────────────────────────
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MODELS = {".glb", ".gltf", ".obj", ".stl", ".ply", ".fbx", ".dae", ".3mf"}
OPENS = MODELS | PICTURES | {".blend", ".dxf"}


def open_file(path, log=print) -> dict:
    path = Path(str(path).strip().strip('"')).expanduser()
    kind = path.suffix.lower()
    if not path.is_file():
        raise ValueError(f"Bu dosyayı bulamadım: {path.name or path}")
    if kind not in OPENS:
        hint = {".dwg": " AutoCAD'de DXF olarak kaydedersen açarım.", ".skp": " SketchUp'ta GLB ya da OBJ olarak dışa aktarırsan açarım.", ".ifc": " Önce GLB ya da OBJ olarak dışa aktarılmalı.", ".rvt": " Revit'te DXF, OBJ ya da GLB olarak dışa aktarırsan açarım."}.get(kind, "")
        raise ValueError(f"{kind or 'Bu tür'} dosyasını masaya koyamıyorum.{hint}")
    if path.stat().st_size > MOST_MB * 2e6:
        raise ValueError("Dosya masa için çok büyük (320 MB'tan fazla).")
    name = path.stem.replace("_", " ")
    if kind in PICTURES:
        return _thing(path, name, kind="image", picture=str(path))
    if kind == ".dxf":
        return drawing(path)
    if kind == ".blend":
        return _blend(path, name, log)
    from core import holo_glb
    if kind in (".glb", ".gltf"):
        out = folder() / f"dosya-{_mark(path)}.glb"
        holo_glb.settle(path, out)
        return _keep(_thing(out, name, credit="Senin dosyan"), out, name)
    thing = _thing(path, name, credit="Senin dosyan")
    if kind == ".obj":
        side = next((p for p in (path.with_suffix(".mtl"), path.with_suffix(".MTL")) if p.is_file() and p.stat().st_size < 4e6), None)
        if side:
            thing["mtl"] = side.read_text(encoding="utf-8", errors="replace")
    return thing


def _mark(path: Path) -> str:
    return hashlib.sha256(f"{path.resolve()}|{path.stat().st_mtime_ns}".encode()).hexdigest()[:16]


def _blend(path: Path, name: str, log) -> dict:
    from core import holo_glb
    from plugins import blender_studio
    log("Blender sahneyi hazırlıyor…")
    with tempfile.TemporaryDirectory(prefix="friday-holo-") as tmp:
        blender_studio.invoke(blender_studio.executable(), path, Path(tmp), "glb")
        out = holo_glb.settle(Path(tmp) / "scene.glb", folder() / f"blender-{_mark(path)}.glb")
    return _keep(_thing(out, name, credit="Blender projen"), out, name)


def blender(log=print) -> dict:
    """The project FRIDAY built last in Blender."""
    from plugins import blender_studio
    try:
        path = blender_studio.project_path(None)
    except Exception as exc:
        raise Nothing(f"Masaya koyacak bir Blender projesi yok: {exc}") from None
    return _blend(Path(path), "Blender projesi", log)


def drawing(path: Path) -> dict:
    """A plan lies on the table in its own layers, in metres."""
    from core import dxf_read
    d = dxf_read.load(path)
    metres, _unit, _sure = dxf_read.guess(d)
    layers: dict[str, list[float]] = {}
    for s in d.shapes:
        if d.layers.get(s.layer, True) is False or s.kind in ("text", "marktext") or len(s.points) < 2:
            continue
        pts, line = list(s.points) + ([s.points[0]] if s.closed else []), layers.setdefault(s.layer, [])
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            line += (x1, y1, x2, y2)
    layers = {k: v for k, v in layers.items() if v}
    if not layers:
        raise ValueError("Bu çizimde gösterilecek çizgi yok.")
    xs, ys = [x for v in layers.values() for x in v[::2]], [y for v in layers.values() for y in v[1::2]]
    cx, cy, colours = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, ("#ffd9a0", "#8fd8ff", "#b9f2c4", "#ff9f8a", "#d9c4ff", "#f3ef9a", "#ffffff")
    rows = sorted(layers.items(), key=lambda kv: -len(kv[1]))[:40]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    return {"kind": "lines", "title": path.stem.replace("_", " ")[:60], "credit": "Senin çizimin", "info": f"{len(rows)} katman", "size_m": span * metres,
            "lines": [{"name": k[:48], "color": colours[i % len(colours)], "points": [round(v - (cx if j % 2 == 0 else cy), 5) for j, v in enumerate(pts)]} for i, (k, pts) in enumerate(rows)]}


def health() -> tuple[str, str]:
    """('ok'|'warn', detail) for the system audit: which libraries answer now. Fetches no model."""
    down, up = [], []
    for name, ask in (("Sketchfab", lambda: _json(f"{SKETCHFAB}/search", type="models", q="chair", downloadable="true", count=1)["results"]),
                      ("Poly Haven", lambda: _json(f"{POLY}/search", q="chair", t="models", limit=1)["results"]),
                      ("Objaverse", lambda: _get(f"{HF}/lvis-annotations.json.gz", limit_mb=20, seconds=20)[:2] == b"\x1f\x8b")):
        try:
            (up if ask() else down).append(name)
        except Exception as exc:
            _swallowed(exc)
            down.append(name)
    keys = "Sketchfab anahtarı kayıtlı" if _setting("sketchfab_token") else "Sketchfab anahtarı yok (isteğe bağlı; ekleyince çok daha fazla model açılır)"
    return ("ok" if up and not down else "warn"), (f"Ulaşılan: {', '.join(up) or 'yok'}" + (f" · Şu an ulaşılamayan: {', '.join(down)}" if down else "") + f" · {keys}")
