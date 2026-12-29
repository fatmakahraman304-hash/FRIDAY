"""How the thing on the Holo Masa is made: what is needed, with which tools, and a road from the first day to the last.

    write(title, parts, said)      -> guide     an outline first (materials, tools, stages), then every stage in detail, side by side
    change(guide, said)            -> guide     written again for what the user said ("3D yazıcım yok"); what is done stays done
    detail(guide, n)               -> guide     step n divided into small moves for someone who has never done it
    fill(guide)                    -> guide     only the stages that did not come the first time
    keep(guide), find(key), all_()              one file for each model, on this computer
    mark(guide, n, item=, on=), go()            what is done, what is already at home
    tell(guide, n)                              a step in words, for the voice
    page(guide)                                 the whole guide as one page to print

A guide is data written by a language model: every text is held to its limits, a part name must stand on the table, and whatever
a step uses is also in the shopping list. Prices are never in it: nobody checked them. Runs on worker threads; touches no window.
"""
from __future__ import annotations

import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.holo_blueprint import _words
from core.swallowed import note as _swallowed

MOST_STAGES, MOST_STEPS, MOST_ITEMS, MOST_TOOLS, KEEP = 12, 10, 90, 45, 60

_ITEM = '{"name": str, "qty": how much, with the unit, "spec": exact size, thickness, power or grade to buy, "for": which part it becomes or what it does, "search": 2-6 words that find it in a Turkish web shop}'
_OUTLINE = f"""{{"refuse": "" (or one Turkish sentence when this must not be explained), "result": what the user holds in the end, 1-2 sentences, "truth": which abilities of the real or imagined thing cannot be built at home and what takes their place, honest, "" when everything can,
"way": the way of making it that you chose and why, and the other way if there is one, "skill": "başlangıç|orta|ileri", "time": realistic total time, "care": [the dangers of THIS work and how to avoid them],
"materials": [{_ITEM}], "tools": [{{"name": str, "for": str, "instead": what does the job when it is not there}}],
"stages": [{{"title": str, "goal": what is ready when this stage ends, "time": str, "parts": [exact names of the model's parts made or fitted in this stage]}}]}}"""
_STAGE = f"""{{"steps": [{{"title": short, "do": [3 to 8 sentences, each one action with its numbers: sizes, temperatures, drying times, pin names, screw sizes], "parts": [exact names of the model's parts this step makes or fits], "uses": [exact names from the materials], "tools": [exact names from the tools],
"time": str, "check": how the user sees that the step came out right, "care": the danger or the usual mistake here, "", "watch": 3-7 words that find a video of this technique}}], "materials": [anything the steps need that is missing from the list, same form: {_ITEM}]}}"""
_RULES = ("Write in plain Turkish for someone who works alone at home and has never made this. Be concrete: real dimensions, real part types, real settings; never 'uygun bir malzeme'. Give no prices. "
          "When you are not sure of a number, say that it must be measured on the piece. Do not claim that something works which cannot. "
          "Work on mains voltage, gas, load-bearing structure, lifting people, pressure vessels and bare lithium cells: say which part a qualified person must do, and choose the safer ready-made module where there is one.")
_NEVER = "If the thing itself is meant to hurt people or is illegal to make (firearms, explosives, ammunition, poisons, drugs), or the user wants it to be able to hurt someone, do not explain it: answer only {\"refuse\": \"…\"}. A costume, a prop, a model, a robot or a tool is fine as long as nothing in it is a working weapon. "


# ── held to its limits ───────────────────────────────────────────────────────
def _fold(v) -> str:
    from core.turkish import fold
    return re.sub(r"\s+", " ", fold(str(v or ""))).strip()


def _list(v, most: int, size: int) -> list[str]:
    return [w for w in (_words(x, size) for x in (v if isinstance(v, list) else [v] if isinstance(v, str) else [])[:most]) if w]


def _known(v, names: list[str]) -> list[str]:
    """Only names that are really there; a name written a little differently is brought back to the real one."""
    by, out = {_fold(n): n for n in names}, []
    for x in _list(v, 40, 80):
        f = _fold(x)
        hit = by.get(f) or next((n for k, n in by.items() if len(f) > 3 and len(k) > 3 and (k.startswith(f) or f.startswith(k))), None)
        if hit and hit not in out:
            out.append(hit)
    return out


def _items(v) -> list[dict]:
    out, seen = [], set()
    for m in v if isinstance(v, list) else ():
        name = _words(m.get("name"), 80) if isinstance(m, dict) else ""
        if name and _fold(name) not in seen and len(out) < MOST_ITEMS:
            seen.add(_fold(name))
            out.append({"name": name, "qty": _words(m.get("qty"), 50), "spec": _words(m.get("spec"), 180), "for": _words(m.get("for"), 160), "search": _words(m.get("search"), 80) or name})
    return out


def _outline(raw) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("yol haritası gelmedi")
    if _words(raw.get("refuse"), 300):
        raise PermissionError(_words(raw["refuse"], 300))
    stages = [{"title": _words(s.get("title"), 80), "goal": _words(s.get("goal"), 240), "time": _words(s.get("time"), 40), "parts": s.get("parts"), "steps": []}
              for s in (raw.get("stages") if isinstance(raw.get("stages"), list) else [])[:MOST_STAGES] if isinstance(s, dict) and _words(s.get("title"), 80)]
    tools = [{"name": _words(t.get("name"), 80), "for": _words(t.get("for"), 160), "instead": _words(t.get("instead"), 160)} for t in (raw.get("tools") if isinstance(raw.get("tools"), list) else [])[:MOST_TOOLS] if isinstance(t, dict) and _words(t.get("name"), 80)]
    out = {"result": _words(raw.get("result"), 400), "truth": _words(raw.get("truth"), 600), "way": _words(raw.get("way"), 500), "skill": _words(raw.get("skill"), 30), "time": _words(raw.get("time"), 60),
           "care": _list(raw.get("care"), 10, 260), "materials": _items(raw.get("materials")), "tools": tools, "stages": stages}
    if len(stages) < 2 or not out["materials"]:
        raise ValueError("aşamalar ya da malzemeler eksik")
    return out


def _steps(raw, guide: dict) -> tuple[list[dict], list[dict]]:
    if not isinstance(raw, dict) or not isinstance(raw.get("steps"), list):
        raise ValueError("adımlar gelmedi")
    extra = _items(raw.get("materials"))
    stuff, tools, steps = [m["name"] for m in (*guide["materials"], *extra)], [t["name"] for t in guide["tools"]], []
    for s in raw["steps"][:MOST_STEPS]:
        do = _list(s.get("do"), 12, 500) if isinstance(s, dict) else []
        if do and _words(s.get("title"), 90):
            steps.append({"title": _words(s["title"], 90), "do": do, "parts": _known(s.get("parts"), guide["parts"]), "uses": _known(s.get("uses"), stuff), "tools": _known(s.get("tools"), tools), "time": _words(s.get("time"), 40),
                          "check": _words(s.get("check"), 300), "care": _words(s.get("care"), 300), "watch": _words(s.get("watch"), 80), "more": []})
    if not steps:
        raise ValueError("adımlar boş")
    return steps, extra


# ── written ──────────────────────────────────────────────────────────────────
def _ask(prompt: str, usable, seconds: int):
    """The model's answer made usable, asked once more when it was not. PermissionError (it must not be explained) goes through at once."""
    from core import gemini
    why = ""
    for turn in range(2):
        try:
            return usable(gemini.as_json(prompt + why, tier=gemini.SMART, timeout_ms=seconds * 1000))
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            if turn:
                raise ValueError(str(exc)) from exc
            why = f"\n\nYour last answer could not be used ({exc}). Answer with the complete JSON object only."


def _about(guide: dict) -> str:
    return (f"The thing: {guide['title']!r}. {guide.get('info', '')}\nIt stands on the user's 3D table with these parts: {', '.join(guide['parts']) or '(unknown)'}.\n"
            + (f"Its real size: about {guide['size_m']:g} m along the longest side.\n" if guide.get("size_m") else "")
            + (f"What the user said about how they want to make it (this decides): {' / '.join(guide['wishes'])!r}\n" if guide.get("wishes") else ""))


def _write_stage(guide: dict, i: int) -> tuple[list[dict], list[dict]]:
    s = guide["stages"][i]
    road = "\n".join(f"{n + 1}. {x['title']}: {x['goal']}" for n, x in enumerate(guide["stages"]))
    return _ask(f"You are a master maker writing one stage of a build guide.\n{_about(guide)}The way it is made: {guide['way']}\nAll stages:\n{road}\n\nMaterials: {json.dumps([[m['name'], m['qty'], m['spec']] for m in guide['materials']], ensure_ascii=False)}\n"
                f"Tools: {', '.join(t['name'] for t in guide['tools'])}\n\nWrite ONLY stage {i + 1}, “{s['title']}” ({s['goal']}), in 2 to 7 steps in the order they are done. Do not repeat what earlier stages did; use their results.\n{_RULES}\n"
                f"Answer with ONE JSON object and nothing else:\n{_STAGE}", lambda raw: _steps(raw, guide), 120)


def fill(guide: dict, log=print) -> dict:
    """Writes the stages that have no steps yet, side by side; one that fails is left empty and is said to be."""
    empty, ticked = [i for i, s in enumerate(guide["stages"]) if not s["steps"]], [step(guide, n) for n in guide["done"]]
    done = 0

    def one(i):
        try:
            return _write_stage(guide, i)
        except Exception as exc:                          # the other stages are worth having without this one
            _swallowed(exc)
            return None
    with ThreadPoolExecutor(3, thread_name_prefix="friday-holo-rehber") as pool:
        for i, got in zip(empty, pool.map(one, empty)):
            done += 1
            log(f"Yol haritası yazılıyor… {done}/{len(empty)} aşama")
            if got:
                guide["stages"][i]["steps"], extra = got
                have = {_fold(m["name"]) for m in guide["materials"]}
                guide["materials"] += [m for m in extra if _fold(m["name"]) not in have][:max(0, MOST_ITEMS - len(guide["materials"]))]
    if not any(s["steps"] for s in guide["stages"]):
        raise ValueError("Yapay zekâ adımları yazamadı; biraz sonra yeniden dene.")
    guide["done"] = [i for i, s in enumerate(steps(guide), 1) if any(s is t for t in ticked)]
    return guide


def write(title: str, parts, said: str = "", info: str = "", size_m: float = 0, key: str = "", log=print, wishes=()) -> dict:
    wishes = [w for w in (_words(x, 400) for x in (*wishes, said)) if w][-8:]
    guide = {"title": _words(title, 80), "key": key, "info": _words(info, 240), "size_m": float(size_m or 0), "parts": list(dict.fromkeys(_words(p, 48) for p in list(parts)[:90])), "wishes": wishes, "at": int(time.time()), "done": [], "have": [], "now": 1}
    if not guide["title"]:
        raise ValueError("Neyin nasıl yapılacağını söyle.")
    log("Gereken parçaları ve aşamaları çıkarıyorum…")
    try:
        got = _ask(f"You are a master maker, engineer and teacher. Plan how one person can really build this, from an empty table to the finished thing.\n{_about(guide)}\n{_NEVER}\n{_RULES}\n"
                   "Choose what a hobby workshop can do. A fictional thing: plan the best working replica and say plainly what it cannot do. A device whose chips or cells nobody can make at home: plan it from modules that can be bought. "
                   "A building or a vehicle for the road: plan the scale model, and tell in \"truth\" what the real one needs (project, permit, engineer), unless the user asked for the real one.\n"
                   "The materials are a COMPLETE shopping list, small things too (screws, glue, cable, sandpaper), with amounts. 4 to 10 stages in working order, the first is measuring and preparing, the last is testing and finishing. Every part of the model belongs to a stage.\n"
                   f"Answer with ONE JSON object and nothing else:\n{_OUTLINE}", _outline, 150)
    except PermissionError:
        raise
    except ValueError as exc:
        raise ValueError(f"Yol haritasını çıkaramadım ({exc}); biraz sonra yeniden dene.") from exc
    guide.update(got)
    for s in guide["stages"]:
        s["parts"] = _known(s["parts"], guide["parts"])
    return fill(guide, log)


def change(guide: dict, said: str, log=print) -> dict:
    """Another way of making it. What is finished or already at home keeps its mark when it is still in the plan."""
    if not _words(said, 400):
        raise ValueError("Yol haritasında neyi değiştireyim? Örneğin: 3D yazıcım yok, daha ucuz olsun.")
    new = write(guide["title"], guide["parts"], said, guide.get("info", ""), guide.get("size_m", 0), guide["key"], log, guide["wishes"])
    return _carry(guide, new)


def _carry(guide: dict, new: dict) -> dict:
    old, was = steps(guide), {_fold(x) for x in guide["have"]}
    done = {_fold(old[n - 1]["title"]) for n in guide["done"] if n <= len(old)}
    new["done"] = [i + 1 for i, s in enumerate(steps(new)) if _fold(s["title"]) in done]
    new["have"] = [x["name"] for x in (*new["materials"], *new["tools"]) if _fold(x["name"]) in was]
    new["now"] = _next(new)
    return new


def detail(guide: dict, n: int, log=print) -> dict:
    s = step(guide, n)
    log("Adımı küçük parçalara bölüyorum…")

    def usable(raw):
        more = _list(raw.get("moves") if isinstance(raw, dict) else None, 20, 420)
        if len(more) < 3:
            raise ValueError("küçük adımlar gelmedi")
        return more
    s["more"] = _ask(f"You are a patient master teaching a beginner.\n{_about(guide)}The way it is made: {guide['way']}\nThe step: {json.dumps({k: s[k] for k in ('title', 'do', 'uses', 'tools', 'check')}, ensure_ascii=False)}\n\n"
                     f"Divide it into 6 to 16 small moves, so small that nobody has to guess: which hand holds what, which setting, how it looks when it is right, what to do when it goes wrong.\n{_RULES}\n"
                     'Answer with ONE JSON object: {"moves": [sentences]}', usable, 90)
    return guide


# ── where the user stands ────────────────────────────────────────────────────
def steps(guide: dict) -> list[dict]:
    return [s for x in guide["stages"] for s in x["steps"]]


def step(guide: dict, n: int) -> dict:
    row = steps(guide)
    if not 1 <= int(n) <= len(row):
        raise ValueError(f"Bu yol haritasında {len(row)} adım var.")
    return row[int(n) - 1]


def _next(guide: dict) -> int:
    count = len(steps(guide))
    return next((i for i in range(1, count + 1) if i not in guide["done"]), count)


def mark(guide: dict, n: int = 0, item: str = "", on: bool = True) -> dict:
    if n:
        step(guide, n)
        guide["done"] = sorted({*guide["done"], n} if on else {*guide["done"]} - {n})
    if item:
        name = next((x["name"] for x in (*guide["materials"], *guide["tools"]) if x["name"] == item), None)
        if name is None:
            raise ValueError("Bu listede öyle bir şey yok.")
        guide["have"] = [x for x in guide["have"] if x != name] + ([name] if on else [])
    return guide


def go(guide: dict, n: int = 0, to: str = "") -> dict:
    """The step the user is at: by number, next, back, or done (marks it and goes to the first one that is not)."""
    count = len(steps(guide))
    if to == "done":
        mark(guide, n or guide["now"])
        guide["now"] = _next(guide)
    else:
        guide["now"] = max(1, min(count, n or guide["now"] + {"next": 1, "back": -1}.get(to, 0)))
    return guide


def tell(guide: dict, n: int = 0) -> str:
    n = n or guide["now"]
    s = step(guide, n)
    lacks = [u for u in s["uses"] if u not in guide["have"]]
    return " ".join(x for x in (f"Adım {n}/{len(steps(guide))}: {s['title']}.", *(s["more"] or s["do"]), f"Dikkat: {s['care']}" if s["care"] else "", f"Doğru olduğunu şöyle anlarsın: {s['check']}" if s["check"] else "",
                                f"Gerekenler: {', '.join(lacks)}." if lacks else "") if x)


def short(guide: dict) -> str:
    """The guide in a few sentences: what FRIDAY says when it is ready."""
    row = steps(guide)
    lost = [s["title"] for s in guide["stages"] if not s["steps"]]
    return " ".join(x for x in (guide["result"], guide["truth"] and f"Gerçekçi olalım: {guide['truth']}", f"Yol: {guide['way']}" if guide["way"] else "", f"{len(guide['stages'])} aşama, {len(row)} adım, {len(guide['materials'])} malzeme, {len(guide['tools'])} alet; süre: {guide['time'] or 'belirsiz'}.",
                                "Aşamalar: " + ", ".join(s["title"] for s in guide["stages"]) + ".", f"Şu aşamaların adımları gelmedi, yeniden istenebilir: {', '.join(lost)}." if lost else "") if x)


# ── kept ─────────────────────────────────────────────────────────────────────
def _folder() -> Path:
    from core.holo_engine import folder
    out = folder() / "rehber"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _path(key: str) -> Path:
    if not re.fullmatch(r"[\w-][\w.-]{0,120}", key or ""):
        raise ValueError("Bu yol haritasının modeli belli değil.")
    return _folder() / f"{key}.json"


def keep(guide: dict) -> dict:
    from core import statefile
    if not statefile.write(_path(guide["key"]), guide):
        raise OSError("Yol haritası kaydedilemedi.")
    old = sorted(_folder().glob("*.json"), key=lambda p: -p.stat().st_mtime)[KEEP:]
    for p in old:
        p.unlink(missing_ok=True)
    return guide


def find(key: str) -> dict | None:
    from core import statefile
    try:
        path = _path(key)
    except ValueError:
        return None
    got = statefile.read(path, {}) if path.is_file() else {}
    return got if got.get("stages") and got.get("key") == key else None


def work(key: str, job: str, said: str = "", n: int = 0, log=print) -> dict:
    """change | detail | fill for a kept guide. What the user ticked while it was being written is not lost."""
    guide = find(key)
    if guide is None:
        raise ValueError("Masadakinin yol haritası yok; önce ‘bunu nasıl yaparız’ de.")
    if job == "change":
        new = change(guide, said, log)
        return keep(_carry(find(key) or guide, new))
    new = detail(guide, n or guide["now"], log) if job == "detail" else fill(guide, log)
    now = find(key) or new
    return keep({**new, "have": now["have"], **({"done": now["done"], "now": now["now"]} if job == "detail" else {"now": _next(new)})})


def follow(old: str, new: str) -> None:
    """The model got another key (a copy of a ready one was changed): its guide goes along."""
    got = find(old) if old != new else None
    if got and not find(new):
        keep({**got, "key": new})


def all_() -> list[dict]:
    rows = [g for g in (find(p.stem) for p in sorted(_folder().glob("*.json"), key=lambda p: -p.stat().st_mtime)) if g]
    return [{"key": g["key"], "title": g["title"], "done": len(g["done"]), "steps": len(steps(g))} for g in rows]


# ── on paper ─────────────────────────────────────────────────────────────────
def page(guide: dict) -> str:
    e, n, body = html.escape, 0, []
    have = set(guide["have"])
    box = lambda on: "☑" if on else "☐"                                                                     # noqa: E731
    for i, s in enumerate(guide["stages"], 1):
        body.append(f"<h2>{i}. {e(s['title'])}</h2><p>{e(s['goal'])} {e(s['time'])}</p>" + ("" if s["steps"] else "<p><b>Bu aşamanın adımları yazılamadı.</b></p>"))
        for x in s["steps"]:
            n += 1
            body.append(f"<section><h3>{box(n in guide['done'])} Adım {n}: {e(x['title'])} <small>{e(x['time'])}</small></h3><ol>" + "".join(f"<li>{e(d)}</li>" for d in x["more"] or x["do"]) + "</ol>"
                        + "".join(f"<p><b>{t}:</b> {e(v)}</p>" for t, v in (("Malzeme", ", ".join(x["uses"])), ("Alet", ", ".join(x["tools"])), ("Dikkat", x["care"]), ("Kontrol", x["check"])) if v) + "</section>")
    stuff = "".join(f"<tr><td>{box(m['name'] in have)}</td><td>{e(m['name'])}</td><td>{e(m['qty'])}</td><td>{e(m['spec'])}</td><td>{e(m['for'])}</td></tr>" for m in guide["materials"])
    tools = "".join(f"<tr><td>{box(t['name'] in have)}</td><td>{e(t['name'])}</td><td>{e(t['for'])}</td><td>{e(t['instead'])}</td></tr>" for t in guide["tools"])
    head = "".join(f"<p><b>{t}:</b> {e(v)}</p>" for t, v in (("Sonunda", guide["result"]), ("Gerçekçi olalım", guide["truth"]), ("Yapım yolu", guide["way"]), ("Süre", guide["time"]), ("Düzey", guide["skill"])) if v)
    return ("<!doctype html><html lang=\"tr\"><head><meta charset=\"utf-8\"><title>" + e(guide["title"]) + " nasıl yapılır</title><style>body{font:15px/1.5 'Segoe UI',sans-serif;max-width:900px;margin:30px auto;padding:0 20px;color:#111}"
            "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:5px 8px;text-align:left;vertical-align:top}section{break-inside:avoid;margin:0 0 18px}h2{margin-top:32px}small{font-weight:400;color:#555}</style></head><body>"
            f"<h1>{e(guide['title'])} nasıl yapılır</h1>{head}" + ("<h2>Dikkat</h2><ul>" + "".join(f"<li>{e(c)}</li>" for c in guide["care"]) + "</ul>" if guide["care"] else "")
            + f"<h2>Malzemeler</h2><table><tr><th></th><th>Ne</th><th>Ne kadar</th><th>Özelliği</th><th>Nerede</th></tr>{stuff}</table><h2>Aletler</h2><table><tr><th></th><th>Alet</th><th>Ne için</th><th>Yoksa</th></tr>{tools}</table>"
            + "".join(body) + "<p><small>Bu yol haritasını yapay zekâ yazdı. Kesmeden, bağlamadan ve satın almadan önce ölçüleri ve değerleri kontrol et.</small></p></body></html>")
