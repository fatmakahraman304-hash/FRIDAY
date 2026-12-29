"""The 3D model as a DXF for AutoCAD: every material on its own layer, every kind of block once as an AutoCAD block and set down where it
stands, and the project's perspectives saved as named views (AutoCAD: Görünüm / VIEW)."""
import math
from pathlib import Path

from core import arch_drawings as ad
from core import arch_exchange as ax
from core import arch_model as am
from plugins import _arch_campus as campus
from plugins._arch_layout import triangulate

_g = ad._g


def aci(rgb) -> int:
    """AutoCAD's colour number nearest to a colour."""
    want = [max(0.0, min(1.0, v)) ** (1 / 1.6) * 255 for v in rgb]
    best = (1e9, 7)
    for i, grey in zip(range(250, 256), (51, 91, 132, 173, 214, 250)):
        best = min(best, (sum((grey - w) ** 2 for w in want), i))
    for i in range(10, 250):
        top = (255, 165, 127, 76, 38)[i % 10 // 2]
        low = top / 2 if i % 2 else 0.0
        h = (i // 10 - 1) * 15 / 60
        rise = lambda k: max(0.0, min(1.0, abs((h + k) % 6 - 3) - 1))              # noqa: E731
        best = min(best, (sum((low + (top - low) * rise(k) - w) ** 2 for k, w in zip((0, 4, 2), want)), i))
    return best[1]


def _face(layer, pts, hide=0):
    """A 3DFACE; hide: which of its edges are not drawn (1, 2, 4, 8)."""
    q = list(pts) + [pts[-1]] * (4 - len(pts))
    return _g(0, "3DFACE") + _g(8, layer) + "".join(_g(10 + k, p[0]) + _g(20 + k, p[1]) + _g(30 + k, p[2]) for k, p in enumerate(q)) + (_g(70, hide) if hide else "")


def _cap(layer, ring, z):
    if len(ring) <= 4:
        return _face(layer, [(x, y, z) for x, y in ring])
    n, out = len(ring), ""
    at = {p: i for i, p in enumerate(ring)}
    for t in triangulate(ring):                                                    # the cuts of the triangles stay unseen
        i = [at[p] for p in t]
        hide = sum(bit for bit, (a, b) in zip((1, 2, 8), ((i[0], i[1]), (i[1], i[2]), (i[2], i[0]))) if (b - a) % n not in (1, n - 1))
        out += _face(layer, [(x, y, z) for x, y in t], hide)
    return out


def entities(solids, faces) -> str:
    out = []
    for kind, _n, poly, z0, h in solids:
        ring = ax._ccw([tuple(p) for p in poly])
        z1 = z0 + h
        out += [_cap(kind, ring, z1), _cap(kind, ring, z0)]
        out += [_face(kind, [(*p, z0), (*q, z0), (*q, z1), (*p, z1)]) for p, q in zip(ring, ring[1:] + ring[:1])]
    for kind, _n, pts in faces:
        if len(pts) <= 4:
            out.append(_face(kind, pts))
        else:
            out += [_face(kind, [pts[0], pts[i], pts[i + 1]]) for i in range(1, len(pts) - 1)]
    return "".join(out)


ASCII = str.maketrans("ÇĞİÖŞÜçğıöşü ", "CGIOSUcgiosu_")


def saved_views(plan) -> list[tuple[str, object]]:
    """[(name, camera)] of the views that look at the whole project."""
    from core import arch_perspective as ap
    return [(t.translate(ASCII), ap._model(plan, t)[1]) for t in ap.views(plan)
            if (t.startswith("SİTE") if campus.is_campus(plan) else "3B PLANI" not in t and "KESİT" not in t)]


def _view(name, cam, box):
    dist = math.dist(cam.eye, cam.target)
    wide = math.dist(box[:3], box[3:]) * 1.1 if cam.flat else 2 * dist * math.tan(math.radians(cam.fov) / 2)
    away = [cam.eye[i] - cam.target[i] for i in range(3)]
    lens = 21 / math.tan(math.radians(cam.fov) / 2)
    return (_g(0, "VIEW") + _g(2, name) + _g(70, 0) + _g(40, wide * 0.7) + _g(10, 0.0) + _g(20, 0.0) + _g(41, wide) + "".join(_g(11 + 10 * i, float(v)) for i, v in enumerate(away))
            + "".join(_g(12 + 10 * i, float(v)) for i, v in enumerate(cam.target)) + _g(42, lens) + _g(43, 0.0) + _g(44, 0.0) + _g(50, 0.0) + _g(71, 0 if cam.flat else 1))


def write(plan: dict, path: Path) -> Path:
    look = am.colours(plan)
    solids, faces = am.scene(plan, inside=True)
    box = am.bounds(solids, faces, ())
    used = sorted({s[0] for s in solids} | {f[0] for f in faces})
    s = _g(0, "SECTION") + _g(2, "HEADER") + _g(9, "$ACADVER") + _g(1, "AC1009") + _g(9, "$DWGCODEPAGE") + _g(3, "ANSI_1254")
    s += _g(9, "$INSBASE") + _g(10, 0.0) + _g(20, 0.0) + _g(30, 0.0)
    for k, i in (("$EXTMIN", 0), ("$EXTMAX", 3)):
        s += _g(9, k) + "".join(_g(10 + 10 * j, float(box[i + j])) for j in range(3))
    s += _g(9, "$LUNITS") + _g(70, 2) + _g(9, "$LUPREC") + _g(70, 2) + _g(0, "ENDSEC") + _g(0, "SECTION") + _g(2, "TABLES")
    mid = [(box[i] + box[i + 3]) / 2 for i in range(3)]
    size = math.dist(box[:3], box[3:])
    s += _g(0, "TABLE") + _g(2, "VPORT") + _g(70, 1) + _g(0, "VPORT") + _g(2, "*ACTIVE") + _g(70, 0) + _g(10, 0.0) + _g(20, 0.0) + _g(11, 1.0) + _g(21, 1.0)      # opens on the south-east isometric
    s += _g(12, 0.0) + _g(22, 0.0) + _g(13, 0.0) + _g(23, 0.0) + _g(14, 1.0) + _g(24, 1.0) + _g(15, 1.0) + _g(25, 1.0) + _g(16, 1.0) + _g(26, -1.0) + _g(36, 1.0)
    s += _g(17, mid[0]) + _g(27, mid[1]) + _g(37, mid[2]) + _g(40, size * 0.75) + _g(41, 1.8) + _g(42, 50.0) + _g(43, 0.0) + _g(44, 0.0) + _g(50, 0.0) + _g(51, 0.0)
    s += _g(71, 0) + _g(72, 100) + _g(73, 1) + _g(74, 1) + _g(75, 0) + _g(76, 0) + _g(77, 0) + _g(78, 0) + _g(0, "ENDTAB")
    s += _g(0, "TABLE") + _g(2, "LTYPE") + _g(70, 1) + _g(0, "LTYPE") + _g(2, "CONTINUOUS") + _g(70, 0) + _g(3, "Solid line") + _g(72, 65) + _g(73, 0) + _g(40, 0.0) + _g(0, "ENDTAB")
    s += _g(0, "TABLE") + _g(2, "LAYER") + _g(70, len(used) + 1) + _g(0, "LAYER") + _g(2, "0") + _g(70, 0) + _g(62, 7) + _g(6, "CONTINUOUS")
    s += "".join(_g(0, "LAYER") + _g(2, k) + _g(70, 0) + _g(62, aci(look[k])) + _g(6, "CONTINUOUS") for k in used) + _g(0, "ENDTAB")
    rows = saved_views(plan)
    s += _g(0, "TABLE") + _g(2, "VIEW") + _g(70, len(rows)) + "".join(_view(n, c, box) for n, c in rows) + _g(0, "ENDTAB") + _g(0, "ENDSEC")
    if campus.is_campus(plan):
        blocks = body = ""
        for own, group in campus.kinds(plan):
            name = "BLOK_" + "_".join(b["name"] for b in group)
            blocks += _g(0, "BLOCK") + _g(8, "0") + _g(2, name) + _g(70, 0) + _g(10, 0.0) + _g(20, 0.0) + _g(30, 0.0) + _g(3, name) + _g(1, "") + entities(*am.building(own)) + _g(0, "ENDBLK") + _g(8, "0")
            body += "".join(_g(0, "INSERT") + _g(8, "0") + _g(2, name) + _g(10, float(b["at"][0])) + _g(20, float(b["at"][1])) + _g(30, 0.0) + _g(50, float(b["turn"])) for b in group)
        s += _g(0, "SECTION") + _g(2, "BLOCKS") + blocks + _g(0, "ENDSEC")
        body += entities(campus.solids(plan), [])
    else:
        body = entities(*am.building(plan))
    s += _g(0, "SECTION") + _g(2, "ENTITIES") + body + _g(0, "ENDSEC") + _g(0, "EOF")
    Path(path).write_bytes(ad._ansi(s))
    return Path(path)
