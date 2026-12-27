"""A model for the Holo Masa written as data: named parts, each made of simple solids with a real material.

    check(raw)          -> plan          a blueprint anyone wrote (a language model too) made safe to draw, or ValueError
    compose(said)       -> plan          a language model draws what was asked for, part by part
    SCHEMA                               what a blueprint may say

Nothing in a blueprint is ever run: names, numbers and points only, each inside its limits. web/holo/build.js draws it.
"""
from __future__ import annotations

import math
import re

MOST_PARTS, MOST_SHAPES, MOST_COPIES, MOST_MADE = 80, 60, 160, 2600
LOOKS = ("steel dark_steel iron aluminium chrome copper brass gold titanium black white plastic rubber paint_red paint_blue glass dark_glass water wood "
         "light_wood concrete plaster stone brick tile grass earth leather fabric bone muscle skin leaf glow_blue glow_orange glow_white glow_red glow_green").split()
# shape: (numbers it needs, numbers it may have)
NEEDS = {"box": ((), ("round",)), "cylinder": (("r", "h"), ("top", "hole", "round", "sides")), "sphere": (("r",), ("part",)), "torus": (("r", "wire"), ("arc",)),
         "cone": (("r", "h"), ("sides",)), "capsule": (("r", "h"), ()), "lathe": ((), ("arc",)), "extrude": (("h",), ("bevel",)), "tube": (("r",), ()),
         "coil": (("r", "wire", "h", "turns"), ()), "gear": (("r", "h", "teeth"), ("tooth", "hole")), "blade": (("len", "chord"), ("tip", "thick", "twist", "pitch"))}
_LEAST = {"r", "h", "wire", "len", "chord", "turns", "teeth"}
_HEAVY = {"tube": 6, "coil": 10, "lathe": 3, "sphere": 3, "torus": 3, "gear": 3}         # how much one costs to draw, beside a box

SCHEMA = """{"title": str, "info": one sentence, "size_m": real length of its longest side in metres, "materials": {"own_name": {"color": "#rrggbb", "metal": 0-1, "rough": 0-1, "glass": 0-1, "glow": 0-3, "clear": 0-1}},
"parts": [{"name": str, "info": what this part does, one sentence, "group": str, "explode": [x, y, z] how far and where it moves when the model is taken apart (optional),
  "spin": {"axis": "x|y|z", "speed": radians per second, "at": [x, y, z]} (only for a part that really turns), "move": {"axis": [x, y, z], "amount": n, "speed": times per second, "phase": degrees} (only for a part that really slides),
  "shapes": [{"type": ..., "mat": name of a material, "at": [x, y, z], "rot": [degrees x, y, z], "repeat": {"n": count, "around": "x|y|z", "arc": 360} or {"n": count, "step": [x, y, z]}, ...}]}]}
Shapes (y is up, every solid is centred on "at", round ones stand along y; "rot" turns them):
box size:[x,y,z] round | cylinder r h top(upper radius) hole(inner radius) round | sphere r scale:[x,y,z] part(0-1, 0.5 = dome) | torus r wire(thickness radius) arc | cone r h | capsule r h |
lathe points:[[radius,y],...] arc (a profile turned around y: bottles, columns, nozzles, wheels; close the profile for a hollow wall) |
extrude points:[[x,z],...] holes:[[[x,z],...]] h bevel (an outline seen from above, raised by h) | tube points:[[x,y,z],...] r closed (pipes, cables, handles, legs) |
coil r wire h turns (springs, windings) | gear r teeth h hole tooth | blade len chord tip twist pitch thick (an aerofoil that grows along +y; put it at the hub's radius and repeat it around an axis)
"repeat around" turns the placed shape around the model's own axis through 0,0,0."""


def _num(v, low=-1000.0, high=1000.0) -> float:
    if isinstance(v, bool):
        raise ValueError("sayı bekleniyordu")
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("sonsuz sayı")
    return max(low, min(high, v))


def _vec(v, n=3) -> list[float]:
    if not isinstance(v, (list, tuple)) or len(v) != n:
        raise ValueError(f"{n} sayı bekleniyordu")
    return [_num(x) for x in v]


def _points(v, n, least, most=220) -> list[list[float]]:
    if not isinstance(v, (list, tuple)) or not least <= len(v) <= most:
        raise ValueError("nokta listesi eksik ya da çok uzun")
    return [_vec(p, n) for p in v]


def _words(v, most) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f<>]", " ", str(v or ""))).strip()[:most]


def _shape(raw: dict, looks) -> tuple[dict, int]:
    kind = raw.get("type")
    if kind not in NEEDS:
        raise ValueError(f"bilinmeyen şekil: {kind}")
    must, may = NEEDS[kind]
    out = {"type": kind, "mat": raw.get("mat") if raw.get("mat") in looks else "steel"}
    for name in must:
        out[name] = _num(raw[name], 1e-4 if name in _LEAST else -1000)
    for name in may:
        if raw.get(name) is not None:
            out[name] = _num(raw[name], -360 if name in ("twist", "pitch", "arc") else 0)
    if kind == "box":
        out["size"] = [max(1e-4, abs(x)) for x in _vec(raw["size"])]
    if kind == "sphere" and raw.get("scale") is not None:
        out["scale"] = [max(1e-3, abs(x)) for x in _vec(raw["scale"])]
    if kind == "sphere" and "part" in out:
        out["part"] = max(.05, min(1, out["part"]))
    if kind == "lathe":
        out["points"] = [[max(0.0, r), y] for r, y in _points(raw["points"], 2, 2)]
    if kind == "extrude":
        out["points"] = _points(raw["points"], 2, 3)
        out["holes"] = [_points(h, 2, 3) for h in (raw.get("holes") or [])[:40]]
    if kind == "tube":
        out["points"], out["closed"] = _points(raw["points"], 3, 2, 60), bool(raw.get("closed"))
    for name, most in (("turns", 60), ("teeth", 160)):
        if name in out:
            out[name] = min(most, out[name])
    if "sides" in out:
        out["sides"] = int(max(3, min(96, out["sides"])))
    for name in ("at", "rot"):
        if raw.get(name) is not None:
            out[name] = _vec(raw[name])
    n, rep = 1, raw.get("repeat")
    if isinstance(rep, dict) and rep.get("n"):
        n = int(_num(rep["n"], 1, MOST_COPIES))
        out["repeat"] = {"n": n, "step": _vec(rep["step"])} if rep.get("step") is not None else {
            "n": n, "around": rep.get("around") if rep.get("around") in ("x", "y", "z") else "y", "arc": _num(rep.get("arc", 360) or 360, -360, 360)}
    return out, n * _HEAVY.get(kind, 1)


def check(raw) -> dict:
    """The blueprint with everything outside its limits left out. A part that makes no sense is dropped, not guessed."""
    if not isinstance(raw, dict) or not isinstance(raw.get("parts"), list):
        raise ValueError("Çizimde parça listesi yok.")
    own = {}
    for name, d in list((raw.get("materials") or {}).items())[:40] if isinstance(raw.get("materials"), dict) else ():
        if isinstance(d, dict) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(d.get("color", ""))):
            own[str(name)[:40]] = {"color": d["color"], **{k: _num(d[k], 0, 3 if k == "glow" else 1) for k in ("metal", "rough", "glass", "glow", "clear")
                                                           if isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool)}}
    looks, parts, made, dropped = {*LOOKS, *own}, [], 0, 0
    for p in raw["parts"][:MOST_PARTS]:
        if not isinstance(p, dict):
            continue
        shapes = []
        for s in (p.get("shapes") or [])[:MOST_SHAPES]:
            try:
                shape, cost = _shape(s, looks)
            except (KeyError, TypeError, ValueError, AttributeError):
                dropped += 1
                continue
            if made + cost > MOST_MADE:
                dropped += 1
                continue
            made += cost
            shapes.append(shape)
        if not shapes:
            continue
        part = {"name": _words(p.get("name"), 48) or f"Parça {len(parts) + 1}", "info": _words(p.get("info"), 220), "group": _words(p.get("group"), 40), "shapes": shapes}
        try:
            if p.get("explode") is not None:
                part["explode"] = _vec(p["explode"])
            if isinstance(p.get("spin"), dict):
                part["spin"] = {"axis": p["spin"].get("axis") if p["spin"].get("axis") in ("x", "y", "z") else "y", "speed": _num(p["spin"].get("speed", 1), -20, 20),
                                "at": _vec(p["spin"].get("at") or [0, 0, 0])}
            if isinstance(p.get("move"), dict):
                part["move"] = {"axis": _vec(p["move"].get("axis") or [0, 1, 0]), "amount": _num(p["move"].get("amount", 0)), "speed": _num(p["move"].get("speed", 1), -5, 5),
                                "phase": _num(p["move"].get("phase", 0), -720, 720)}
            if isinstance(p.get("link"), dict):
                k = p["link"]
                throw, length = _num(k["throw"], 1e-4), _num(k["len"], 1e-4)
                if length > throw:
                    part["link"] = {"role": "rod" if k.get("role") == "rod" else "piston", "throw": throw, "len": length, "phase": _num(k.get("phase", 0), -720, 720),
                                    "speed": _num(k.get("speed", 1), -20, 20), "at": _vec(k.get("at") or [0, 0, 0])}
        except (KeyError, TypeError, ValueError):
            dropped += 1
        parts.append(part)
    if not parts:
        raise ValueError("Çizimde gösterilecek bir parça çıkmadı.")
    size = raw.get("size_m")
    return {"title": _words(raw.get("title"), 60) or "Model", "info": _words(raw.get("info"), 240), "materials": own, "parts": parts, "dropped": dropped,
            "turn": _num(raw["turn"], -360, 360) if isinstance(raw.get("turn"), (int, float)) else 0,
            "size_m": _num(size, 0, 1e9) if isinstance(size, (int, float)) and not isinstance(size, bool) else 0}


def compose(said: str, log=print) -> dict:
    """What was asked for, drawn by a language model as separate, named parts. ValueError when no usable drawing came."""
    from core import gemini
    ask = (f"You are a senior product designer and mechanical modeller. Build this for a 3D table where the user takes it apart and inspects it: {said!r}\n\n"
           f"Answer with ONE JSON object and nothing else:\n{SCHEMA}\nMaterials you can use without defining them: {', '.join(LOOKS)}.\n\n"
           "Rules:\n- First work out the real object's dimensions and how its parts sit on each other; then write numbers that agree. Parts touch or fit into each other; nothing floats, nothing stands inside something solid by mistake.\n"
           "- 14 to 40 parts for a machine, building, body or device (fewer only when the real thing has fewer). The INSIDE too, not only the shell: whoever takes it apart must find what is really there.\n"
           "- Use the shape that fits: lathe, extrude, tube, blade, gear and coil rather than a pile of boxes. Round the edges of boxes. Small real details (bolts with repeat, seams, handles, ribs) make it look true.\n"
           "- Materials as in reality. Names and infos in Turkish, short and correct.\n- Keep the whole within about 4 units; its middle near 0,0,0.\n"
           "- \"explode\": give it when the parts come off along one axis (an engine along its shaft, a building floor by floor); leave it out otherwise.")
    why = ""
    for turn in range(2):
        log("Parçaları tek tek çiziliyor…" if not turn else "Çizim eksik geldi, düzeltiliyor…")
        raw = gemini.as_json(ask + why, tier=gemini.SMART, timeout_ms=150_000)
        try:
            plan = check(raw)
            if len(plan["parts"]) >= 3 or turn:
                return plan
            why = "\n\nYour last answer had too few parts. Give the complete object."
        except ValueError as exc:
            why = f"\n\nYour last answer could not be used ({exc}). Answer with the complete JSON object only."
    raise ValueError("Yapay zekâ kullanılabilir bir çizim vermedi; biraz sonra yeniden dene.")
