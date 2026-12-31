"""What FRIDAY knows and learns about Blender.

* KNOWLEDGE — the Blender 4.x Python facts models most often get wrong.
* Lessons — a small file FRIDAY keeps (memory/blender_lessons.json):
  recipes that worked (request -> steps or script), errors and the code that
  fixed them, and tips the user taught. The closest ones go into every new
  Blender prompt, so a mistake made once is not made again.
* Script mode — for anything the step language cannot say, the model writes
  a bpy script; Blender runs it; a traceback goes back to the model, which
  fixes the script (up to MAX_TRIES). A working script is learned.
"""
from __future__ import annotations
from core.swallowed import note as _swallowed

import copy
import json
import re
import threading
import time
import unicodedata
from pathlib import Path

LESSONS = Path(__file__).resolve().parent.parent / "memory" / "blender_lessons.json"
MAX_LESSONS = 400
MAX_TRIES = 4
_lock = threading.Lock()

KNOWLEDGE = """Blender 4.x Python (bpy) facts — follow them exactly:
- Run headless: no bpy.context.area / screen / window; avoid operators that need a 3D view. Prefer bpy.data and
  bmesh over bpy.ops. If an operator is unavoidable, select/activate first:
  bpy.context.view_layer.objects.active = obj; obj.select_set(True).
- Create mesh objects with bpy.ops.mesh.primitive_*_add(...) or bpy.data.meshes.new + mesh.from_pydata(verts, [], faces);
  link new objects: bpy.context.collection.objects.link(obj).
- Principled BSDF input names (4.0+): "Base Color", "Metallic", "Roughness", "IOR", "Alpha", "Normal",
  "Subsurface Weight", "Subsurface Radius", "Specular IOR Level", "Specular Tint", "Anisotropic",
  "Coat Weight", "Coat Roughness", "Sheen Weight", "Emission Color", "Emission Strength", "Transmission Weight".
  NOT "Subsurface", "Specular", "Clearcoat", "Emission", "Transmission" (those were 3.x).
- Materials: mat = bpy.data.materials.new(name); mat.use_nodes = True; bsdf = mat.node_tree.nodes["Principled BSDF"];
  obj.data.materials.append(mat).
- Render engines: 'CYCLES', 'BLENDER_EEVEE_NEXT' (4.2+; 'BLENDER_EEVEE' before 4.2), 'BLENDER_WORKBENCH'.
  Cycles: scene.cycles.samples, scene.cycles.use_denoising = True, scene.cycles.device = 'CPU' unless GPU set.
- Shade smooth without operators: for p in mesh.polygons: p.use_smooth = True (4.1+ removed mesh.use_auto_smooth;
  use bpy.ops.object.shade_smooth_by_angle() or a "Smooth by Angle" modifier instead).
- Import/export: bpy.ops.import_scene.gltf(filepath=...), bpy.ops.export_scene.gltf(filepath=..., export_format='GLB'),
  bpy.ops.wm.obj_import / wm.obj_export (4.x; NOT import_scene.obj), bpy.ops.wm.stl_import (4.1+),
  bpy.ops.wm.save_as_mainfile(filepath=...).
- Modifiers: obj.modifiers.new(name, 'SUBSURF'|'BEVEL'|'SOLIDIFY'|'MIRROR'|'ARRAY'|'BOOLEAN'|'NODES'...).
  Apply: bpy.ops.object.modifier_apply(modifier=name) with obj active.
- Geometry nodes: mod = obj.modifiers.new("GN", 'NODES'); tree = bpy.data.node_groups.new("GN", 'GeometryNodeTree');
  tree.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry') (4.0+, NOT tree.inputs.new);
  same with in_out='OUTPUT'; mod.node_group = tree.
- Animation: obj.location = (...); obj.keyframe_insert("location", frame=1). scene.frame_start / frame_end / render.fps.
- Lights: bpy.data.lights.new(name, 'POINT'|'SUN'|'SPOT'|'AREA'); energy in watts (area 200–1000 W for a product).
- Camera: cam = bpy.data.cameras.new(n); obj = bpy.data.objects.new(n, cam); scene.camera = obj;
  aim with a TRACK_TO constraint or rotation from (target - location).to_track_quat('-Z', 'Y').to_euler().
- World: scene.world = scene.world or bpy.data.worlds.new("World"); scene.world.use_nodes = True;
  scene.world.node_tree.nodes["Background"].inputs["Color"/"Strength"].
- Units: 1 Blender unit = 1 metre. Angles in radians (math.radians).
- Text: bpy.data.curves.new(n, 'FONT'); curve.body = "..."; bpy.data.objects.new(n, curve).
"""

KIT_DOC = """FRIDAY toolkit — these functions ALREADY EXIST in the script (no import needed); metres everywhere:
clear()  — empty the scene (only for a brand-new scene)
box(name, size=(x,y,z), loc=(x,y,z), bevel=0.004, rot=(deg,deg,deg))  — size is the FULL extent, loc is the centre
cylinder(name, radius, depth, loc, bevel=0.002, rot=(deg,deg,deg), verts=64)  — axis along z before rot
sphere(name, radius, loc, segments=64)
tube(name, points=[(x,y,z),...], radius)  — round bar / pipe / handle / frame through points
lathe(name, profile=[(radius, z), ...], loc)  — turned shapes: cups, vases, bottles, lamp shades, chair feet
extrude(name, outline=[(x,y),...], depth, loc, bevel)  — flat outline made thick along z (signs, plates, shaped tops)
Materials (return a material): wood(name, color, grain) metal(name, color, rough) plastic(name, color, rough)
  paint(name, color, rough, coat) glass(name, tint, rough) fabric(name, color) rubber(name) stone(name, color)
  emission(name, color, strength);  assign(obj, material)
Placement (USE THEM — parts must touch, nothing floats): bottom(obj) top(obj) size(obj) on_floor(obj)
  place_on(obj, base, x=None, y=None) — obj rests exactly on base's top;  touch(obj, other, axis) — slide until touching
smooth(obj, angle)  join(objs, name)  group(name, objs)
studio(target=None, floor=True)  — floor, softbox lights, world, Cycles, framed camera (call it LAST for a new scene)
frame_camera(objs=None, yaw=-35, pitch=18, lens=60)
"""

REALISM = """Realism checklist (the result is judged from pictures, parts are measured):
- Real-world sizes (table 75 cm high, top 3–4 cm thick; chair seat 45 cm; mug 9.5 cm; car 4.5 m).
- Every part is attached: legs touch the underside of the top, inset 4–8 cm from the edges; nothing floats, no gaps,
  no part sinks through another. Compute positions from the other parts' sizes (use top()/bottom()/place_on()).
- Enough parts for the real thing (a table: top, 4 legs, aprons/rails between the legs, maybe a lower shelf;
  a chair: seat, legs, back posts, back slats, stretchers). Bevel every hard edge; smooth round parts.
- Proper materials from the toolkit (wood grain, brushed metal, fabric…), not flat grey.
- Build the object at the world origin standing on z = 0 (on_floor), then call studio() at the end."""

SCRIPT_RULES = """Write ONE complete Python script for Blender {version} run in background mode (no UI).
Rules:
- `import bpy` (and math, bmesh, mathutils, random as needed). No other imports, no file reads, no network,
  no subprocess, no os.system, no exec/eval, no input().
- The variable OUT (the job's folder) already exists: join with OUT / 'name', write with .write_text()/.write_bytes();
  every file path you give Blender must lie inside it (others are refused).
- The scene file is saved for you afterwards; do not call save_as_mainfile or quit Blender.
- For a new scene finish with studio() (camera, lights, floor) unless the user asked otherwise.
- When the current scene already has objects and the request is a correction, CHANGE those objects (move, resize,
  replace, add missing parts); do not call clear() and do not add a second studio() if lights/camera exist.
- Name objects in Turkish, uniquely (Masa, Masa ayağı, Kamera, Işık).
- Build exactly the subject the user asked for — never a different object, and add nothing the user did not ask for.
- The user is the designer: follow their words literally (sizes, colours, what to keep, what to delete).
- Prefer data API (bpy.data, bmesh) over bpy.ops when an operator would need a 3D viewport.
- Make it detailed and realistic: bevels, subdivision, proper PBR materials, not placeholder blocks.
Return ONLY the code, no explanations, no markdown fences."""


# ── lessons ───────────────────────────────────────────────────────────────────

STOP = {"bir", "yap", "yapa", "olus", "olust", "modell", "model", "blende", "sahne", "icin", "ile", "olsun", "ver", "ekle",
        "the", "and", "with", "make", "create", "for", "add", "bana", "lutfe", "sunu", "bunu", "gibi", "daha", "cok"}


def _words(text: str) -> set[str]:
    t = unicodedata.normalize("NFKD", (text or "").casefold().replace("ı", "i"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w[:6] for w in re.findall(r"[a-z0-9_.]{3,}", t)} - STOP    # crude stem: first 6 letters


def load() -> list[dict]:
    try:
        data = json.loads(LESSONS.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save(items: list[dict]) -> None:
    LESSONS.parent.mkdir(parents=True, exist_ok=True)
    tmp = LESSONS.with_suffix(".tmp")
    tmp.write_text(json.dumps(items[-MAX_LESSONS:], ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(LESSONS)


def remember(kind: str, request: str, content, error: str = "") -> dict:
    """kind: recipe (steps that worked) | script (a bpy script that worked) | fix (an error and its cure) | tip."""
    item = {"kind": kind, "request": str(request)[:600], "content": content, "error": str(error)[:600],
            "created": time.strftime("%Y-%m-%d %H:%M"), "uses": 0}
    with _lock:
        items = load()
        key = (kind, item["request"], json.dumps(content, ensure_ascii=False)[:2000])
        items = [i for i in items if (i.get("kind"), i.get("request"), json.dumps(i.get("content"), ensure_ascii=False)[:2000]) != key]
        items.append(item)
        _save(items)
    return item


def recall(request: str, k: int = 4, kinds=("recipe", "script", "fix", "tip")) -> list[dict]:
    """The lessons closest to this request (shared words; tips and fixes always count a little)."""
    want = _words(request)
    scored = []
    for n, it in enumerate(load()):
        if it.get("kind") not in kinds:
            continue
        have = _words(it.get("request", "") + " " + it.get("error", ""))
        score = len(want & have) / (1 + len(have) ** 0.5)
        if it.get("kind") in ("tip", "fix"):
            score += 0.15
        if score > 0.1:
            scored.append((score, n, it))
    scored.sort(key=lambda s: (-s[0], -s[1]))
    return [it for _s, _n, it in scored[:k]]


def lessons_prompt(request: str, kinds=("recipe", "script", "fix", "tip"), k: int = 4) -> str:
    out = []
    for it in recall(request, k, kinds):
        body = it["content"] if isinstance(it["content"], str) else json.dumps(it["content"], ensure_ascii=False)
        body = body[:2500]
        if it["kind"] == "tip":
            out.append(f"- Tip from the user: {body}")
        elif it["kind"] == "fix":
            out.append(f"- Earlier error «{it['error'][:300]}» was fixed with:\n{body}")
        else:
            out.append(f"- A similar request that worked («{it['request'][:160]}»):\n{body}")
    return ("Lessons FRIDAY learned before (reuse what fits):\n" + "\n".join(out)) if out else ""


def summary() -> str:
    items = load()
    if not items:
        return "Henüz Blender'da öğrendiğim bir şey yok."
    count = {}
    for it in items:
        count[it.get("kind")] = count.get(it.get("kind"), 0) + 1
    names = {"recipe": "tarif", "script": "betik", "fix": "hata çözümü", "tip": "senin öğrettiğin ipucu"}
    parts = [f"{v} {names.get(k, k)}" for k, v in count.items()]
    last = "; ".join(it["request"][:60] for it in items[-3:])
    return f"Blender'da öğrendiklerim: {', '.join(parts)}. Son öğrendiklerim: {last}."


# ── script mode ───────────────────────────────────────────────────────────────

FORBIDDEN = re.compile(r"\b(subprocess|os\.system|os\.popen|shutil\.rmtree|__import__|eval\(|exec\(|socket|urllib|requests|"
                       r"ctypes|os\.remove|os\.unlink|rmdir|open\(\s*['\"]/|wm\.quit_blender)")


def clean_code(text: str) -> str:
    t = (text or "").strip()
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", t, re.S)
    if m:
        t = m.group(1)
    t = t.strip()
    if not re.search(r"^\s*import bpy\b", t, re.M):      # the kit has bpy already; a forgotten import is no error
        t = "import bpy\n" + t
    return t + "\n"


def check_code(code: str) -> str:
    """'' when the script may run, else why not."""
    bad = FORBIDDEN.search(code)
    if bad:
        return f"Betikte izin verilmeyen ifade: {bad.group(0)}"
    try:
        compile(code, "<friday-blender>", "exec")
    except SyntaxError as exc:
        return f"SyntaxError: {exc.msg} (satır {exc.lineno})"
    body = re.sub(r"^\s*import bpy\s*$", "", code, flags=re.M)          # the import alone does nothing
    if "bpy." not in body and not re.search(r"\b(box|cylinder|sphere|tube|extrude|building|studio|outdoor|assign|"
                                             r"lathe|place_on|join|frame_camera)\(", body):
        return "Betik Blender'a hiçbir şey yapmıyor (bpy ya da araç kiti kullanmıyor)."
    return ""


def write_script(request: str, scene: dict, version: str, previous: str = "", error: str = "") -> str:
    from core import gemini
    lessons = lessons_prompt(request, ("script", "fix", "tip"), 4)
    arch = ("\nFor buildings call building(plan) (plan = the JSON below) and finish with outdoor() instead of studio():\n"
            + PLAN_DOC) if is_big(request) else ""
    try:
        from plugins import _blender_knowledge as know
        reference = know.prompt(request)
    except Exception:
        reference = ""
    prompt = (f"{KNOWLEDGE}\n{reference}\n{KIT_DOC}{arch}\n{REALISM}\n{SCRIPT_RULES.format(version=version)}\n\n{lessons}\n\n"
              f"Current scene: {json.dumps(scene, ensure_ascii=False)[:6000]}\n"
              f"User request (any language): {request}")
    if previous:
        prompt += (f"\n\nYour previous script failed.\nScript:\n{previous[:12000]}\n\nBlender error:\n{error[-3000:]}\n"
                   "Fix the cause (check the facts above) and return the whole corrected script.")
    return clean_code(gemini.text(prompt, tier=gemini.SMART) or "")


BIG_WORDS = re.compile(r"\b(bina|apartman|ev|evi|villa|dubleks|müstakil|konut|rezidans|bungalov|köşk|konak|"
                       r"okul|hastane|otel|kule|gökdelen|ofis|plaza|site|mahalle|şehir|kent|köprü|cami|kilise|"
                       r"saray|kale|müze|stadyum|fabrika|depo|dükkan|mağaza|building|house|apartment|tower|"
                       r"office|school|hotel|bridge|city)\w*", re.I)
BUILDING_WORDS = re.compile(r"\b(bina|apartman|ev\b|evi|villa|dubleks|müstakil|konut|rezidans|bungalov|"
                            r"köşk|konak|okul|hastane|otel|ofis|plaza|dükkan|mağaza|"
                            r"building|house|apartment|office|school|hotel)", re.I)


def is_big(request: str) -> bool:
    return bool(BIG_WORDS.search(request or ""))


MANY_WORDS = re.compile(r"\b(binalar|evler|apartmanlar|mahalle|şehir|kent|sokak|cadde|park|çevresi|köy|kasaba|"
                        r"iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|yirmi|birkaç|\d+)\s*(tane\s*)?(bina|ev|apartman|villa)?",
                        re.I)


def is_building(request: str) -> bool:
    """One building (a house, an apartment block …) — not a street or a district of them."""
    text = request or ""
    from plugins import _arch_campus
    if _arch_campus.wanted(text):                            # several blocks on a parcel are one project, built exactly like one house
        return True
    if not BUILDING_WORDS.search(text):
        return False
    for m in MANY_WORDS.finditer(text):
        word = m.group(1).lower()
        if m.group(3) or word in ("binalar", "evler", "apartmanlar", "mahalle", "şehir", "kent", "sokak", "cadde", "park",
                                  "çevresi", "köy", "kasaba"):
            if word.isdigit() and m.group(3) and int(word) == 1:
                continue
            if re.fullmatch(r"\d+", word) and not m.group(3):
                continue
            return False
    return True


PLAN_DOC = """Describe the building as JSON for FRIDAY's architecture engine (metres; footprint centred on the origin,
x = width left→right, y = depth, FRONT facade faces -y; rects are [x0, y0, x1, y1] inside the outer walls):
{"name": "...", "width": W, "depth": D, "floors": N, "floor_height": 2.9–3.2, "wall": 0.25, "inner_wall": 0.12, "slab": 0.2,
 "rooms": [{"name": "Salon", "rect": [...]}, ...],          # the plan repeated on every floor
 "floor_rooms": {"0": [...]},                                # optional: a different plan for a floor (key = floor index)
 "windows": {"width": 1.2–1.6, "height": 1.4–1.6, "sill": 0.9, "spacing": 2.8–3.6, "sides": ["front","back","left","right"]},
 "entrance": {"side": "front", "x": 0.0, "width": 1.2–2.0, "height": 2.3–2.6, "canopy": true},
 "balconies": {"side": "front", "width": 3–4, "depth": 1.2–1.6, "from_floor": 1, "positions": [x, ...], "rail": "glass"|"metal"},
 "stairs": {"rect": [...]},                                  # required when floors > 1; ≥ 1.2 m × 2.6 m; see "Moving through it"
 "roof": {"type": "gable"|"hip"|"flat"|"shed", "pitch": 25–40 (shed 5–15), "overhang": 0.3–0.7, "low": "front" (shed: the low side)},
 "style": {"facade": "plaster"|"brick"|"stone"|"concrete"|"wood", "frames": "dark" (slim dark frames with those facades), "facade_color": [r,g,b], "base_color": [r,g,b], "roof_color": [r,g,b],
           "frame_color": [r,g,b], "door_color": [r,g,b]},
 "extras": [{"name": "Havuz", "code": "bpy script with the toolkit; world metres, ground z = 0, building centred on the origin"}],
 "user_rules": ["Balkon olmasın", ...]}                      # the user's own decisions, kept for every later change
Shapes other than a rectangle (the drawings, AutoCAD and Blender all follow them):
 "footprint": [[x, y], ...]           any outline counter-clockwise or not: L, U, T, stepped, angled walls; an item
                                      {"arc": {"center": [x, y], "radius": r, "from": deg, "to": deg}} is a curved wall
                                      (counter-clockwise from → to); width/depth then only describe the bounding box
 "floor_footprints": {"2": [[x, y], ...]}   a floor with its own outline (setback, smaller top floor); floors above
                                      repeat it; what the floor below leaves open becomes a terrace with a parapet
 "stairs": {"rect": [...], "type": "auto"|"straight"|"u", "riser": 0.15–0.19, "handrail": true}
 An upper floor may stand out over the one below by at most 2.5 m (cantilever): give it its own floor_footprints and rooms that fill it.
Windows are spaced out by the engine; when the user names one opening, or a living room wants one wide glass wall, place it:
 "openings": [{"room": "Salon", "side": "back", "kind": "window"|"door" (glazed sliding door)|"garage"|"none" (no window there), "width": 4.2,
   "height": 2.4, "sill": 0.0, "floor": 0, "at": x along the facade (instead of the room's middle)}]
Parts of the house with their own fields (never write a script for these; the drawings and every 3D model show them too; only when asked for):
 "pergola": {"rect": [...] beside the wall, "height": 2.6, "material": "wood"|"metal"}, "carport": {"rect": [...], "height": 2.6},
 "chimney": {"at": [x, y] on the roof, "size": [0.6, 0.6], "above": 0.8}, "solar": {"count": 10, "tilt": 15, "faces": "front"},
 "skylights": [{"rect": [...]}] (flat roof), "garden_wall": {"path": [[x, y], ...], "height": 1.2, "material": "stone", "gate": [x0,y0,x1,y1]},
 "terrace_rail": "glass" (glass railing on roof terraces). A garage is a room named "Garaj" (one car ≥ 3.5 × 5.5 m, two ≥ 5.6 × 5.5 m) on the
 road side with a "garage" opening.
Under and through the floors (only when asked for; the drawings and every 3D model show them):
 "basement": {"height": 2.8, "rooms": [{"name": "Bodrum holü", "rect": [...]}, ...], "footprint": [[x, y], ...] (only when smaller than the
   ground floor), "lightwells": true}: its rooms tile it like a floor's, the hall holds the same "stairs" (required, even in a one-floor house),
   every room touches that hall; its walls stand under the ground floor's walls. Rooms: "Teknik oda", "Depo", "Hobi odası", "Sinema odası" …
 A lift is a room named "Asansör" (1.7 × 1.75 m) with the SAME rect on every floor and in the basement, one side on the hall.
 A gallery (double-height living room) is a room named "Galeri boşluğu" on the first floor, exactly over part of the living room and beside the
   hall: the slab is open there, a glass railing stands on the hall's side; no room above it is reached through it.
The site (from an assignment, a survey or the user's words) when a parcel is known:
 "site": {"name": "Ada 112 Parsel 7", "boundary": [[x, y], ...] (the parcel, same metres and origin as the building;
          the road on the front (-y) side), "setbacks": {"front": 5, "side": 3, "back": 3} (çekme mesafeleri) or
          "edge_setbacks": [one per boundary edge], "road": "front"|"back"|"left"|"right", "north": degrees clockwise
          from +y, "taks": 0.30, "kaks": 0.60 (emsal), "max_height": 9.50, "max_floors": 3}
 Put the building inside the setback lines; keep TAKS/KAKS/height within the limits given.
Interiors are laid out automatically (furniture plan, ceiling plan, electrical and lighting plan); to place a room's
furniture yourself: "furniture": {"<room name>": [{"item": "bed|wardrobe|desk|chair|sofa|armchair|coffee|tv|table|counter|
fridge|wc|basin|bath|shower|washer|shoe|shelf|meeting", "rect": [x0, y0, x1, y1]}, ...]} (only that room changes);
"furniture": false = no furniture; "services": false = no ceiling/electrical plans.
Modern architecture (only when the user asks for a modern / contemporary house or shows a modern reference photo;
read the photo and turn what you see into these fields):
 "style": {"facade": "modern"}                       smooth white render, slim anthracite aluminium frames
 "modern": {"glazing": "full",                       floor-to-ceiling glass panels instead of punched windows
            "overhang": 0.6–1.5, "overhang_sides": ["front","back","left","right"],   slab edges cantilevering past the walls
            "frames": ["front"], "frame_floors": [1],          white fins closing those slab edges into a picture frame
            "cladding": [{"material": "wood"|"stone"|"dark"|"white", "floors": [1], "sides": ["front","left"]}],
            "louvers": [{"sides": ["front"], "floors": [1], "span": [0.6, 1.0], "spacing": 0.12–0.2}],  vertical timber fins
            "floor": "wood"|"dark"|"none"}                   parquet in the rooms (stone tiles in wet rooms)
 "terrace": {"rect": [...], "height": 0.2, "material": "stone"|"wood"}   paved platform outside, level with the floor
 "pool": {"rect": [...], "depth": 1.2–1.8, "infinity": "front"|null, "loungers": 0–6, "deck": 1.2–2.5}  OUTSIDE the walls
 "landscape": {"tree": "birch"|"round", "trees": [[x, y, height], ...], "hedges": [[x0,y0,x1,y1], ...],
               "planters": [[x0,y0,x1,y1], ...], "path": true}      all outside the building
 "render": {"view": "eye"|"aerial"|"interior", "yaw": -60…60, "room": "Salon", "floor": 0,
            "time": "day"|"morning"|"golden"|"dusk", "interior_lights": true}
 Good modern houses, in plan first: one clear form (an L round a garden, a U round a courtyard, or a compact block with an upper box that
 stands out 1–1.5 m over the entrance), the living room open to the garden with one wide glass door ("openings"), the kitchen beside it,
 bedrooms in a wing or upstairs along a short corridor, a master bedroom with its own bath, wet rooms together, the garage by the entrance.
 Then the facade: two materials at most, big glass where the view is and calm walls elsewhere, the same line of slab edges all round.
 A typical modern villa: flat roof, glazing full on the ground floor, the upper floor a wood- or stone-clad box with
 overhang 1.0 and frames on its front, louvers over part of it; pool, trees and paths only if the user asked for them
 (a reference photo that shows them counts as asking).
Gable and hip roofs need right-angled outlines on the top floor (a curved or angled top floor gets a flat roof).
Rooms stay rectangles inside the outer walls of their floor.
Moving through it — inner doors are placed by the engine (near a corner, opening into the room, clear of the stair), from
the entrance inwards along rooms that touch; so the rooms must touch the right ones:
 every bedroom, bathroom and WC shares ≥ 1.0 m of wall with a hall, corridor or antre (name them "Hol", "Koridor",
 "Antre"), never only with a kitchen or another bedroom (an "Ebeveyn banyosu" or "Giyinme odası" beside its bedroom is
 fine); the stair stands INSIDE a hall that reaches ≥ 1.2 m beyond its first step (it starts at the low-y end, at the
 low-x end when it is longer in x), on every floor; a flat is named "Daire A …" and has its own hall touching the stair hall.
 Only when the user speaks of an inner door: "doors": [{"rooms": ["Salon", "Hol"], "kind": "door"|"double"|"sliding"|
 "opening" (no leaf)|"none" (no door between them), "width": 0.9, "into": "Salon", "floor": 0, "at": 0–1 along the wall}]
Omit "balconies" entirely when there are none; omit "stairs" only for one floor.
THE USER DESIGNS. Include ONLY what the user asked for plus what the building structurally needs (outer walls, slabs,
an entrance, windows, stairs between floors). Never add balconies, pools, gardens, fences, decorations, extra floors or
a style the user did not ask for. Anything the engine has no field for (pool, garden, fence, fireplace, car …) goes in "extras" (pool, terrace, pergola, carport, garage, chimney, garden wall, trees, hedges and planters have their own fields above) as a toolkit script placed exactly where the user said
(relative to the footprint), touching the ground or the part it sits on.
Rules: rooms tile the floor without overlapping (corridor + stairs included), real room sizes (bedroom ≥ 9 m², living ≥ 18 m²),
an apartment floor usually holds 2 flats around a central stair core; balcony positions lie on the facade and away from
the corners; colours in 0–1 linear. Return ONLY the JSON."""


def _check_modern(plan, layout, W, D) -> list[str]:
    """Pools, terraces, trees and modern-facade fields: on the ground outside the building, sensible sizes."""
    out = []
    try:
        from plugins._arch_layout import Building, inside, inset
        foot = (layout or Building(plan)).polys[0]
    except Exception:
        foot = [(-W / 2, -D / 2), (W / 2, -D / 2), (W / 2, D / 2), (-W / 2, D / 2)]
        from plugins._arch_layout import inside, inset

    def rect_of(r, what):
        try:
            x0, y0, x1, y1 = (float(v) for v in r[:4])
            return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
        except Exception:
            out.append(f"{what}: rect [x0,y0,x1,y1] olmalı.")
            return None

    def hits_building(x0, y0, x1, y1):
        grown = inset(foot, -0.05)
        pts = [(x0 + (x1 - x0) * i / 4, y0 + (y1 - y0) * j / 4) for i in range(5) for j in range(5)]
        return any(inside(grown, q) for q in pts) or any(x0 < x < x1 and y0 < y < y1 for x, y in foot)
    pool = plan.get("pool")
    if isinstance(pool, dict):
        r = rect_of(pool.get("rect") or [], "Havuz")
        if r:
            x0, y0, x1, y1 = r
            if min(x1 - x0, y1 - y0) < 1.5 or max(x1 - x0, y1 - y0) > 60:
                out.append(f"Havuz ölçüsü gerçekçi değil ({x1 - x0:.1f}×{y1 - y0:.1f} m).")
            if hits_building(x0, y0, x1, y1):
                out.append("Havuz binanın içine/altına düşüyor; havuzu binanın dışına yerleştir.")
            try:
                if not 0.6 <= float(pool.get("depth", 1.4)) <= 3.0:
                    out.append("Havuz derinliği 0.6–3.0 m olmalı.")
            except (TypeError, ValueError):
                out.append("Havuz derinliği sayı olmalı.")
            if pool.get("infinity") not in (None, False, "front", "back", "left", "right"):
                out.append("Havuz 'infinity' kenarı front/back/left/right olmalı.")
    ter = plan.get("terrace")
    if isinstance(ter, dict) and ter.get("rect"):
        r = rect_of(ter["rect"], "Dış teras")
        if r and hits_building(*r) and not isinstance(pool, dict):
            out.append("Dış teras binanın içine düşüyor; teras binanın dışında olmalı.")
    land = plan.get("landscape")
    if isinstance(land, dict):
        for t in land.get("trees") or []:
            try:
                x, y = float(t[0]), float(t[1])
            except Exception:
                out.append("Ağaç konumu [x, y] ya da [x, y, yükseklik] olmalı.")
                continue
            if inside(inset(foot, -0.8), (x, y)):
                out.append(f"Ağaç ({x}, {y}) binanın içine/duvarına düşüyor.")
        for r in land.get("hedges") or []:
            got = rect_of(r, "Çit")
            if got and hits_building(*got):
                out.append("Çit binanın içinden geçiyor.")
    m = plan.get("modern")
    if isinstance(m, dict):
        try:
            if not 0.0 <= float(m.get("overhang", 0) or 0) <= 3.0:
                out.append("Saçak/konsol çıkması (overhang) 0–3 m olmalı.")
        except (TypeError, ValueError):
            out.append("overhang sayı olmalı.")
        for lv in ([m["louvers"]] if isinstance(m.get("louvers"), dict) else (m.get("louvers") or [])):
            span = lv.get("span") if isinstance(lv, dict) else None
            if span is not None:
                try:
                    a, b = float(span[0]), float(span[1])
                    if not 0 <= a < b <= 1:
                        out.append("Jaluzi 'span' [başlangıç, bitiş] 0–1 arası ve artan olmalı.")
                except Exception:
                    out.append("Jaluzi 'span' iki sayı olmalı.")
    return out


def check_plan(plan) -> list[str]:
    """Measurable mistakes in a building plan (Turkish), before anything is built."""
    if not isinstance(plan, dict):
        return ["Plan JSON değil."]
    out = []
    try:
        # Keep the validator consistent with Building(), whose rectangular defaults are 12 × 9 m.
        # An explicit footprint below replaces these with its measured bounding-box dimensions.
        raw_w = plan.get("width", 12)
        raw_d = plan.get("depth", 9)
        W, D = float(12 if raw_w is None else raw_w), float(9 if raw_d is None else raw_d)
        floors, fh = int(plan.get("floors", 1)), float(plan.get("floor_height", 3.0))
        t = float(plan.get("wall", 0.25))
    except (TypeError, ValueError):
        return ["Ölçüler sayı değil."]
    layout = None
    if plan.get("footprint") or plan.get("floor_footprints"):
        try:
            from plugins._arch_layout import Building, area2
            layout = Building(plan)
            for k, poly in enumerate(layout.polys):
                if len(poly) < 3 or abs(area2(poly)) / 2 < 16:
                    out.append(f"{k}. katın taban çizgisi geçersiz ya da çok küçük.")
            out += [n for n in layout.notes if "taşıyor" in n]
        except Exception as exc:
            return out + [f"Taban çizgisi (footprint) okunamadı: {exc}"]
    if layout is not None:
        W, D = layout.W, layout.D
    if not (4 <= W <= 120 and 4 <= D <= 120):
        out.append(f"Taban ölçüsü gerçekçi değil ({W}×{D} m).")
    if not (1 <= floors <= 60):
        out.append(f"Kat sayısı gerçekçi değil ({floors}).")
    if not (2.5 <= fh <= 5.0):
        out.append(f"Kat yüksekliği gerçekçi değil ({fh} m).")
    lim_x, lim_y = W / 2 - t + 0.05, D / 2 - t + 0.05
    def rect_ok(r, what, floors_=None):
        try:
            x0, y0, x1, y1 = (float(v) for v in r)
        except Exception:
            out.append(f"{what}: rect [x0,y0,x1,y1] olmalı.")
            return None
        x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1))
        if layout is not None:
            from plugins._arch_layout import inset, inside
            for k in (floors_ if floors_ is not None else range(layout.floors)):
                inner = inset(layout.polys[k], t / 2)               # up to the wall's centre line
                e = min(0.3, (x1 - x0) / 4, (y1 - y0) / 4)
                if not all(inside(inner, (x, y)) for x, y in ((x0 + e, y0 + e), (x1 - e, y0 + e),
                                                                (x1 - e, y1 - e), (x0 + e, y1 - e))):
                    out.append(f"{what} {k}. katın dış duvarlarının dışına taşıyor ({[round(v, 2) for v in (x0, y0, x1, y1)]}).")
                    break
        elif x0 < -lim_x or x1 > lim_x or y0 < -lim_y or y1 > lim_y:
            out.append(f"{what} dış duvarların dışına taşıyor ({[round(v, 2) for v in (x0, y0, x1, y1)]}; iç sınır ±{W/2 - t:.2f}, ±{D/2 - t:.2f}).")
        return x0, y0, x1, y1
    own = {str(k) for k in (plan.get("floor_rooms") or {})}
    plans = {"tüm katlar": (plan.get("rooms") or [], [k for k in range(max(1, floors)) if str(k) not in own])}
    plans.update({f"{k}. kat": (v, [int(k)] if str(k).isdigit() and int(k) < max(1, floors) else None)
                  for k, v in (plan.get("floor_rooms") or {}).items()})
    for label, (rooms, on) in plans.items():
        rects = []
        for r in rooms:
            got = rect_ok(r.get("rect"), f"'{r.get('name', '?')}' ({label})", on)
            if got:
                rects.append((r.get("name", "?"), got))
        for i, (na, a) in enumerate(rects):
            for nb, b in rects[i + 1:]:
                ox = min(a[2], b[2]) - max(a[0], b[0])
                oy = min(a[3], b[3]) - max(a[1], b[1])
                if ox > 0.3 and oy > 0.3:
                    out.append(f"'{na}' ile '{nb}' üst üste biniyor ({label}).")
    st = (plan.get("stairs") or {}).get("rect")
    if floors > 1 and not st:
        out.append("Birden çok kat var ama merdiven yok.")
    if st:
        got = rect_ok(st, "Merdiven", list(range(max(1, floors) - 1)) or [0])
        if got and (got[2] - got[0] < 1.1 or got[3] - got[1] < 2.4) and (got[3] - got[1] < 1.1 or got[2] - got[0] < 2.4):
            out.append("Merdiven boşluğu çok küçük (en az 1.2 × 2.6 m).")
    site = plan.get("site")
    if isinstance(site, dict) and site.get("boundary"):
        try:
            from plugins._arch_layout import Building as _B
            for ok, text in _B(plan).site_report():
                if not ok:
                    out.append(f"Arsa: {text}.")
        except Exception as exc:
            out.append(f"Arsa sınırı (site.boundary) okunamadı: {exc}")
    bal = plan.get("balconies") or {}
    if layout is not None and bal:
        want = len(bal.get("positions") or [])
        for fl in layout.levels[int(bal.get("from_floor", 1)):]:
            got = sum(o.kind == "balcony" for w in fl.walls for o in w.openings)
            if got < want:
                out.append(f"{fl.level}. katta {want - got} balkon cepheye sığmadı (konumları cephe boyunca kontrol et).")
                break
        bal = {}
    for x in bal.get("positions") or []:
        try:
            if abs(float(x)) > (W if bal.get("side", "front") in ("front", "back") else D) / 2 - float(bal.get("width", 3.4)) / 2 - 0.3:
                out.append(f"Balkon konumu {x} cepheden taşıyor.")
        except (TypeError, ValueError):
            out.append("Balkon konumları sayı olmalı.")
    out += _check_modern(plan, layout, W, D)
    if any(plan.get(k) for k in ("pergola", "carport", "chimney", "solar", "skylights", "openings", "basement")) or re.search(r"[Aa]sans|[Gg]aleri", json.dumps([plan.get("rooms"), plan.get("floor_rooms")], ensure_ascii=False)):
        try:
            from plugins import _arch_parts
            from plugins._arch_layout import Building as _B
            built = _B(plan)
            out += _arch_parts.problems(built) + [n for n in built.notes if "sığmadı" in n and "kuranglez" not in n]
            if built.cellar:
                out += _basement_problems(built)
        except Exception as exc:
            out.append(f"Yapı öğeleri (pergola, baca, açıklık …) okunamadı: {exc}")
    win = plan.get("windows") or {}
    full = str((plan.get("modern") or {}).get("glazing", "") if isinstance(plan.get("modern"), dict) else "").lower() \
        in ("full", "floor", "tam")
    try:
        if float(win.get("width", 2.6 if full else 1.4)) > float(win.get("spacing", 3.0 if full else 3.2)) - (0.3 if full else 0.5):
            out.append("Pencere aralığı pencere genişliğine göre çok dar.")
    except (TypeError, ValueError) as _swallowed_exc:
        _swallowed(_swallowed_exc)
    return out


def _basement_problems(b) -> list[str]:
    """Basement rooms that overlap or cannot be reached, and a stair no room of it holds."""
    out, rooms = [], [(str(r.get("name", "?")), [*sorted((float(r["rect"][0]), float(r["rect"][2]))), *sorted((float(r["rect"][1]), float(r["rect"][3])))]) for r in b.cellar.rooms_of(0) if r.get("rect")]
    for i, (na, p) in enumerate(rooms):
        for nb, q in rooms[i + 1:]:
            if min(p[1], q[1]) - max(p[0], q[0]) > 0.3 and min(p[3], q[3]) - max(p[2], q[2]) > 0.3:
                out.append(f"Bodrum: '{na}' ile '{nb}' üst üste biniyor.")
    if not b.stairs:
        out.append("Bodrum var ama merdiven yok; tek katlı evde de \"stairs\" gerekir.")
    return out


def make_plan(request: str, previous: dict | None = None, problems: list[str] | None = None) -> dict:
    """A checked building plan: drafted by the model, measured, sent back until it is right."""
    from core import gemini
    lessons = lessons_prompt(request, ("tip", "fix", "recipe"), 3)
    ask = f"{PLAN_DOC}\n{lessons}\nUser request: {request}"
    if previous is not None:
        ask += (f"\n\nCurrent plan:\n{json.dumps(previous, ensure_ascii=False)}\n"
                "Revise it to fix these problems (keep what is right):\n- " + "\n- ".join(problems or []))
    plan = gemini.as_json(ask, tier=gemini.SMART)
    return _checked(request, plan)


def edit_plan(plan: dict, instruction: str) -> dict:
    """Apply the user's instruction to the building — exactly that, nothing else. Turning, mirroring and facing
    are arithmetic (_arch_transform); a model is asked only for what is left of the instruction."""
    from core import gemini
    from plugins import _arch_campus as campus
    from plugins import _arch_transform as tr
    said = campus.change(plan, instruction)                  # another block, a block moved, the distance between them: arithmetic
    if said and said[0] == "site":
        return said[1]
    if campus.is_campus(plan):
        site = plan["campus"]
        if said:                                             # inside one block only: from now on it is a kind of its own
            own = edit_plan(campus.type_of(plan, said[1]), said[2] or instruction)
            return campus.arrange({**plan, "campus": {**site, "types": {**site.get("types", {}), said[1]: own}}}, {})
        new = edit_plan(campus.base(plan), instruction)
        types = {k: edit_plan(v, instruction) for k, v in site.get("types", {}).items()}
        return campus.arrange({**new, "campus": {**site, "types": types}}, {})
    move, rest = tr.parse(instruction, plan)
    if move is not None:
        before = set(check_plan(plan))
        turned = tr.apply(plan, move)
        broken = [b for b in check_plan(turned) if b not in before]
        if broken:                                           # e.g. the long side no longer fits the setbacks
            raise ValueError(f"Bu hareketle ({move.say()}) plan şu sınıra takılıyor, binayı değiştirmedim: "
                             + "; ".join(broken[:3]))
        plan = turned
        plan["notes"] = [n for n in plan.get("notes") or [] if not str(n).startswith("Yerleşim:")] + ["Yerleşim: " + move.say()]
        print("[Mimari] " + plan["notes"][-1])
        if not rest:
            return plan
        instruction = rest
    doors = tr.door_wish(instruction, plan)                  # one inner door: arithmetic too
    if doors is not None:
        return _checked(instruction, doors, keep=plan)
    seen = tr.view_wish(instruction, plan)                   # the same building, pictured another way
    if seen is not None:
        return _checked(instruction, seen, keep=plan)
    from plugins import _arch_modern                         # a pergola, panels, a chimney, the roof's kind, the facade: no model needed
    added = _arch_modern.part_wish(instruction, plan)
    if added is not None and not [b for b in check_plan(added) if b not in check_plan(plan)]:
        return _checked(instruction, added, keep=plan)
    from plugins import _arch_simple                         # a part taken away, the pool put elsewhere, a room larger by so much: exact, and without a brain
    plain = _arch_simple.wish(instruction, plan)
    if plain is not None and not [b for b in check_plan(plain) if b not in check_plan(plan)]:
        return _checked(instruction, plain, keep=plan)
    ask = (f"{PLAN_DOC}\n\nCurrent building plan:\n{json.dumps(plan, ensure_ascii=False)}\n\n"
           f"The user says: {instruction}\n"
           "Apply exactly this change and keep EVERYTHING else identical (same sizes, rooms, names, extras, style). "
           "To remove a room, delete it from the rooms list (its walls and doors go with it); to remove balconies drop "
           "\"balconies\"; new things the engine has no field for go in \"extras\". If the instruction is a lasting "
           "decision (\"balkon olmasın\", \"çatı düz olsun\"), add it to \"user_rules\". Respect existing user_rules "
           "unless the user now says otherwise. Return the whole updated plan JSON.")
    new, back = tr.keep_the_rest(plan, gemini.as_json(ask, tier=gemini.SMART), instruction)
    if back:
        print("[Mimari] İstenmeyen değişiklik geri alındı: " + ", ".join(back))
    return _checked(instruction, new, keep=plan)


INNER_DOOR = re.compile(r"\b(?:kap[ıi]|gecis|geçiş|sürgülü|surgulu)", re.I)
OTHER_DOOR = re.compile(r"\b(?:giriş|giris|dış|dis|balkon|garaj|bahçe|bahce|bina|sokak|teras)\s*(?:nin|nın|un|ün)?\s*kapı", re.I)


def door_rule(plan, request, keep):
    """New plans get their inner doors planned; a project drawn before that keeps its doors where the user saw them,
    until the user speaks of them."""
    if isinstance(plan, dict):
        if keep is None or keep.get("door_rule") == 2 or (INNER_DOOR.search(request or "") and not OTHER_DOOR.search(request or "")):
            plan["door_rule"] = 2
            if keep is None:                                   # small high windows in bathrooms and garages: new plans only
                plan["window_rule"], plan["furnish"] = 3, 2
        else:
            plan.pop("door_rule", None)
        for key in ("window_rule", "furnish"):
            if keep is not None and keep.get(key):
                plan[key] = keep[key]
    return plan


def door_problems(plan) -> list[str]:
    """Rooms one can only reach through a bedroom or a kitchen, a stair with no floor before it."""
    try:
        from plugins._arch_layout import Building
        return list(Building(dict(plan, door_rule=2)).door_notes)
    except Exception as exc:
        print(f"[Mimari] kapılar denetlenemedi: {exc}")
        return []


def _easier_to_walk(request, plan):
    """One more look at a new plan whose rooms are awkward to reach; the better of the two is kept."""
    from core import gemini
    ways = door_problems(plan)
    if not ways:
        return plan
    try:
        better = gemini.as_json(f"{PLAN_DOC}\nUser request: {request}\nCurrent plan: {json.dumps(plan, ensure_ascii=False)}\n"
                                "The sizes are right, but one cannot move through it well:\n- " + "\n- ".join(ways[:10]) +
                                "\nMove only the walls between the rooms (keep the footprint, the floors, the rooms and their names, the style); "
                                "add a hall or a corridor where one is missing. Return ONLY the whole plan JSON.", tier=gemini.SMART)
        if isinstance(better, dict) and len(better.get("rooms") or []) >= len(plan.get("rooms") or []) - 1:
            better, _fixed = fit_site_limits(door_rule(better, request, None))
            if not check_plan(better) and len(door_problems(better)) < len(ways):
                return better
    except Exception as exc:
        print(f"[Mimari] oda geçişleri iyileştirilemedi, ilk plan kaldı: {exc}")
    return plan


def fit_site_limits(plan):
    """Numbers the parcel fixes (height, floor count) are corrected by arithmetic, not by asking the model again:
    too many floors → down to the limit; too tall → lower floor height (≥ 2.80 m), then a pitched roof becomes
    flat. Returns (plan, [what changed]). The plan is changed in place only where a limit is broken."""
    if not isinstance(plan, dict) or not isinstance(plan.get("site"), dict):
        return plan, []
    from plugins._arch_layout import Building
    site, notes = plan["site"], []
    try:
        mf = site.get("max_floors")
        if mf is not None and int(plan.get("floors", 1)) > int(mf):
            notes.append(f"kat sayısı {plan['floors']} → {int(mf)} (arsa sınırı)")
            plan["floors"] = int(mf)
            for key in ("floor_rooms", "floor_footprints"):
                if isinstance(plan.get(key), dict):
                    plan[key] = {k: v for k, v in plan[key].items() if str(k).isdigit() and int(k) < int(mf)}
            if int(mf) < 2:
                plan.pop("stairs", None)
        mh = site.get("max_height")
        if mh is None:
            return plan, notes
        limit = float(mh)
        height = Building(plan).ridge_height()
        if height <= limit + 1e-6:
            return plan, notes
        floors = max(1, int(plan.get("floors", 1)))
        fh0 = float(plan.get("floor_height", 3.0))
        MIN_FH = 2.75                                   # gross storey height a dwelling still works with

        def lower_floors(h):
            fh = float(plan.get("floor_height", 3.0))
            new = max(MIN_FH, round(fh - (h - limit) / floors - 0.005, 2))
            if new < fh:
                plan["floor_height"] = new
            return Building(plan).ridge_height()
        height = lower_floors(height)                            # keep the user's roof if lower storeys suffice
        if height > limit + 1e-6 and str((plan.get("roof") or {}).get("type", "gable")) != "flat":
            plan["floor_height"] = fh0
            plan["roof"] = {"type": "flat"}
            notes.append("çatı düz yapıldı")
            height = lower_floors(Building(plan).ridge_height())
        if float(plan.get("floor_height", fh0)) != fh0:
            notes.append(f"kat yüksekliği {fh0:.2f} → {float(plan['floor_height']):.2f} m")
        if notes:
            notes.append(f"yükseklik {height:.2f} m ≤ {limit:.2f} m")
    except Exception as exc:
        print(f"[Mimari] Arsa sınırına uydurulamadı: {exc}")
    return plan, notes


def _checked(request, plan, keep=None, words=None):
    """words: the texts whose figures of the parcel count as they are written; the request itself when there is no other material."""
    from core import gemini, parcel
    words = [request] if words is None else words
    if isinstance(plan, dict) and keep is not None:           # never lose the user's decisions or extras by accident
        rules = list(dict.fromkeys((keep.get("user_rules") or []) + (plan.get("user_rules") or [])))
        if rules:
            plan["user_rules"] = rules
    for attempt in range(3):
        for said in words if isinstance(plan, dict) else ():
            if fixed := parcel.apply(plan, said):
                print("[Mimari] Arsa, yazıldığı gibi: " + "; ".join(fixed))
                notes = plan.get("notes") if isinstance(plan.get("notes"), list) else []
                plan["notes"] = list(dict.fromkeys([*notes, "Arsa, yazıldığı gibi: " + "; ".join(fixed)]))
        plan, fixed = fit_site_limits(plan)
        if fixed:
            print("[Mimari] Arsa sınırına uydurdum: " + "; ".join(fixed))
            if isinstance(plan, dict):
                plan.setdefault("notes", []).append("Arsa sınırı: " + "; ".join(fixed))
        plan = door_rule(plan, request, keep)
        bad = check_plan(plan)
        if not bad:
            return _easier_to_walk(request, plan) if keep is None else plan
        if not isinstance(plan, dict):
            correction = ("Önceki yanıt geçerli bir bina planı JSON NESNESİ değildi. "
                          "Dizi, metin, null veya açıklama döndürme; tek bir {...} nesnesi döndür. "
                          "width ve depth alanlarını da mutlaka sayısal ver.")
        else:
            correction = "Bu plandaki ölçülebilir hataları düzelt; geçerli alanları ve kullanıcının isteklerini koru."
        prompt = (f"{PLAN_DOC}\nUser request: {request}\n{correction}\n"
                  f"Previous plan: {json.dumps(plan, ensure_ascii=False)}\n"
                  "Problems:\n- " + "\n- ".join(bad) +
                  "\nReturn ONLY one complete JSON object, not an array or markdown.")
        plan = door_rule(gemini.as_json(prompt, tier=gemini.SMART), request, keep)
    bad = check_plan(plan)
    if bad and (inside := into_walls(plan)) and not check_plan(inside):
        print("[Mimari] Odalar dış duvarların içine oranlandı: " + "; ".join(bad[:2]))
        return inside
    if bad:
        if not isinstance(plan, dict):
            raise ValueError("Şu an hiçbir beyin cevap vermedi (ücretsiz kota dolmuş ya da internet kesilmiş olabilir); hiçbir şeyi değiştirmedim. "
                             "Ayarlar → Zekâ'dan başka bir ücretsiz servis bağlarsan beklemeden sürer.")
        raise ValueError("Bina planını doğru kuramadım: " + "; ".join(bad[:3]))
    return plan


def into_walls(plan) -> dict | None:
    """The same plan with its rooms brought to the size of the building, where a model drew them on a bigger scale ("Hol" 8,75 m long in a
    house 9 m wide, 25.12.2026) and three times did not put it right. Every floor's rooms keep their places beside each other; None when
    this is not what is wrong, or when the rooms would be too far from what was drawn."""
    if not isinstance(plan, dict) or plan.get("footprint") or plan.get("floor_footprints"):
        return None
    try:
        t = float(plan.get("wall", 0.25))
        half = float(plan.get("width") or 12) / 2 - t, float(plan.get("depth") or 9) / 2 - t
        out = copy.deepcopy(plan)
        lists = [out.get("rooms") or [], *(v for v in (out.get("floor_rooms") or {}).values() if isinstance(v, list))]
        moved = 0.0
        ground = None
        for rooms in lists:
            rects = [[float(v) for v in r["rect"][:4]] for r in rooms]
            if not rects:
                continue
            low = [min(min(r[a], r[a + 2]) for r in rects) for a in (0, 1)]
            high = [max(max(r[a], r[a + 2]) for r in rects) for a in (0, 1)]
            fit = []
            for a in (0, 1):
                if low[a] >= -half[a] - 0.05 and high[a] <= half[a] + 0.05:
                    fit.append((1.0, 0.0))
                    continue
                scale = 2 * half[a] / (high[a] - low[a])
                fit.append((scale, -half[a] - low[a] * scale))
                moved = max(moved, abs(1 / scale - 1))
            for r, rect in zip(rooms, rects):
                r["rect"] = [round(v * fit[k % 2][0] + fit[k % 2][1], 2) for k, v in enumerate(rect)]
            ground = ground or fit
        if not 0.02 < moved <= 1.6:
            return None
        stairs = out.get("stairs")
        if isinstance(stairs, dict) and stairs.get("rect") and ground:            # a flight keeps its size: only its place follows the rooms
            x0, y0, x1, y1 = (float(v) for v in stairs["rect"][:4])
            for a, (lo, hi) in enumerate(((x0, x1), (y0, y1))):
                size = min(abs(hi - lo), 2 * half[a])
                mid = (lo + hi) / 2 * ground[a][0] + ground[a][1]
                mid = max(-half[a] + size / 2, min(half[a] - size / 2, mid))
                stairs["rect"][a], stairs["rect"][a + 2] = round(mid - size / 2, 2), round(mid + size / 2, 2)
        out.setdefault("notes", []).append("Model odaları binadan büyük çizmişti; yerleri aynı kalarak dış duvarların içine oranladım. Oda ölçülerine bir bak.")
        return out
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
        return None


def fix_extra(plan: dict, name: str, error: str) -> dict:
    """One of the user's extras (pool, garden …) failed in Blender: fix its script, keep the rest."""
    from core import gemini
    extras = plan.get("extras") or []
    for ex in extras:
        if ex.get("name") == name:
            ex["code"] = clean_code(gemini.text(
                f"{KNOWLEDGE}\n{KIT_DOC}\nThis Blender script for '{name}' (part of a building, ground z = 0, building "
                f"centred on the origin, {plan.get('width')}×{plan.get('depth')} m) failed:\n{ex.get('code', '')}\n"
                f"Error:\n{error[-2500:]}\nReturn only the corrected script (no clear(), no studio()).",
                tier=gemini.SMART) or ex.get("code", ""))
    return plan


LOOK = """You are FRIDAY's eye, checking its own Blender work. The image shows the scene from up to four sides
(scene camera / front / three-quarter / side / top). The user asked for: {request}
Measured geometry problems: {issues}
The user's own decisions (they are the designer — never contradict them, never suggest features they did not ask
for, never judge taste): {rules}
Judge the EXECUTION like a demanding 3D artist: broken or floating parts, gaps, parts through each other, wrong
proportions for what was asked, missing things the user asked for, unrealistic materials. Return JSON:
{{"subject_ok": true|false (is it clearly the requested thing?),
  "score": 0-10 (10 = indistinguishable from a real, well-made product; 6 = clearly right but plain; <5 = wrong/broken),
  "problems": ["concrete fixes in Turkish, with parts and directions — e.g. 'Ayaklar tablanın altına değmiyor: 4 ayağı
   tablanın köşelerinden 6 cm içeriye ve tabla altına taşı', 'Ayaklar arasına kuşak (apron) yok', 'Malzeme düz gri'"]}}
At most 8 problems, most important first."""


def look(sheet_png: bytes, request: str, issues: list[str], rules: list[str] | None = None) -> dict:
    """Show the picture of the scene to the model; get a score and what to fix."""
    from core import gemini
    try:
        from google.genai import types
        part = types.Part.from_bytes(data=sheet_png, mime_type="image/png")
    except Exception:
        return {}
    verdict = gemini.as_json([LOOK.format(request=request, issues="; ".join(issues) or "yok",
                                          rules="; ".join(rules or []) or "yok"), part], tier=gemini.SMART)
    if not isinstance(verdict, dict) or "score" not in verdict:
        return {}
    try:
        verdict["score"] = float(verdict["score"])
    except (TypeError, ValueError):
        return {}
    verdict["problems"] = [str(p) for p in (verdict.get("problems") or [])][:8]
    return verdict


def run_with_fixes(request: str, scene: dict, version: str, execute, log=print) -> tuple[str, int]:
    """execute(code) runs a script in Blender and raises ValueError(traceback) on failure.
    Returns (working code, tries). Learns the script — and every error it got past."""
    code, error, errors = "", "", []
    for attempt in range(1, MAX_TRIES + 1):
        code = write_script(request, scene, version, code, error)
        why = check_code(code)
        try:
            if why:
                raise ValueError(why)
            execute(code)
        except ValueError as exc:
            error = str(exc)
            errors.append(error)
            log(f"[Blender] Deneme {attempt} hata verdi: {error.strip().splitlines()[-1][:200] if error.strip() else error}")
            continue
        remember("script", request, code)
        for e in errors:                                         # what went wrong, and the code that got past it
            last = e.strip().splitlines()[-1] if e.strip() else e
            remember("fix", request, code[:3000], last)
        return code, attempt
    raise ValueError(f"{MAX_TRIES} denemede çalışan bir Blender betiği yazamadım. Son hata: "
                     f"{error.strip().splitlines()[-1][:300] if error.strip() else error}")
