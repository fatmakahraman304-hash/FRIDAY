"""The whole project as solids and faces in world metres: the building, or every block of a site with its roads and garden.

One list for the perspectives, the 3D DXF and AutoCAD, so what is seen in one program is what stands in the others."""
import math
from functools import lru_cache
import json

from core import arch_exchange as ax
from plugins import _arch_campus as campus

INSIDE = {"IC_DUVAR", "MOBILYA", "SIHHI", "ELEKTRIK", "KUMAS"}


@lru_cache(maxsize=6)
def _own(text: str):
    e = ax.elements(json.loads(text))
    faces = [(kind, "Çatı" if kind == "CATI" else "Kalkan duvar", q) for kind, q in ax.roof_faces(e)]
    faces += [(kind, name, list(q)) for kind, name, fs in ax._tilted(e) for q in fs]
    return ax._solids_by_kind(e), [f for f in faces if len(f[2]) > 2]


def building(plan: dict):
    """([(kind, name, outline, z0, h)], [(kind, name, points)]) of one building about its own origin."""
    return _own(json.dumps(campus.base(plan), sort_keys=True, ensure_ascii=False))


def scene(plan: dict, inside=False, outside=True, only=None):
    """Everything where it stands: ([(kind, name, outline, z0, h, block)], [(kind, name, points, block)])."""
    keep = lambda row: inside or row[0] not in INSIDE                                 # noqa: E731
    if not campus.is_campus(plan):
        solids, faces = building(plan)
        return [(*s, "") for s in solids if keep(s)], [(*f, "") for f in faces]
    out_s, out_f = [], []
    for b in campus.placed(plan):
        if only and b["name"] != only:
            continue
        solids, faces = building(b["plan"])
        out_s += [(k, n, [campus.spot(b, *p) for p in poly], z0, h, b["name"]) for k, n, poly, z0, h in filter(keep, solids)]
        out_f += [(k, n, [(*campus.spot(b, p[0], p[1]), p[2]) for p in q], b["name"]) for k, n, q in faces]
    if outside:
        out_s += [(*s, "") for s in campus.solids(plan)]
    return out_s, out_f


def bounds(solids, faces, but=("CIM", "ASFALT")):
    pts = [(x, y, z) for k, _n, poly, z0, h, _b in solids if k not in but for x, y in poly for z in (z0, z0 + h)] + [p for f in faces for p in f[2]]
    if not pts:
        return (-5, -5, 0, 5, 5, 3)
    return tuple(f(p[i] for p in pts) for f in (min, max) for i in range(3))


def colours(plan: dict) -> dict:
    """The kinds' colours with the plan's own facade and roof."""
    out = {k: v[1] for k, v in ax.KINDS.items()}
    style = plan.get("style") if isinstance(plan.get("style"), dict) else {}
    for key, names in (("facade_color", ("DUVAR", "PARAPET")), ("roof_color", ("CATI",)), ("door_color", ("KAPI",))):
        c = style.get(key)
        if isinstance(c, (list, tuple)) and len(c) >= 3 and all(isinstance(v, (int, float)) for v in c[:3]):
            for n in names:
                out[n] = tuple(max(0.0, min(1.0, float(v))) for v in c[:3])
    if (plan.get("roof") or {}).get("type") == "flat" and "roof_color" not in style:
        out["CATI"] = (0.66, 0.65, 0.63)
    if style.get("facade") == "modern" and "facade_color" not in style:
        out["DUVAR"] = out["PARAPET"] = (0.90, 0.90, 0.88)
    return out


def clip(poly, a, b, c):
    """The outline's part where a·x + b·y >= c."""
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        dp, dq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if dp >= -1e-9:
            out.append(p)
        if (dp > 1e-9 and dq < -1e-9) or (dp < -1e-9 and dq > 1e-9):
            t = dp / (dp - dq)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return [p for i, p in enumerate(out) if math.dist(p, out[i - 1]) > 1e-6] if len(out) > 2 else []
