"""What the phone's own screens ask of this computer: the coding agent, the YouTube studio, files (web/panels.js, web/attach.js).

`handle(op, args)` → {"ok": True, "got": …} or {"ok": False, "why": "…"}; with a file to go: "path" and "mime". The same questions come over
the direct line (core/phone_line.py) and, where there is none, slowly through the shared memory (core/sync_hub.py, kind 'panel').
Nothing here is a second coding agent or a second studio: these are the very conversations and films of the screens in FRIDAY's window.
A button pressed on the phone is the owner's yes, as it is in the window.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import threading
import time
from pathlib import Path

from core.swallowed import note as _swallowed

PICTURE_MOST = 700_000                                # through the shared memory; bigger things need the direct line
FILE_MOST = 200 * 1024 * 1024
SHOWN = 60                                            # items of a conversation
_coming: dict = {}                                    # files on their way from the phone
_mu = threading.Lock()


class Refused(RuntimeError):
    """Said to the owner as it is."""


def handle(op: str, args: dict, own: bool = False) -> dict:
    fn = _OPS.get(op)
    if fn is None or not isinstance(args, dict):
        return {"ok": False, "why": "Bilgisayardaki FRIDAY bunu bilmiyor; güncellenmesi gerekebilir."}
    if own:
        from core import full_authority
        full_authority.phone_said()
    try:
        got = fn(args)
    except Refused as exc:
        return {"ok": False, "why": str(exc)}
    except Exception as exc:                          # noqa: BLE001 - the phone must hear something
        print(f"[Telefon] {op}: {type(exc).__name__}: {exc}")
        return {"ok": False, "why": f"Bilgisayarda olmadı ({type(exc).__name__}): {str(exc)[:160]}"}
    if isinstance(got, _File):
        return {"ok": True, "got": {"name": got.path.name}, "path": got.path, "mime": got.mime}
    return {"ok": True, "got": got}


class _File:
    def __init__(self, path: Path, mime: str):
        if not path.is_file():
            raise Refused("Dosya artık yerinde değil.")
        self.path, self.mime = path, mime


def _t(a: dict, key: str, most: int = 8000) -> str:
    return str(a.get(key) or "").strip()[:most]


def _plain(said) -> str:
    """A tool's answer without the notes meant for the model."""
    return re.sub(r"^(?:\[[A-Z_]+\]\s*|SORU:\s*)+", "", str(said or "")).strip()


# ── Kod Ajanı ────────────────────────────────────────────────────────────────
def _session(a: dict):
    from code_chat import engine, hub
    sid = _t(a, "id", 40)
    s = hub.get(sid)
    if s is None:
        row = next((r for r in engine.sessions() if r["id"] == sid), None)
        if row is None:
            raise Refused("Bu sohbet artık yok.")
        s = hub.open_path(row["path"])
    return s


def _code_list(_a):
    from code_chat import engine, hub
    live = {s.id: s for s in hub.busy()}
    rows = [{"id": r["id"], "title": r["title"], "folder": Path(r["folder"]).name, "at": r["updated"], "busy": r["id"] in live,
             "asks": bool(r["id"] in live and live[r["id"]]._ask)} for r in engine.sessions()[:30]]
    known = {r["id"] for r in rows}
    fresh = [{"id": s.id, "title": s.title or "Yeni iş", "folder": s.folder.name, "at": s.updated, "busy": True, "asks": bool(s._ask)} for s in live.values() if s.id not in known]
    return {"rows": fresh + rows}


def _row(i: dict) -> dict:
    out = {"id": i["id"], "kind": i["kind"], "at": i.get("at", 0)}
    for k, most in (("text", 6000), ("tool", 40), ("target", 300), ("status", 12), ("output", 700), ("path", 300), ("note", 1200), ("shot", 60), ("why", 400)):
        if i.get(k):
            out[k] = str(i[k])[:most]
    for k in ("past", "stopped", "undone", "unproven", "live"):
        if i.get(k):
            out[k] = True
    if i["kind"] == "choice":
        out["options"] = list(i.get("options") or [])
    if i["kind"] == "design":
        out["problems"] = [str(p)[:200] for p in (i.get("problems") or [])[:5]]
    if i["kind"] == "files":
        out["given"] = [{"path": f["path"], "size": f.get("size", 0)} for f in i.get("given") or [] if not f.get("folder")]
    if i["kind"] == "end":
        out["files"] = [{"path": f["path"], "add": f.get("add", 0), "del": f.get("del", 0)} for f in (i.get("files") or [])[:30]]
        out["secs"] = round(i.get("secs") or 0)
    if i["kind"] == "plan":
        out["steps"] = [s if isinstance(s, str) else {k: str(v)[:200] for k, v in s.items()} for s in (i.get("steps") or [])[:20]] if isinstance(i.get("steps"), list) else []
    return out


def _code_open(a):
    s = _session(a)
    with s._lock:
        items = [_row(i) for i in s.items[-SHOWN:]]
        got = {"id": s.id, "title": s.title or s.folder.name, "folder": s.folder.name, "busy": s.busy, "asks": s._ask["id"] if s._ask else "", "items": items}
    mark = format(hash(json.dumps(got, ensure_ascii=False, sort_keys=True, default=str)) & 0xFFFFFFFFFFFF, "x")
    return {"mark": mark, "same": True} if a.get("mark") == mark else {**got, "mark": mark}


def _code_send(a):
    from actions import dev_agent as da
    text = _t(a, "text", 20_000)
    if not text:
        raise Refused("Ne yapmasını istediğini yaz.")
    if a.get("id"):
        s = _session(a)
        if s.busy:                                    # read at its next step, as in the window
            s.send(text)
            return {"id": s.id}
        folder, kind = s.folder, "improve"
        if not folder.is_dir():
            raise Refused("Bu sohbetin klasörü artık yok.")
    else:
        if da.busy():
            raise Refused(f"Kod Ajanı şu an '{da.busy()}' üzerinde çalışıyor. Bitince söyle ya da durdur.")
        folder, kind = da._new_folder(_t(a, "name", 60), text), "build"
    said = da.start(folder, text, kind)
    if not said.startswith("[STARTED]"):
        raise Refused(_plain(said))
    return {"id": da.snapshot()["session"]}


def _code_stop(a):
    _session(a).stop()
    return {}


def _code_answer(a):
    choice = _t(a, "choice", 10)
    if choice not in ("yes", "always", "no"):
        raise Refused("Evet ya da hayır.")
    _session(a).answer(_t(a, "item", 40), choice)
    return {}


def _code_verdict(a):
    from code_chat import studio
    return _code_send({"id": a.get("id"), "text": studio.LIKED if a.get("yes") is True else studio.AGAIN})


def _code_shot(a):
    s, shot = _session(a), _t(a, "shot", 60)
    if shot not in s.files:
        raise Refused("Bu resim artık yok.")
    return _File(s.picture_path(shot), "image/jpeg")


def _inside(s, rel: str) -> Path:
    from code_chat import studio
    p = (s.folder / rel).resolve()
    if not rel or s.folder not in p.parents or studio._secret(p.relative_to(s.folder).as_posix()):
        raise Refused("Bu dosya projenin içinde değil.")
    if not p.is_file():
        raise Refused(f"{rel} artık yok.")
    return p


def _code_file(a):
    import mimetypes
    p = _inside(_session(a), _t(a, "path", 400))
    return _File(p, mimetypes.guess_type(p.name)[0] or "application/octet-stream")


_REF = re.compile(r"""(<(?:link|script|img|source|audio|video)\b[^>]*?\b(?:href|src)\s*=\s*)(["'])([^"'#?]+)(?:[?#][^"']*)?\2""", re.I)
_CSS_REF = re.compile(r"""url\(\s*(["']?)([^"')#?]+)(?:[?#][^"')]*)?\1\s*\)""", re.I)
PAGE_MOST = 12_000_000


def _code_page(a):
    """The page the agent made, with its own styles, scripts and pictures inside it, so that the phone can show it alive (web/onizleme.html)."""
    return _alive(_session(a), _t(a, "path", 400))


def _alive(s, path: str):
    """`s`: anything with a .folder."""
    import mimetypes
    page = _inside(s, path)
    if page.suffix.lower() not in (".html", ".htm"):
        raise Refused("Bu tasarım canlı gösterilemiyor; resmi aşağıda.")
    size = [0]

    def data(p: Path, raw: bytes | None = None) -> str:
        raw = p.read_bytes() if raw is None else raw
        size[0] += len(raw)
        if size[0] > PAGE_MOST:
            raise Refused("Sayfa telefonda canlı açılamayacak kadar büyük; resmi aşağıda.")
        return f"data:{mimetypes.guess_type(p.name)[0] or 'application/octet-stream'};base64,{base64.b64encode(raw).decode()}"

    def near(base: Path, ref: str) -> Path | None:
        if re.match(r"[a-z][a-z0-9+.-]*:|//", ref, re.I):
            return None
        try:
            return _inside(s, ((s.folder if ref.startswith("/") else base.parent) / ref.lstrip("/")).resolve().relative_to(s.folder).as_posix())
        except (Refused, ValueError):
            return None

    def style(p: Path) -> bytes:
        def put(m):
            q = near(p, m[2])
            return f'url("{data(q)}")' if q else m[0]
        return _CSS_REF.sub(put, p.read_text(encoding="utf-8", errors="replace")).encode("utf-8")

    def put(m):
        q = near(page, m[3])
        return f"{m[1]}{m[2]}{data(q, style(q) if q.suffix.lower() == '.css' else None)}{m[2]}" if q else m[0]
    html = _REF.sub(put, page.read_text(encoding="utf-8", errors="replace"))
    with _mu:
        out = _room() / "sayfa.html"
        out.write_text(html, encoding="utf-8")
    return _File(out, "text/html")


def _room() -> Path:
    from core.identity import data_home
    d = data_home() / "telefon"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ── YouTube ──────────────────────────────────────────────────────────────────
def _yt():
    from plugins import youtube_studio
    return youtube_studio


def _films() -> list[dict]:
    ys = _yt()
    return [{"key": f["folder"], "title": f["title"], "at": f["at"], "id": f["id"], "privacy": f["privacy"], "views": f["views"], "tall": f["tall"], "kids": f["kids"]}
            for f in reversed(ys._book()["films"][-40:])]


def _yt_state(a):
    from core import youtube_channel as yc
    ys = _yt()
    now = ys.progress()
    names = dict(ys.STEPS)
    got = {"state": now["state"], "topic": now["topic"][:160], "note": _plain(now["note"])[:900], "stage": now["stage"][:160], "secs": int(time.time() - now["at"]) if now["at"] else 0,
           "steps": [{"name": names.get(s["key"], s["key"]), "state": s["state"]} for s in now["steps"]], "folder": now["folder"],
           "channel": yc.channel_name() if yc.connected() else "", "waiting": ys.waiting(), "films": _films()}
    if a.get("first"):
        from core import youtube_film as yf
        got["formats"] = [[k, f["name"]] for k, f in yf.FORMATS.items()]
        got["privacies"] = [[k, v] for k, v in yc.PRIVACY.items()]
    return got


def _film(a) -> dict:
    key = _t(a, "key", 600)
    film = next((f for f in _yt()._book()["films"] if f["folder"] == key), None)
    if film is None:
        raise Refused("Bu video listede yok.")
    return film


def _yt_film(a):
    f = _film(a)
    try:
        scenes = json.loads((Path(f["folder"]) / "film.json").read_text("utf-8"))["scenes"]
        lines = [(f"{x['name']}: " if x.get("name") else "") + x["text"] for s in scenes for x in s["lines"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _swallowed(exc)
        lines = []
    video = Path(f["folder"]) / "video.mp4"
    return {"key": f["folder"], "title": f["title"], "id": f["id"], "tall": f["tall"], "kids": f["kids"], "privacy": f["privacy"], "about": f["description"][:3000],
            "script": "\n".join(lines)[:12_000], "size": video.stat().st_size if video.is_file() else 0, "cover": (Path(f["folder"]) / "kapak.jpg").is_file()}


def _yt_make(a):
    if not _t(a, "topic") and not _t(a, "text"):
        raise Refused("Önce konuyu yaz.")
    if not isinstance(a.get("kids"), bool):
        raise Refused("Çocuklar için mi, herkes için mi? YouTube bunu kanal sahibinden ister.")
    wish = {"action": "create", "topic": _t(a, "topic", 600), "text": _t(a, "text", 6000), "format": _t(a, "format", 30), "shorts": a.get("shorts") is True, "kids": a["kids"]}
    return {"said": _plain(_yt().run(wish))[:900]}


def _yt_change(a):
    if not _t(a, "text"):
        raise Refused("Neyi değiştireyim?")
    return {"said": _plain(_yt().run({"action": "change", "text": _t(a, "text", 2000), "folder": _film(a)["folder"]}))[:900]}


def _yt_upload(a):
    if a.get("privacy") not in ("public", "unlisted", "private"):
        raise Refused("Kimler görsün, onu seç.")
    return {"said": _yt().send(_film(a)["folder"], a["privacy"])}


def _yt_ask(action):
    return lambda _a: {"said": _plain(_yt().run({"action": action}))[:6000]}


# ── a file from the phone ────────────────────────────────────────────────────
def _file_put(a):
    """Piece n of `of`. The last one gives the place where the whole file now is."""
    from core import sync_hub
    fid, n, of = _t(a, "id", 60), a.get("n"), a.get("of")
    if not fid or not isinstance(n, int) or not isinstance(of, int) or not 0 <= n < of <= 8000:
        raise Refused("Dosya eksik geldi.")
    try:
        data = base64.b64decode(a.get("data") or "", validate=True)
    except (binascii.Error, ValueError):
        raise Refused("Dosya bozuk geldi; yeniden gönder.") from None
    with _mu:
        for old in [k for k, r in _coming.items() if time.monotonic() - r["at"] > 900]:
            _coming.pop(old)["tmp"].unlink(missing_ok=True)
        row = _coming.get(fid)
        if row is None:
            if n:
                raise Refused("Dosyanın başı gelmedi; yeniden gönder.")
            row = _coming[fid] = {"tmp": _room() / f"gelen-{len(_coming)}-{int(time.time() * 1000)}.tmp", "next": 0, "size": 0, "at": 0.0}
            row["tmp"].write_bytes(b"")
        if n < row["next"]:
            return {"next": row["next"]}              # sent twice because the answer was lost
        if n > row["next"]:
            raise Refused("Dosyanın bir parçası gelmedi; yeniden gönder.")
        row["size"] += len(data)
        if row["size"] > FILE_MOST:
            _coming.pop(fid)["tmp"].unlink(missing_ok=True)
            raise Refused("Dosya 200 MB'tan büyük.")
        with open(row["tmp"], "ab") as f:
            f.write(data)
        row["next"], row["at"] = n + 1, time.monotonic()
        if n + 1 < of:
            return {"next": n + 1}
        _coming.pop(fid)
    if a.get("photo") is True:                        # for a job (core/phone_jobs.py), not for the owner's folder
        return {"token": _photo(row["tmp"])}
    name = sync_hub._safe_name(_t(a, "name", 200), "dosya")
    to = sync_hub._received_dir() / name
    count = 2
    while to.exists():
        to = to.with_name(f"{Path(name).stem} ({count}){Path(name).suffix}")
        count += 1
    import shutil
    shutil.move(str(row["tmp"]), to)
    if to.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        sync_hub._show("image", str(to), f"Telefondan: {to.name}")
    return {"path": str(to), "folder": to.parent.name, "name": to.name}


PHOTO_DAYS = 2


def _photo(tmp: Path) -> str:
    """The picture upright, as a JPEG, under a name of its own."""
    import uuid

    from core import pictures
    room = _room() / "foto"
    room.mkdir(exist_ok=True)
    for old in room.glob("*.jpg"):
        if time.time() - old.stat().st_mtime > PHOTO_DAYS * 86400:
            old.unlink(missing_ok=True)
    try:
        im = pictures.flat(pictures.load(tmp)).convert("RGB")
    except (OSError, ValueError):
        raise Refused("Fotoğraf açılamadı.") from None
    finally:
        tmp.unlink(missing_ok=True)
    im.thumbnail((2400, 2400))
    token = uuid.uuid4().hex
    im.save(room / f"{token}.jpg", "JPEG", quality=88)
    return token


# ── work in the background ───────────────────────────────────────────────────
def _job_start(a):
    from core import phone_jobs
    photos = []
    for token in (a.get("photos") or [])[:16]:
        p = _room() / "foto" / f"{token}.jpg"
        if not re.fullmatch(r"[0-9a-f]{32}", str(token)) or not p.is_file():
            raise Refused("Fotoğraflardan biri gelmedi; yeniden gönder.")
        photos.append(p)
    for n, data in enumerate((a.get("inline") or [])[:4]):       # left here while this computer was off: the picture came with the words
        tmp = _room() / f"bekleyen-{n}-{int(time.time() * 1000)}.tmp"
        try:
            tmp.write_bytes(base64.b64decode(str(data), validate=True))
        except (binascii.Error, ValueError):
            raise Refused("Fotoğraf bozuk geldi; yeniden gönder.") from None
        photos.append(_room() / "foto" / f"{_photo(tmp)}.jpg")
    options = a.get("options") if isinstance(a.get("options"), dict) else {}
    try:
        return phone_jobs.start(_t(a, "kind", 20), _t(a, "text", 4000), to=_t(a, "to", 80), photos=photos, options=options, after=_t(a, "after", 40), tag=_t(a, "tag", 40))
    except phone_jobs.CannotDo as exc:
        raise Refused(str(exc)) from None


def _job_pic(a):
    from core import phone_jobs
    n = a.get("n") if isinstance(a.get("n"), int) else 0
    try:
        data = phone_jobs.picture(_t(a, "id", 40), n)
    except phone_jobs.CannotDo as exc:
        raise Refused(str(exc)) from None
    out = _room() / f"is-{re.sub(r'[^0-9a-f]', '', _t(a, 'id', 40))}-{n}.jpg"
    out.write_bytes(data)
    return _File(out, "image/jpeg")


def _job(a) -> dict:
    from core import phone_jobs
    try:
        return phone_jobs.get(_t(a, "id", 40))
    except phone_jobs.CannotDo as exc:
        raise Refused(str(exc)) from None


def _job_file(a):
    import mimetypes
    path = next((Path(p) for p in _job(a).get("files") or [] if Path(p).name == a.get("name")), None)
    if path is None:
        raise Refused("Bu dosya bu işin değil.")
    return _File(path, mimetypes.guess_type(path.name)[0] or "application/octet-stream")


def _job_page(a):
    from types import SimpleNamespace
    j = _job(a)
    if j["kind"] not in ("site", "game") or not j.get("dir"):
        raise Refused("Bunun açılacak bir sayfası yok.")
    return _alive(SimpleNamespace(folder=Path(j["dir"]).resolve()), "index.html")


def _job_show(a):
    from core import phone_jobs
    _job(a)
    phone_jobs.show_here(_t(a, "id", 40))
    return {}


def _job_list(_a):
    from core import phone_jobs
    return {"rows": phone_jobs.listing()}


# ── the phone as this computer's camera ──────────────────────────────────────
def _eye(a):
    from core import phone_camera, sync_hub
    if a.get("on") is True:
        phone_camera.start()
        # the window opens its live view once the first picture is there; before that there is no camera to open
        threading.Thread(target=_eye_show, daemon=True, name="phone-eye").start()
    else:
        phone_camera.stop()
        sync_hub._show("camera", "", "")
    return {}


def _eye_show():
    from core import phone_camera, sync_hub
    for _ in range(50):
        time.sleep(0.1)
        if phone_camera.latest():
            sync_hub._show("camera", "phone", "Telefon kamerası")
            return


def _tv_do(a):
    """A key of the phone's projector remote: pressed from here, over the home network."""
    from core import adb_control
    ok, said = adb_control.order(_t(a, "kind", 20), _t(a, "arg", 1000))
    if not ok:
        raise Refused(said or "Projeksiyona ulaşılamadı.")
    return {"said": said}


def _home_do(a):
    """An order of the phone's for a television, a projector or the modem of the house; setting one up takes too long for the line."""
    from core import hold
    from plugins import home_devices
    if hold.on():
        raise Refused("Acil dur açık; önce onu kaldır.")
    if _t(a, "action", 20) in ("", "add", "scan"):
        raise Refused("Kurulum bu hattan yapılmaz.")
    return {"said": home_devices.run({k: a[k] for k in ("action", "device", "value", "key", "times") if isinstance(a.get(k), (str, int))})}


def _here(a):
    """The phone says whether it is the one being talked to, so that only one device answers aloud."""
    from core import sync_hub
    sync_hub._presence_seen(a)
    return {}


_OPS = {
    "tv.do": _tv_do, "home.do": _home_do, "here": _here,
    "job.start": _job_start, "job.list": _job_list, "job.pic": _job_pic, "job.file": _job_file, "job.page": _job_page, "job.show": _job_show, "eye": _eye,
    "hello": lambda _a: {"v": 1},
    "code.list": _code_list, "code.open": _code_open, "code.send": _code_send, "code.stop": _code_stop, "code.answer": _code_answer, "code.verdict": _code_verdict,
    "code.shot": _code_shot, "code.file": _code_file, "code.page": _code_page,
    "yt.state": _yt_state, "yt.film": _yt_film, "yt.make": _yt_make, "yt.change": _yt_change, "yt.upload": _yt_upload, "yt.stop": _yt_ask("stop"), "yt.resume": _yt_ask("resume"),
    "yt.stats": _yt_ask("stats"), "yt.analyze": _yt_ask("analyze"), "yt.ideas": _yt_ask("ideas"), "yt.comments": _yt_ask("comments"),
    "yt.cover": lambda a: _File(Path(_film(a)["folder"]) / "kapak.jpg", "image/jpeg"), "yt.video": lambda a: _File(Path(_film(a)["folder"]) / "video.mp4", "video/mp4"),
    "file.put": _file_put,
}


# ── the slow way ─────────────────────────────────────────────────────────────
def by_mail(op: str, args: dict, own: bool = False) -> tuple[dict, dict | None]:
    """(answer, picture for the asking device or None): the same through the shared memory, where every word takes seconds."""
    if op == "screen.still" or op.startswith("screen.touch."):
        from core import phone_screen
        try:
            if op != "screen.still":
                phone_screen.touch(op[13:], args)
                time.sleep(0.7)                       # what was touched needs a moment to show
            eye = phone_screen.Eye(int(args.get("screen") or 0), 1000, 45)
            picture, about = eye.look(always=True)
            eye.close()
        except Exception as exc:                      # noqa: BLE001 - told on the phone
            return {"ok": False, "why": f"Ekran görülemedi: {str(exc)[:160]}"}, None
        return {"ok": True, "got": about}, {"data": base64.b64encode(picture).decode(), "mime": "image/jpeg"}
    got = handle(op, args, own)
    path, mime = got.pop("path", None), got.pop("mime", "")
    if path is None:
        return got, None
    if path.stat().st_size > PICTURE_MOST:
        return {"ok": False, "why": "Bu, ortak hafızadan geçmeyecek kadar büyük; telefon laptopla aynı Wi-Fi'deyken açılır."}, None
    return got, {"data": base64.b64encode(path.read_bytes()).decode(), "mime": mime}
