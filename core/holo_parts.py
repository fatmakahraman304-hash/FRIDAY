"""The real parts of a 3D model that is one single skin.

    find(path, out, log, n)         -> (out, how many, who)    the same model, its textures kept, divided into the parts that were found
    craft(picture, out, n, log)     -> (out, how many, who)    a picture → a model that is made of whole, separate parts from the start

Who does it: FRIDAY herself, on this computer, from the shape (core/holo_split.py): no key, no quota, a few seconds. Only where the shape
shows no parts the open Spaces are asked (01.01.2027 both SegviGen and PartCrafter were switched off by their owners): SegviGen (MIT) finds parts anywhere; Tencent's Hunyuan3D-Part only when the user has accepted its terms, because its
licence does not hold in the EU, the UK and South Korea. PartCrafter (MIT) makes a model in parts.

What a Space returns is only read for WHERE the parts are. The user's own triangles, textures and names are divided by it, so a Space
that simplifies, turns or rescales the model does not spoil it.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from core import holo_glb
from core.swallowed import note as _swallowed

FINDERS = ("fenghora/SegviGen", "tencent/Hunyuan3D-Part")
MAKER = "alexnasa/PartCrafter"
GRID, MOST = 80, 48                                                     # places along each side that remember a part; parts at most
_KIND = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


# ── reading ──────────────────────────────────────────────────────────────────
def _numbers(doc: dict, binary: bytes, index: int) -> np.ndarray:
    a = doc["accessors"][index]
    if "sparse" in a or "bufferView" not in a:
        raise ValueError("Bu modelin dosyası bölünemeyen bir biçimde kaydedilmiş.")
    v, kind, wide = doc["bufferViews"][a["bufferView"]], np.dtype(_KIND[a["componentType"]]), _WIDE[a["type"]]
    at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or kind.itemsize * wide
    need = step * (a["count"] - 1) + kind.itemsize * wide if a["count"] else 0
    if at < 0 or at + need > len(binary):
        raise ValueError("Model dosyası bozuk.")
    raw = np.frombuffer(binary, np.uint8, need, at)
    if step == kind.itemsize * wide:
        return raw.view(kind).reshape(-1, wide)
    rows = np.lib.stride_tricks.as_strided(raw, (a["count"], kind.itemsize * wide), (step, 1))
    return rows.copy().view(kind).reshape(-1, wide)


def _matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    m = np.eye(4)
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(node.get("scale", [1, 1, 1]))
    m[:3, 3] = node.get("translation", [0, 0, 0])
    return m


def _pieces(doc: dict, binary: bytes) -> list[dict]:
    """Every drawn primitive, where it stands: {"prim", "world", "points" (in the room), "faces", "mesh" (which one of the scene)}."""
    out, nodes, seen, stand = [], doc.get("nodes") or [], 0, {}
    scene = (doc.get("scenes") or [{"nodes": range(len(nodes))}])[doc.get("scene", 0)]
    todo = [(int(i), np.eye(4), 0) for i in reversed(list(scene.get("nodes") or []))]
    while todo:
        i, above, deep = todo.pop()
        node = nodes[i]
        world = stand[i] = above @ _matrix(node)
        if deep < 64:
            todo += [(int(c), world, deep + 1) for c in reversed(node.get("children") or [])]
        if "mesh" not in node:
            continue
        bones = node.get("skin")
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            pos = _numbers(doc, binary, prim["attributes"]["POSITION"]).astype(float)
            faces = (_numbers(doc, binary, prim["indices"]).ravel() if "indices" in prim else np.arange(len(pos))).astype(np.int64)
            faces = faces[:len(faces) // 3 * 3].reshape(-1, 3)
            if len(faces) and faces.max() < len(pos):
                out.append({"prim": prim, "world": world, "points": pos @ world[:3, :3].T + world[:3, 3], "faces": faces, "mesh": seen, "skin": bones})
        seen += 1
    if not out:
        raise ValueError("Modelde bölünecek bir yüzey yok.")
    for p in out:
        if p["skin"] is not None:
            _posed(doc, binary, p, stand)
    return out


def _posed(doc: dict, binary: bytes, p: dict, stand: dict) -> None:
    """A surface that hangs on bones, as it stands at rest: from here on it is an ordinary one."""
    at, skin = p["prim"]["attributes"], doc["skins"][p["skin"]]
    if "JOINTS_0" not in at or "WEIGHTS_0" not in at:
        return
    joints = np.array([stand.get(int(j), np.eye(4)) for j in skin["joints"]])
    if "inverseBindMatrices" in skin:
        joints = joints @ _numbers(doc, binary, skin["inverseBindMatrices"]).astype(float).reshape(-1, 4, 4).transpose(0, 2, 1)
    pos = _numbers(doc, binary, at["POSITION"]).astype(float)
    blend = np.zeros((len(pos), 4, 4))
    for k in range(8):
        if f"JOINTS_{k}" not in at or f"WEIGHTS_{k}" not in at:
            break
        w = _numbers(doc, binary, at[f"WEIGHTS_{k}"]).astype(float)
        if doc["accessors"][at[f"WEIGHTS_{k}"]]["componentType"] != 5126:
            w /= 255 if doc["accessors"][at[f"WEIGHTS_{k}"]]["componentType"] == 5121 else 65535
        which = np.clip(_numbers(doc, binary, at[f"JOINTS_{k}"]).astype(np.int64), 0, len(joints) - 1)
        for c in range(4):
            blend += joints[which[:, c]] * w[:, c, None, None]
    total = blend[:, 3, 3]
    blend[total < 1e-6] = np.eye(4)
    blend /= np.where(total < 1e-6, 1, total)[:, None, None]
    p["points"] = (blend[:, :3, :3] @ pos[:, :, None])[:, :, 0] + blend[:, :3, 3]
    p["world"], p["blend"] = np.eye(4), blend[:, :3, :3]


def _labels(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """(triangles in the room, the part of each) as a Space returned them: separate meshes, or one mesh in many colours."""
    doc, binary = holo_glb._chunks(holo_glb.settle(path, path.with_name(path.stem + "-temiz.glb")).read_bytes())
    pieces = _pieces(doc, binary)
    corners = np.concatenate([p["points"][p["faces"]] for p in pieces])
    if len({(p["mesh"], id(p["prim"])) for p in pieces}) > 1:
        return corners, np.concatenate([np.full(len(p["faces"]), i) for i, p in enumerate(pieces)])
    p = pieces[0]
    if "COLOR_0" not in p["prim"]["attributes"]:
        raise ValueError("parça bilgisi dönmedi")
    colour = _numbers(doc, binary, p["prim"]["attributes"]["COLOR_0"])[:, :3][p["faces"][:, 0]]
    colour = (colour * 255).round() if colour.dtype == np.float32 else colour / (257 if colour.dtype == np.uint16 else 1)
    return corners, np.unique(np.asarray(colour).round().astype(np.int64) @ np.array([65536, 256, 1]), return_inverse=True)[1].ravel()


# ── from their model to ours ─────────────────────────────────────────────────
def _unit(points: np.ndarray, low, big) -> np.ndarray:
    return (points - low) / big


def _turns():
    """The ways a Space may have turned a model: which axis is up, and which way it faces."""
    quarter = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]])
    for up in (np.eye(3), np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]), np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])):
        r = up
        for _ in range(4):
            yield r
            r = quarter @ r


def _samples(corners: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Points spread evenly over the surface, and the triangle of each: a big flat triangle counts as much as many small ones."""
    rng = np.random.default_rng(7)
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    if not area.sum() > 0:
        raise ValueError("parçaların yüzeyi yok")
    face = rng.choice(len(corners), n, p=area / area.sum())
    a, b = rng.random((2, n))
    a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
    t = corners[face]
    return t[:, 0] + (t[:, 1] - t[:, 0]) * a[:, None] + (t[:, 2] - t[:, 0]) * b[:, None], face


def _cells(unit: np.ndarray) -> np.ndarray:
    c = np.clip((unit * (GRID - 1)).round().astype(np.int64), 0, GRID - 1)
    return c[:, 0] * GRID * GRID + c[:, 1] * GRID + c[:, 2]


def carry(ours: np.ndarray, theirs: np.ndarray, part: np.ndarray) -> np.ndarray:
    """The part of each of our triangles, taken from the nearest place of their model. ValueError when the two are not the same thing."""
    pts, face = _samples(theirs, 260_000)
    which = part[face]
    names, counts = np.unique(which, return_counts=True)
    keep = names[np.argsort(-counts)][:MOST]
    keep = keep[np.isin(keep, names[counts > len(which) * .002])]
    good = np.isin(which, keep)
    pts, which = pts[good], which[good]
    low, high = ours.reshape(-1, 3).min(0), ours.reshape(-1, 3).max(0)
    big = max((high - low).max(), 1e-12)
    look = _unit(_samples(ours, 40_000)[0], low, big)
    best = (-1.0, None)
    for r in _turns():
        q = pts @ r.T
        a, b = q.min(0), q.max(0)
        u = _unit(q, a, max((b - a).max(), 1e-12))
        full = np.zeros(GRID ** 3, bool)
        full[_cells(u)] = True
        near = full.reshape((GRID,) * 3)
        for axis in range(3):                                           # one cell of slack on every side
            wide = near.copy()
            wide[(slice(None),) * axis + (slice(1, None),)] |= near[(slice(None),) * axis + (slice(None, -1),)]
            wide[(slice(None),) * axis + (slice(None, -1),)] |= near[(slice(None),) * axis + (slice(1, None),)]
            near = wide
        hit = near.ravel()[_cells(look)].mean()
        if hit > best[0] + .01:
            best = (hit, u)
    if best[0] < .6:
        raise ValueError("dönen model seninkine benzemiyor")
    cell = _cells(best[1])
    code, many = np.unique(cell * 4096 + np.searchsorted(np.sort(keep), which), return_counts=True)
    order = np.argsort(many, kind="stable")                             # the part with most points in a cell is written last and stays
    grid = np.full(GRID ** 3, -1, np.int64)
    grid[code[order] // 4096] = code[order] % 4096
    grid = grid.reshape((GRID,) * 3)
    for _ in range(GRID):                                               # empty places take the part beside them
        empty = grid < 0
        if not empty.any():
            break
        new = grid.copy()
        for axis in range(3):
            for d in (1, -1):
                side = np.full_like(grid, -1)
                to, of = [slice(None)] * 3, [slice(None)] * 3
                to[axis], of[axis] = (slice(1, None), slice(None, -1)) if d == 1 else (slice(None, -1), slice(1, None))
                side[tuple(to)] = grid[tuple(of)]
                take = empty & (new < 0) & (side >= 0)
                new[take] = side[take]
        grid = new
    return grid.ravel()[_cells(_unit(ours.mean(1), low, big))]


def _bodies(corners: np.ndarray) -> np.ndarray:
    """Which triangles hang together (they share a corner's place): one number for each closed body."""
    low = corners.reshape(-1, 3).min(0)
    step = max(float((corners.reshape(-1, 3).max(0) - low).max()) * 1e-5, 1e-12)
    corner = np.unique(((corners.reshape(-1, 3) - low) / step).round().astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
    head = np.arange(corner.max() + 1)
    for _ in range(200):
        least = head[corner].min(1)
        new = head.copy()
        for k in range(3):
            np.minimum.at(new, corner[:, k], least)
            np.minimum.at(new, head[corner[:, k]], least)
        new = new[new]
        if (new == head).all():
            break
        head = new
    return np.unique(head[corner[:, 0]], return_inverse=True)[1].ravel()


def settled(corners: np.ndarray, part: np.ndarray) -> np.ndarray:
    """A body that lies almost wholly in one part belongs to it wholly: where two parts touch, no triangle changes sides."""
    body = _bodies(corners)
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) + 1e-30
    many = int(part.max()) + 1
    code, at = np.unique(body * many + part, return_inverse=True)
    weight = np.bincount(at.ravel(), area)
    total = np.bincount(body, area)
    order = np.argsort(weight, kind="stable")
    main, share = np.zeros(len(total), np.int64), np.zeros(len(total))
    main[code[order] // many], share[code[order] // many] = code[order] % many, weight[order]
    sure = share >= total * .66
    return np.where(sure[body], main[body], part)


def divide(doc: dict, binary: bytes, pieces: list[dict], part: np.ndarray, out: Path) -> int:
    """Writes the model again, every part a node of its own; materials, pictures and every number of the surface are kept."""
    whole = bytearray()
    new = {k: v for k, v in doc.items() if k in ("asset", "materials", "textures", "samplers", "extensionsUsed", "extensionsRequired")}
    new.update(bufferViews=[], accessors=[], meshes=[], nodes=[], images=[])

    def put(data: bytes, **more) -> int:
        whole.extend(b"\0" * (-len(whole) % 4))
        new["bufferViews"].append({"buffer": 0, "byteOffset": len(whole), "byteLength": len(data), **more})
        whole.extend(data)
        return len(new["bufferViews"]) - 1
    for img in doc.get("images") or []:
        if "bufferView" in img:
            v = doc["bufferViews"][img["bufferView"]]
            img = {**img, "bufferView": put(binary[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])}
        new["images"].append(img)
    names = {}
    rows = [(p, part[s:s + len(p["faces"])]) for p, s in zip(pieces, np.cumsum([0] + [len(p["faces"]) for p in pieces[:-1]]))]
    order = [int(k) for k in np.unique(part)[np.argsort(-np.unique(part, return_counts=True)[1])]]
    for n, k in enumerate(order):
        names[k] = n + 1
        for p, own in rows:
            faces = p["faces"][own == k]
            if not len(faces):
                continue
            used, idx = np.unique(faces, return_inverse=True)
            prim = {**{x: y for x, y in p["prim"].items() if x in ("material", "extensions")}, "attributes": {}}
            for name, at in p["prim"]["attributes"].items():
                if name.startswith(("JOINTS", "WEIGHTS")) or name == "TANGENT" and "blend" in p:
                    continue
                a, v = doc["accessors"][at], _numbers(doc, binary, at)[used]
                if "blend" in p and name in ("POSITION", "NORMAL"):
                    v = p["points"][used] if name == "POSITION" else (p["blend"][used] @ v.astype(float)[:, :, None])[:, :, 0]
                    v = (v if name == "POSITION" else v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)).astype("<f4")
                    a = {"componentType": 5126, "type": "VEC3"}
                pad = -v.dtype.itemsize * v.shape[1] % 4                 # glTF wants every vertex on a boundary of four bytes
                raw = np.ascontiguousarray(v).view(np.uint8).reshape(len(v), -1)
                raw = np.pad(raw, ((0, 0), (0, pad))) if pad else raw
                acc = {"bufferView": put(raw.tobytes(), target=34962, **({"byteStride": raw.shape[1]} if pad else {})), "componentType": a["componentType"], "count": len(v), "type": a["type"], **({"normalized": True} if a.get("normalized") else {})}
                if name == "POSITION":
                    acc.update(min=[float(x) for x in v.min(0)], max=[float(x) for x in v.max(0)])
                new["accessors"].append(acc)
                prim["attributes"][name] = len(new["accessors"]) - 1
            new["accessors"].append({"bufferView": put(idx.astype(np.uint32).tobytes(), target=34963), "componentType": 5125, "count": len(idx.ravel()), "type": "SCALAR"})
            prim["indices"] = len(new["accessors"]) - 1
            new["meshes"].append({"primitives": [prim]})
            new["nodes"].append({"name": f"Parça {n + 1}", "mesh": len(new["meshes"]) - 1, "matrix": [float(x) for x in p["world"].T.ravel()], "extras": {"part": n + 1}})
    new.update(scenes=[{"nodes": list(range(len(new["nodes"])))}], scene=0)
    holo_glb.write({k: v for k, v in new.items() if v or k == "scene"}, whole, out)
    return len(names)


# ── the Spaces ───────────────────────────────────────────────────────────────
def hunyuan_allowed() -> bool:
    from core.holo_model import tencent_allowed
    return tencent_allowed()


def _call(client, api: str, **known):
    """One step of a Space. Its own defaults are used for what is not given; a changed Space says so instead of getting nonsense."""
    ends = (client.view_api(print_info=False, return_format="dict") or {}).get("named_endpoints") or {}
    if api not in ends:
        raise RuntimeError(f"Space değişmiş, {api} adımı yok")
    args = {}
    for i, p in enumerate(ends[api].get("parameters") or []):
        name = p.get("parameter_name") or f"param_{i}"
        if name in known:
            args[name] = known[name]
        elif not p.get("parameter_has_default"):
            raise RuntimeError(f"Space değişmiş, “{p.get('label') or name}” istiyor")
    return client.predict(**args, api_name=api)


def _model_file(value) -> Path:
    from core.holo_model import _file
    path = _file(value)
    if not path or Path(path).suffix.lower() not in (".glb", ".gltf"):
        raise RuntimeError("model dosyası dönmedi")
    return Path(path)


def _segvigen(client, path: Path, log):
    from gradio_client import handle_file
    log("SegviGen modeli inceliyor; kuyruk varsa birkaç dakika sürebilir…")
    file = handle_file(str(path))
    _call(client, "/run_seg", glb_in=file, map_mode="Generate (Use FLUX.2 to generate segmentation map)", img_in=None)
    log("Parçalar birbirinden ayrılıyor…")
    return _model_file(_call(client, "/run_refine_segmentation"))


def _hunyuan(client, path: Path, log):
    from gradio_client import handle_file
    log("Hunyuan3D-Part modeli inceliyor; kuyruk varsa birkaç dakika sürebilir…")
    return _model_file(_call(client, "/segment", mesh_path=handle_file(str(path))))


def _token() -> str:
    from core import holo_model
    return holo_model.working_token()


def find(path, out, log=print, n: int = 0, ask: bool = False) -> tuple[Path, int, str]:
    """n: how many parts are wanted (0: as many as there are). ask: straight to the Spaces, without looking at the shape first."""
    from core import holo_model, holo_split
    path, out = Path(path), Path(out)
    doc, binary = holo_glb._chunks(path.read_bytes())
    pieces = _pieces(doc, binary)
    ours = np.concatenate([p["points"][p["faces"]] for p in pieces])
    if not ask:
        log("Parçalarını bilgisayarında arıyorum…")
        mine = holo_split.parts(ours, max(0, min(MOST, int(n or 0))))
        if len(np.unique(mine)) > 1:
            return out, divide(doc, binary, pieces, mine, out), "FRIDAY"
        log("Şeklinden ayrı parça çıkmadı; yapay zekâya soruyorum…")
    reasons, key = [], _token()
    for space, way in zip(FINDERS, (_segvigen, _hunyuan)):
        if space.startswith("tencent/") and not hunyuan_allowed():
            continue
        try:
            log("Model Hugging Face'e gönderiliyor…")
            theirs, part = _labels(way(holo_model._client(space, key), path, log))
            log("Bulunan parçalar modeline işleniyor…")
            mine = settled(ours, carry(ours, theirs, part))
            if len(np.unique(mine)) < 2:
                raise ValueError("tek parça buldu")
            return out, divide(doc, binary, pieces, mine, out), space.split("/")[1]
        except Exception as exc:                          # this Space is away or found nothing: the next one
            _swallowed(exc)
            reasons.append(f"{space.split('/')[1]}: {holo_model.why(exc)}")
            log(reasons[-1])
    raise RuntimeError("Parçalarını bulamadım. " + " · ".join(reasons))


def craft(picture, out, n: int = 8, log=print) -> tuple[Path, int, str]:
    from gradio_client import handle_file

    from core import holo_model
    client, out = holo_model._client(MAKER, _token()), Path(out)
    log("PartCrafter parçaları ayrı ayrı üretiyor; kuyruk varsa birkaç dakika sürebilir…")
    try:
        made = _model_file(_call(client, "/run_partcrafter", image_path=handle_file(str(picture)), num_parts=max(2, min(16, int(n)))))
        doc, binary = holo_glb._chunks(holo_glb.settle(made, out.with_name(out.stem + "-ham.glb")).read_bytes())
    except Exception as exc:
        raise RuntimeError(f"PartCrafter yapamadı: {holo_model.why(exc)}") from exc
    finally:
        out.with_name(out.stem + "-ham.glb").unlink(missing_ok=True)
    pieces = _pieces(doc, binary)
    _corners, part = _labels(made)
    for p in pieces:                                                    # its colours only tell the parts apart
        p["prim"] = {**p["prim"], "attributes": {k: v for k, v in p["prim"]["attributes"].items() if not k.startswith("COLOR")}}
        p["prim"].pop("material", None)
    return out, divide(doc, binary, pieces, part, out), "PartCrafter"


# ── names ────────────────────────────────────────────────────────────────────
def names(title: str, picture, count: int, bare: bool = False) -> list[dict]:
    """[{"n", "name", "info", "mat"?}] for the numbered parts in the picture. What is not recognised is left out, not invented."""
    from core import gemini
    from core.holo_blueprint import LOOKS, _words
    raw = gemini.as_json([f"The picture shows a 3D model of {title!r}, taken apart, from the front and from behind. Its parts carry numbers. Say what the numbered parts are.\n"
                          'Answer ONE JSON object: {"parts": [{"n": number, "name": its real name in Turkish, 1-4 words, "info": what it does, one short Turkish sentence'
                          + (f', "mat": what it is made of, one of: {", ".join(LOOKS)}' if bare else "") + "}]}\n"
                          "Leave out every part you do not recognise. Two of the same kind: add what tells them apart (sol, sağ, ön, arka).", picture], tier=gemini.SMART, timeout_ms=60_000)
    out, seen = [], set()
    for p in (raw.get("parts") if isinstance(raw, dict) else None) or []:
        try:
            n, name = int(p["n"]), _words(p.get("name"), 48)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if not 1 <= n <= count or n in seen or not name:
            continue
        seen.add(n)
        out.append({"n": n, "name": name, "info": _words(p.get("info"), 220), **({"mat": p["mat"]} if bare and p.get("mat") in LOOKS else {})})
    return out

