"""Work asked for on the phone and done on this computer in the background: a picture, a website, a game, the plan of a room the phone's camera saw.

The phone does not wait: it can be put away. A finished job comes to it by itself — over the direct line when it is open, otherwise through the
shared memory, with a notification when the page is closed. What was made, and with which words, is kept, so "değiştir" goes on from it.

These are the same makers the laptop uses: core/image_studio.py, Kod Ajanı (plugins/web_studio.py), core/room_plan.py. Nothing is drawn or written twice.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

from core.swallowed import note as _swallowed

KINDS = {"image": "Resim", "edit": "Resim değişikliği", "design": "Yeniden tasarım", "site": "Web sitesi", "game": "Oyun", "room": "Oda planı"}
LANE = {"image": "resim", "edit": "resim", "design": "resim", "site": "web", "game": "web", "room": "plan"}
KEPT = 40
_lanes = {name: threading.Lock() for name in ("resim", "web", "plan")}         # one job at a time in each; the others wait their turn
_mu = threading.RLock()
_jobs: list[dict] | None = None
DESIGN = ("Redesign the interior in this photograph as an architect would. Keep the room itself exactly: walls, ceiling, windows, doors, camera position and perspective do not "
          "move. Change furniture, materials, colours and light. Photorealistic, believable, buildable. The owner's wish: ")


class CannotDo(RuntimeError):
    """Said to the owner as it is."""


def _path() -> Path:
    from core.identity import data_home
    return data_home() / "telefon" / "isler.json"


def _all() -> list[dict]:
    global _jobs
    with _mu:
        if _jobs is None:
            from core import statefile
            _jobs = [j for j in statefile.read(_path(), []) if isinstance(j, dict) and j.get("id") and j.get("kind") in KINDS]
            for j in _jobs:
                if j.get("state") in ("queued", "running"):
                    j.update(state="failed", note="FRIDAY kapandığı için yarıda kaldı; yeniden isteyebilirsin.")
        return _jobs


def _save() -> None:
    from core import statefile
    with _mu:
        del _all()[:-KEPT]
        _path().parent.mkdir(parents=True, exist_ok=True)
        if not statefile.write(_path(), _all()):
            print("[Telefon işleri] kayıt yazılamadı")


def get(job_id: str) -> dict:
    with _mu:
        job = next((j for j in _all() if j["id"] == str(job_id)), None)
    if job is None:
        raise CannotDo("Bu iş artık listede yok.")
    return job


def public(j: dict) -> dict:
    """What the phone needs to show it; no path of this computer."""
    return {"id": j["id"], "kind": j["kind"], "name": KINDS[j["kind"]], "text": j["text"][:300], "state": j["state"], "stage": str(j.get("stage") or "")[:120], "note": str(j.get("note") or "")[:1500],
            "at": j["at"], "end": j.get("end") or 0, "link": j.get("link") or "", "live": j["kind"] in ("site", "game") and bool(j.get("dir")) and not j.get("link"), "pics": len(j.get("pics") or []),
            "files": [Path(p).name for p in j.get("files") or []], "tag": j.get("tag") or ""}


def listing() -> list[dict]:
    with _mu:
        return [public(j) for j in reversed(_all())]


def start(kind: str, text: str, *, to: str = "", photos: list[Path] | None = None, options: dict | None = None, after: str = "", tag: str = "") -> dict:
    """Begin and answer at once. `after`: the job this one changes."""
    text, options = " ".join(str(text or "").split())[:4000], dict(options or {})
    before = get(after) if after else None
    if before:
        if before["state"] != "done":
            raise CannotDo("Önce o işin bitmesi gerekiyor.")
        kind = {"image": "edit", "design": "edit"}.get(before["kind"], before["kind"])
    if kind not in KINDS:
        raise CannotDo("Bunu nasıl yapacağımı bilmiyorum.")
    photos = [str(p) for p in photos or []]
    if kind == "room" and not before and not photos and not options.get("corners"):
        raise CannotDo("Önce odayı göster: birkaç fotoğraf çek ya da köşelerini ölç.")
    if kind in ("design", "edit") and not before and not photos:
        raise CannotDo("Önce bir fotoğraf çek.")
    if not text and kind not in ("room", "design"):
        raise CannotDo("Ne yapmamı istediğini yaz.")
    job = {"id": uuid.uuid4().hex[:12], "kind": kind, "text": text, "state": "queued", "stage": "", "note": "", "at": time.time(), "to": str(to)[:80], "photos": photos,
           "options": options, "after": after, "tag": str(tag)[:40]}
    with _mu:
        _all().append(job)
        _save()
    threading.Thread(target=_run, args=(job,), daemon=True, name=f"phone-job-{kind}").start()
    return public(job)


def _set(job: dict, **fields) -> None:
    with _mu:
        job.update(fields)


def _run(job: dict) -> None:
    with _lanes[LANE[job["kind"]]]:
        with _mu:
            job.update(state="running", stage="başladı")
            _save()
        try:
            got = {"room": _room, "site": _web, "game": _web}.get(job["kind"], _picture)(job)
            done = {"state": "done", **got}
        except (CannotDo, ValueError) as exc:
            done = {"state": "failed", "note": str(exc)}
        except Exception as exc:                      # noqa: BLE001 - the phone must hear how it ended
            print(f"[Telefon işleri] {job['kind']}: {type(exc).__name__}: {exc}")
            done = {"state": "failed", "note": f"Yarıda kaldı ({type(exc).__name__}): {str(exc)[:200]}"}
        with _mu:
            job.update(stage="", end=time.time(), **done)
            _save()
    _tell(job)


def _tell(job: dict) -> None:
    from core import phone_line, sync_hub
    said = public(job)
    if not phone_line.push({"push": "job", "job": said}) and job["to"]:
        sync_hub._queue_to(job["to"], {"kind": "job", "job": said})
        sync_hub._state["poke"] = True
        sync_hub.push_to(job["to"], f"{said['name']} {'hazır' if job['state'] == 'done' else 'olmadı'}", (said["text"] or said["note"])[:200], tag="is-" + job["id"])
    try:
        from core import activity
        activity.record("phone", f"{said['name']}: {said['text'][:60]}", "info" if job["state"] == "done" else "warn")
    except Exception as exc:                          # noqa: BLE001
        _swallowed(exc)


# ── the makers ───────────────────────────────────────────────────────────────
def _picture(job: dict) -> dict:
    from core import image_studio
    source = None
    if job["kind"] != "image":
        source = (get(job["after"]).get("pics") or [""])[0] if job["after"] else job["photos"][0]
    text = DESIGN + (job["text"] or "a calm, modern, warm room") if job["kind"] == "design" else job["text"]
    path, why = image_studio.make(text, edit_from=source, aspect=str(job["options"].get("aspect") or ""), say=lambda t: _set(job, stage=t), free=False)       # Gemini draws the phone's pictures, nobody else
    if path is None:
        raise CannotDo(why or "Resim çıkmadı.")
    return {"pics": [str(path)], "files": [str(path)], "note": why}


def _web(job: dict) -> dict:
    """Kod Ajanı makes it, as it does for the laptop; the conversation stays there with its code."""
    from actions import dev_agent
    from code_chat import arena
    from plugins import web_studio as studio
    while dev_agent.busy():                           # one conversation works at a time
        _set(job, stage="Kod Ajanı'ndaki işin bitmesini bekliyor")
        time.sleep(2)
    if job["after"]:
        folder, wish = Path(get(job["after"])["project"]), job["text"]
        if not folder.is_dir():
            raise CannotDo("Bu işin klasörü artık yok.")
    else:
        folder, wish = studio.begin(job["text"], job["kind"] == "game")
    s, ended = dev_agent._begin(folder, wish)
    while not ended.wait(1):
        step = next((i for i in reversed(s.items) if i["kind"] == "tool"), {})
        last = (str(step.get("output") or "").strip().splitlines() or [""])[-1]
        _set(job, stage="Kod Ajanı izin bekliyor" if s._ask else last or "Kod Ajanı çalışıyor")
    done = dev_agent.snapshot()
    said = next((i["text"] for i in reversed(s.items) if i["kind"] in ("error", "assistant") and i.get("text")), "")
    if done.get("session") == s.id and done["status"] in ("başarısız", "iptal edildi"):
        raise CannotDo(said or f"Kod Ajanı: {done['status']}.")
    home, views = arena.home(folder), arena.designs(folder)
    here = (home / "index.html").is_file()
    if not here and not views:
        raise CannotDo(said or "Sayfa çıkmadı.")
    shown = next((i for i in reversed(s.items) if i["kind"] == "design" and i.get("shot")), None)
    shot = s.picture_path(shown["shot"]) if shown else None
    return {"project": str(folder), "dir": str(home), "link": "" if here else views[0]["url"], "pics": [str(shot)] if shot and shot.is_file() else [], "files": [], "note": said}


def _room(job: dict) -> dict:
    from core import room_plan as rp
    from core import sync_hub
    o = job["options"]
    if job["after"]:
        old = Path(get(job["after"])["dir"])
        _set(job, stage="plan değiştiriliyor")
        last = max(old.glob("plan-v*.json"), key=lambda p: p.stat().st_mtime)
        before = rp.clean(json.loads(last.read_text(encoding="utf-8")))
        plan, folder = rp.from_photos([], job["text"], propose=bool(before["proposal"]), before=before), old
        if [r["outline"] for r in plan["rooms"]] != [r["outline"] for r in before["rooms"]]:
            plan["notes"].append("Bu değişiklikte duvarlar da oynadı; ölçülere bir kez daha bak.")
    else:
        if o.get("corners"):
            plan = rp.from_corners({**o, "name": o.get("name") or "Oda"})
            if job["text"] or o.get("propose"):       # the walls are measured; only the furniture is thought up
                _set(job, stage="tefriş düşünülüyor")
                try:
                    more = rp.from_photos([Path(p).read_bytes() for p in job["photos"]], job["text"], propose=True, before=plan)
                    plan["proposal"] = more["proposal"]
                except rp.NoPlan as exc:
                    plan["notes"].append(f"Tefriş önerisi çıkmadı: {exc}")
        else:
            _set(job, stage="fotoğraflardan ölçü çıkarılıyor")
            plan = rp.from_photos([Path(p).read_bytes() for p in job["photos"]], job["text"], propose=o.get("propose") is True)
        folder = rp.folder_for(o.get("name") or plan["name"])
    _set(job, stage="çiziliyor")
    out = rp.write(plan, folder)
    if job["photos"]:
        import shutil
        (folder / "fotoğraflar").mkdir(exist_ok=True)
        for n, p in enumerate(job["photos"], 1):
            shutil.copy2(p, folder / "fotoğraflar" / f"{n:02d}.jpg")
    pics = [str(out["png"]), *([str(out["proposal"])] if out.get("proposal") else [])]
    sync_hub._show("image", pics[-1] if job["after"] or o.get("propose") else pics[0], f"Telefondan: {plan['name']}")        # on the laptop's screen as well
    return {"dir": str(folder), "pics": pics, "files": [str(out["pdf"]), str(out["dxf"]), pics[0]], "note": rp.told(plan)}


# ── what the phone fetches ───────────────────────────────────────────────────
def picture(job_id: str, n: int = 0, most: int = 600_000) -> bytes:
    """The n-th picture, small enough to come quickly."""
    import io

    from core import pictures
    pics = get(job_id).get("pics") or []
    if not 0 <= n < len(pics) or not Path(pics[n]).is_file():
        raise CannotDo("Bu resim artık yerinde değil.")
    im = pictures.flat(pictures.load(Path(pics[n]))).convert("RGB")
    for side, quality in ((2000, 84), (1600, 80), (1280, 72), (900, 65)):
        im.thumbnail((side, side))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=quality)
        if out.tell() <= most:
            break
    return out.getvalue()


def show_here(job_id: str) -> None:
    """On the laptop's own screen."""
    from core import sync_hub
    j = get(job_id)
    if j["kind"] in ("site", "game"):
        sync_hub._show("web", j["project"], KINDS[j["kind"]])
    elif j.get("pics"):
        sync_hub._show("image", j["pics"][0], j["text"][:60] or KINDS[j["kind"]])
