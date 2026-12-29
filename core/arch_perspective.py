"""Perspectives, isometrics, bird's-eye views, cut-away storeys and section perspectives drawn from the model itself.

A depth picture of the model says what hides what; the edges of the solids that are really seen come out as plain lines, so AutoCAD gets
a line drawing it can edit, and the PDF and PNG carry the same lines over the shaded colours. numpy only: no 3D program is needed."""
import json
import math

import numpy as np

from core import arch_model as am
from core import arch_office as ao
from plugins import _arch_campus as campus
from plugins._arch_layout import Building, inside as within, triangulate

SUN = np.array([-0.45, -0.62, 0.64])
SKY, NEAR = (0.985, 0.99, 1.0), 0.12
CUT = "KESIT"


class Camera:
    """Where it is seen from. flat=True keeps parallel lines parallel (isometric)."""

    def __init__(self, eye, target, fov=50.0, flat=False, span=0.0, upright=False):
        self.eye = np.array(eye, float)
        t = np.array(target, float)
        if upright:                                                      # walls stay upright on the paper: the picture plane stands, the picture is shifted
            f = np.array([t[0] - eye[0], t[1] - eye[1], 0.0])
        else:
            f = t - self.eye
        far = np.linalg.norm(f)
        self.f = f / far
        r = np.cross(self.f, (0, 0, 1.0))
        self.r = r / np.linalg.norm(r) if np.linalg.norm(r) > 1e-6 else np.array([1.0, 0, 0])
        self.u = np.cross(self.r, self.f)
        self.flat, self.fov, self.span, self.target = flat, fov, span, t
        self.k = 1.0 if flat else 1 / math.tan(math.radians(fov) / 2)

    def see(self, pts):
        """x, y on the picture before scaling, and the depth."""
        d = np.asarray(pts, float) - self.eye
        x, y, z = d @ self.r, d @ self.u, d @ self.f
        return x, y, z


def _cross(q):
    n = np.zeros(3)
    for i in range(len(q)):
        a, b = q[i], q[(i + 1) % len(q)]
        n += np.cross(a, b)
    size = np.linalg.norm(n)
    return n / size if size > 1e-12 else None


def polygons(solids, faces, b=None):
    """[(kind, points n × 3, normal)] of the solids' outer faces and the roof's. With the building the inside of an outer wall is plaster, whatever it is clad with."""
    out = []
    for kind, name, poly, z0, h, _b in solids:
        if len(poly) < 3 or h < 1e-4:
            continue
        area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1]))
        ring = poly if area > 0 else poly[::-1]
        z1 = z0 + h
        out.append((kind, np.array([(x, y, z1) for x, y in ring]), np.array([0, 0, 1.0])))
        out.append((kind, np.array([(x, y, z0) for x, y in ring[::-1]]), np.array([0, 0, -1.0])))
        for (ax_, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            L = math.hypot(bx - ax_, by - ay)
            if L > 1e-6:
                own = kind
                if b is not None and str(name).startswith("Dış duvar"):
                    p = ((ax_ + bx) / 2 + (by - ay) / L * 0.4, (ay + by) / 2 + (ax_ - bx) / L * 0.4)
                    own = "IC_DUVAR" if within(b.polys[0], p) or within(b.polys[-1], p) else kind
                out.append((own, np.array([(ax_, ay, z0), (bx, by, z0), (bx, by, z1), (ax_, ay, z1)]), np.array([(by - ay) / L, (ax_ - bx) / L, 0.0])))
    for kind, _n, pts, _b in faces:
        q = np.array(pts, float)
        n = _cross(q)
        if n is not None:
            out.append((kind, q, n if n[2] >= -1e-6 else -n))
    return out


def _near(q, cam):
    """The polygon's part in front of the eye."""
    z = (q - cam.eye) @ cam.f - NEAR
    if (z >= 0).all():
        return q
    out = []
    for i in range(len(q)):
        j = (i + 1) % len(q)
        if z[i] >= 0:
            out.append(q[i])
        if (z[i] >= 0) != (z[j] >= 0):
            out.append(q[i] + (q[j] - q[i]) * (z[i] / (z[i] - z[j])))
    return np.array(out) if len(out) > 2 else None


def _tris(q, n):
    """Triangles of a flat polygon, whichever way it faces."""
    if len(q) == 3:
        return [(0, 1, 2)]
    if len(q) == 4:
        return [(0, 1, 2), (0, 2, 3)]
    drop = int(np.argmax(np.abs(n)))
    a, b = [i for i in range(3) if i != drop]
    flat = [(float(p[a]), float(p[b])) for p in q]
    area = sum(p[0] * r[1] - r[0] * p[1] for p, r in zip(flat, flat[1:] + flat[:1]))
    order = list(range(len(q))) if area > 0 else list(range(len(q)))[::-1]
    at = {flat[i]: i for i in order}
    return [tuple(at[p] for p in t) for t in triangulate([flat[i] for i in order])]


class Picture:
    """The depth picture and what is seen in every dot of it."""

    def __init__(self, polys, cam, width=1500, height=None, margin=0.05, window=None):
        self.cam = cam
        seen = []
        for kind, q, n in polys:
            if not cam.flat:
                if (cam.eye - q[0]) @ n <= 1e-6 and kind not in ("CATI",):                     # turned away; a roof plane is a sheet
                    continue
                q = _near(q, cam)
                if q is None:
                    continue
            elif n @ cam.f >= -1e-6 and kind not in ("CATI",):
                continue
            seen.append((kind, q, n))
        self.polys = seen
        proj = []
        for _k, q, _n in seen:
            x, y, z = cam.see(q)
            proj.append((x, y, z) if cam.flat else (x / z * cam.k, y / z * cam.k, z))
        keep = [i for i, (k, _q, _n) in enumerate(seen) if k not in ("CIM", "ASFALT", "ZEMIN")] or range(len(seen))
        if window is None:
            window = (min(proj[i][0].min() for i in keep), min(proj[i][1].min() for i in keep), max(proj[i][0].max() for i in keep), max(proj[i][1].max() for i in keep))
            m = margin * max(window[2] - window[0], window[3] - window[1])
            window = (window[0] - m, window[1] - m, window[2] + m, window[3] + m)
        self.x0, self.y0, x1, y1 = window
        self.s = width / (x1 - self.x0)
        self.W, self.H = int(width), max(40, int(height or (y1 - self.y0) * self.s))
        self.proj = [((x - self.x0) * self.s, (y - self.y0) * self.s, z) for x, y, z in proj]
        self._fill()

    def _fill(self):
        """Every dot keeps the nearest face. Depth is kept as 1/z in perspective: it runs straight over the picture."""
        W, H = self.W, self.H
        self.depth = np.full((H, W), -np.inf)
        self.face = np.full((H, W), -1, np.int32)
        for i, ((_k, q, n), (x, y, z)) in enumerate(zip(self.polys, self.proj)):
            d = -z if self.cam.flat else 1 / z
            for a, b, c in _tris(q, n):
                x0, x1 = max(0, math.floor(min(x[a], x[b], x[c]) - 0.5)), min(W - 1, math.ceil(max(x[a], x[b], x[c]) + 0.5))
                y0, y1 = max(0, math.floor(min(y[a], y[b], y[c]) - 0.5)), min(H - 1, math.ceil(max(y[a], y[b], y[c]) + 0.5))
                if x1 < x0 or y1 < y0:
                    continue
                det = (x[b] - x[a]) * (y[c] - y[a]) - (x[c] - x[a]) * (y[b] - y[a])
                if abs(det) < 1e-9:
                    continue
                gx = np.arange(x0, x1 + 1) + 0.5 - x[a]
                gy = (np.arange(y0, y1 + 1) + 0.5 - y[a])[:, None]
                v = (gx * (y[c] - y[a]) - (x[c] - x[a]) * gy) / det
                w = ((x[b] - x[a]) * gy - gx * (y[b] - y[a])) / det
                inside = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6)
                if not inside.any():
                    continue
                new = d[a] + v * (d[b] - d[a]) + w * (d[c] - d[a])
                part = self.depth[y0:y1 + 1, x0:x1 + 1]
                won = inside & (new > part + 1e-12)
                part[won] = new[won]
                self.face[y0:y1 + 1, x0:x1 + 1][won] = i
        rows, code = {}, np.zeros(len(self.polys) + 1, np.int32)
        for i, (kind, q, n) in enumerate(self.polys):                          # one plane of one material is one surface: no seam is drawn on it
            key = (kind, *np.round(n, 2), round(float(q[0] @ n), 2))
            code[i] = rows.setdefault(key, len(rows) + 1)
        self.surface = code[self.face]                                        # -1 → the last one: 0, nothing there

    def shaded(self, colours, indoors=False):
        from PIL import Image
        tone = np.zeros((len(self.polys) + 1, 3))
        for i, (kind, _q, n) in enumerate(self.polys):
            c = np.array((0.10, 0.10, 0.11) if kind == CUT else colours.get(kind, (0.8, 0.8, 0.8)))
            light = 1.0 if kind == CUT else 0.60 + 0.42 * max(0.0, float(n @ SUN)) + 0.06 * float(n[2] > 0.5)
            if indoors and kind != CUT:                                                       # light from the eye and the ceiling: a room has no sun side
                light = 0.74 + 0.24 * abs(float(n @ self.cam.f)) + 0.05 * float(abs(n[2]) > 0.5)
            tone[i] = np.clip(np.power(np.clip(c, 0, 1), 1 / 1.6) * light, 0, 1)
        tone[-1] = SKY
        return Image.fromarray((tone[self.face][::-1] * 255).astype(np.uint8), "RGB")

    def lines(self):
        """[(kind, (x, y), (x, y))] in dots, y up: every edge or part of an edge that is seen. All edges are looked up in the picture at once."""
        if not self.polys:
            return []
        first, last, a3, b3, who = [], [], [], [], []
        there = set(np.unique(self.face).tolist())
        for i, ((_k, q, _n), (x, y, z)) in enumerate(zip(self.polys, self.proj)):
            if i not in there:                                                     # a face with no dot in the picture has no edge in it
                continue
            at = np.column_stack((x, y, -z if self.cam.flat else 1 / z))
            first.append(at)
            last.append(np.roll(at, -1, axis=0))
            a3.append(q)
            b3.append(np.roll(q, -1, axis=0))
            who.append(np.full(len(q), i))
        first, last, who = np.concatenate(first), np.concatenate(last), np.concatenate(who)
        a3, b3 = np.round(np.concatenate(a3), 3) + 0.0, np.round(np.concatenate(b3), 3) + 0.0
        turn = (a3[:, 0] > b3[:, 0]) | (a3[:, 0] == b3[:, 0]) & ((a3[:, 1] > b3[:, 1]) | (a3[:, 1] == b3[:, 1]) & (a3[:, 2] > b3[:, 2]))      # an edge of two faces is there once
        _u, once = np.unique(np.where(turn[:, None], np.hstack((b3, a3)), np.hstack((a3, b3))), axis=0, return_index=True)
        W, H = self.W, self.H
        once = np.sort(once)
        first, last, who = first[once], last[once], who[once]
        go = last - first                                                          # only the stretch inside the picture is looked at
        low, high = np.zeros(len(go)), np.ones(len(go))
        for c, edge in ((0, W), (1, H)):
            still = np.abs(go[:, c]) < 1e-9
            by = np.where(still, 1.0, go[:, c])
            t0, t1 = -first[:, c] / by, (edge - first[:, c]) / by
            low = np.maximum(low, np.where(still, np.where((first[:, c] < 0) | (first[:, c] > edge), 2.0, 0.0), np.minimum(t0, t1)))
            high = np.minimum(high, np.where(still, 1.0, np.maximum(t0, t1)))
        first, last = first + go * low[:, None], first + go * high[:, None]
        length = np.where(high > low, np.hypot(last[:, 0] - first[:, 0], last[:, 1] - first[:, 1]), 0.0)
        keep = np.flatnonzero(length >= 0.7)
        first, last, who, length = first[keep], last[keep], who[keep], length[keep]
        out = []
        for part in np.array_split(np.arange(len(first)), max(1, int(length.sum() // 2_000_000) + 1)):
            if not len(part):
                continue
            f, e, L = first[part], last[part], length[part]
            k = np.maximum(2, L.astype(int) + 1)
            row = np.repeat(np.arange(len(part)), k)
            start = np.concatenate(([0], np.cumsum(k)[:-1]))
            t = (np.arange(len(row)) - start[row] + 0.5) / k[row]
            px, py, pd = (f[row, c] + (e[row, c] - f[row, c]) * t for c in range(3))
            nx, ny = (-(e[:, 1] - f[:, 1]) / L)[row], ((e[:, 0] - f[:, 0]) / L)[row]
            ok = (px > 1) & (px < W - 2) & (py > 1) & (py < H - 2)

            def spots(off):
                return np.clip((py + ny * off).astype(int), 0, H - 1), np.clip((px + nx * off).astype(int), 0, W - 1)
            one, two = spots(1.3), spots(-1.3)
            za, zb = self.depth[one], self.depth[two]
            slack = 0.05 if self.cam.flat else np.maximum(0.05, 0.004 / np.maximum(pd, 1e-6)) * pd * pd + 1e-9
            good = ok & (self.surface[one] != self.surface[two])
            good &= pd >= np.minimum(za, zb) - slack                                  # nothing stands before it on at least one side
            good &= pd >= self.depth[spots(0.0)] - slack * 6
            good &= (np.abs(za - pd) < slack * 8) | (np.abs(zb - pd) < slack * 8)
            for i in np.unique(row[good]):
                _runs(out, self.polys[who[part[i]]][0], good[start[i]:start[i] + k[i]], f[i, 0], f[i, 1], e[i, 0], e[i, 1], int(k[i]), float(L[i]))
        return _joined(out)


def _runs(out, kind, good, x0, y0, x1, y1, k, L):
    """The seen stretches of an edge; a gap of a dot or two in it is only the picture's grain."""
    idx = np.flatnonzero(good)
    if not len(idx):
        return
    cut = np.flatnonzero(np.diff(idx) > 3)
    for a, b in zip([idx[0], *idx[cut + 1]], [*idx[cut], idx[-1]]):
        if (b - a + 1) * L / k < min(2.0, L * 0.6):
            continue
        a, b = (0 if a <= 1 else a), (k if b >= k - 2 else b + 1)
        out.append((kind, (x0 + (x1 - x0) * a / k, y0 + (y1 - y0) * a / k), (x0 + (x1 - x0) * b / k, y0 + (y1 - y0) * b / k)))


def _joined(lines):
    """Pieces that lie on one line and touch become one line, and a line is there once."""
    rows = {}
    for kind, a, b in lines:
        ang = math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi
        n = (-math.sin(ang), math.cos(ang))
        off = a[0] * n[0] + a[1] * n[1]
        rows.setdefault((kind == CUT, round(ang * 400) % round(math.pi * 400), round(off / 1.2)), []).append((ang, off, a[0] * n[1] - a[1] * n[0], b[0] * n[1] - b[1] * n[0], kind))
    out = []
    for group in rows.values():
        spans = sorted((min(s, e), max(s, e), ang, off, kind) for ang, off, s, e, kind in group)
        now = list(spans[0])
        for s in spans[1:] + [(math.inf, math.inf, 0, 0, "")]:
            if s[0] <= now[1] + 1.5:
                if s[1] > now[1]:
                    now[1] = s[1]
                continue
            n = (-math.sin(now[2]), math.cos(now[2]))
            P = lambda t: (t * n[1] + now[3] * n[0], -t * n[0] + now[3] * n[1])              # noqa: E731
            out.append((now[4], P(now[0]), P(now[1])))
            now = list(s)
    return out


# ── the views ────────────────────────────────────────────────────────────────
def _around(box, yaw, height, fov, far=1.0, look=0.45):
    """An eye that has the whole box in its picture. yaw 0 looks at the front (from -y), 90 from the right."""
    x0, y0, z0, x1, y1, z1 = box
    c = ((x0 + x1) / 2, (y0 + y1) / 2, max(0, z0) + (z1 - max(0, z0)) * look)
    a = math.radians(yaw)
    d = (math.sin(a), -math.cos(a))
    r = math.hypot(x1 - x0, y1 - y0) / 2
    dist = max(r, (z1 - z0) * 0.75) / math.tan(math.radians(fov) / 2) * far + r * 0.35
    return (c[0] + d[0] * dist, c[1] + d[1] * dist, height if height is not None else c[2] + dist * 0.62), c


def _iso(box, yaw=35.0, pitch=35.264):
    c = [(box[i] + box[i + 3]) / 2 for i in range(3)]
    a, p = math.radians(yaw), math.radians(pitch)
    far = 3 * math.dist(box[:3], box[3:])
    eye = (c[0] + math.sin(a) * math.cos(p) * far, c[1] - math.cos(a) * math.cos(p) * far, c[2] + math.sin(p) * far)
    return Camera(eye, c, flat=True)


def _ground(box, room):
    x0, y0, x1, y1 = box[0] - room, box[1] - room, box[3] + room, box[4] + room
    return [("CIM", "Zemin", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], -0.12, 0.115, "")]


def views(plan: dict) -> list[str]:
    """The pictures this project has, by title."""
    b = Building(campus.base(plan))
    out = ["ÖN PERSPEKTİF", "ARKA PERSPEKTİF", "KUŞBAKIŞI PERSPEKTİF", "İZOMETRİK GÖRÜNÜŞ"]
    if campus.is_campus(plan):
        out = ["SİTE KUŞBAKIŞI", "SİTE İZOMETRİĞİ", "SİTE GİRİŞ PERSPEKTİFİ", *out[:1]]
    if any(f.rooms for f in b.levels):
        if b.cellar:
            out.append("BODRUM KAT 3B PLANI")
        out += [_floor_title(b, k) for k in ao.drawn_floors(b)[:3]]
        out.append("KESİT PERSPEKTİFİ")
        room = _room(b)
        if room:
            out.append(f"İÇ PERSPEKTİF {_upper(room[1])}")
    return out


def _upper(text):
    from core.turkish import upper
    return upper(str(text))


def _room(b, said=""):
    """(level, name, rect) of the room meant, or the living room."""
    from core.turkish import fold
    rooms = [(f.level, str(r.get("name")), [float(v) for v in r["rect"]]) for f in b.levels + (b.cellar.levels if b.cellar else []) for r in f.rooms if "rect" in r]
    if b.cellar:
        n = sum(len([r for r in f.rooms if "rect" in r]) for f in b.levels)
        rooms = rooms[:n] + [(-1, name, q) for _k, name, q in rooms[n:]]
    words = [w for w in fold(said).split() if len(w) > 2 and w not in ("perspektif", "perspektifi", "ciz", "goster", "ic", "icten", "kat", "oda", "odasi", "odanin")]
    best = max(((sum(any(p.startswith(w[:5]) for p in fold(n).split()) for w in words), -i, (k, n, q)) for i, (k, n, q) in enumerate(rooms)), default=None, key=lambda t: t[:2])
    if best and best[0]:
        return best[2]
    return None if said else next((r for r in rooms if any(w in fold(r[1]) for w in ("salon", "oturma", "yasam", "living"))), None)


def from_words(plan: dict, words: str) -> list[str]:
    """The views meant by "salonun iç perspektifi", "arka soldan kuşbakışı", "3B kat planı"; every view when the words name none."""
    from core.turkish import fold
    said = fold(words)
    every = views(plan)
    b = Building(campus.base(plan))
    if _any(said, "3b plan", "3d plan", "3b kat", "3d kat", "maket plan", "uc boyutlu plan", "3 boyutlu plan", "uc boyutlu kat"):
        hits = [t for t in every if "3B PLANI" in t]
        named = [t for t in hits if fold(t).split()[0].strip(".") in said.replace(".", " ").split()]
        return named or hits
    if "kesit" in said:
        return [t for t in every if "KESİT" in t]
    inside = _any(said, "ic perspektif", "icten", "iceri", "icinden", "ic mekan")
    room = _room(b, said)
    if room and (inside or not _any(said, "cephe", "kus", "izometri", "aksonometri")):
        return [f"İÇ PERSPEKTİF {_upper(room[1])}"]
    if inside:
        return [t for t in every if t.startswith("İÇ")]
    out = []
    if _any(said, "izometri", "aksonometri"):
        out += [t for t in every if "İZOMETR" in t]
    corner = _corner(said)
    bird = _any(said, "kus", "havadan", "tepeden", "yukaridan")
    if corner is not None and not out:
        return [f"{'KUŞBAKIŞI' if bird else 'PERSPEKTİF'} {corner[1]}"]
    if bird:
        out += [t for t in every if "KUŞ" in t]
    if "site" in said and not out:
        out = [t for t in every if t.startswith("SİTE")]
    return out or every


def _any(said, *words):
    return any(w in said for w in words)


CORNERS = {"ÖN SAĞDAN": 34, "ÖN SOLDAN": -34, "ARKA SAĞDAN": 146, "ARKA SOLDAN": 214, "SAĞDAN": 90, "SOLDAN": -90, "ÖNDEN": 0, "ARKADAN": 180}


def _corner(said):
    import re
    side = "SAĞ" if re.search(r"\bsag", said) else "SOL" if re.search(r"\bsol", said) else ""
    face = "ARKA" if re.search(r"\barka", said) else "ÖN" if re.search(r"\bon(?:den|u)?\b", said) else ""
    name = f"{face} {side}DAN" if face and side else f"{side}DAN" if side else "ARKADAN" if face == "ARKA" else "ÖNDEN" if re.search(r"\bonden", said) else ""
    return (CORNERS[name], name) if name else None


def _floor_title(b, level):
    from core.turkish import upper
    return f"{upper(b.label(level))} 3B PLANI"


def _above(solids):
    """Without what is in the ground: from outside nobody sees a basement."""
    return [(k, n, p, max(z0, -0.12), h - max(0.0, -0.12 - z0), b) for k, n, p, z0, h, b in solids if z0 + h > -0.1]


_SEEN: dict = {}


def _model(plan, title):
    """(polygons, camera) of a view; the last few are kept: the sheet and the 3D files ask for the same ones."""
    key = (json.dumps(plan, sort_keys=True, ensure_ascii=False, default=str), title)
    if key not in _SEEN:
        while len(_SEEN) >= 10:
            _SEEN.pop(next(iter(_SEEN)), None)
        _SEEN[key] = _look(plan, title)
    return _SEEN[key]


def _look(plan, title):
    own = campus.base(plan)
    b = Building(own)
    if title.startswith("SİTE"):
        solids, faces = am.scene(plan)
        solids = _above(solids)
        s = plan["campus"]["site"]
        x0, y0, x1, y1 = s["boundary"][0][0], s["boundary"][0][1], s["boundary"][2][0], s["boundary"][2][1]
        top = am.bounds(solids, faces)[5]
        box = (x0, y0, 0, x1, y1, top)
        around = 60
        solids += [("ZEMIN", n, q, z0 - 0.02, h, b_) for _k, n, q, z0, h, b_ in _ground((x0 - 7, y0 - 11, 0, x1 + 7, y1 + 7, 0), around)]
        if title == "SİTE İZOMETRİĞİ":
            return polygons(solids, faces), _iso(box)
        if title == "SİTE KUŞBAKIŞI":
            eye, c = _around(box, 28, None, 42, 0.95, 0.2)
            return polygons(solids, faces), Camera(eye, c, 42)
        g = s["gate"]
        eye = ((g[0] + g[1]) / 2 - 4, y0 - 24, 4.5)
        return polygons(solids, faces), Camera(eye, ((x0 + x1) / 2 - (x1 - x0) * 0.08, (y0 + y1) / 2, top * 0.42), 62, upright=True)
    if "3B PLANI" in title:
        level = -1 if title.startswith("BODRUM") else next(k for k in range(b.floors) if title == _floor_title(b, k))
        solids, faces = am.building(own)
        z = (b.cellar.base if level < 0 else level * b.fh)
        cut = z + (b.ts if level >= 0 else b.ts) + 1.30
        part = [(k, n, p, max(z0, z), min(z0 + h, cut) - max(z0, z), "") for k, n, p, z0, h in solids if z0 < cut - 0.02 and z0 + h > z + 0.01 and k not in ("ELEKTRIK", "CATI", "CIM")
                and not (k == "DOSEME" and z0 > z + 0.5) and b.x0 - 1.6 < sum(q[0] for q in p) / len(p) < b.x1 + 1.6 and b.y0 - 1.6 < sum(q[1] for q in p) / len(p) < b.y1 + 1.6
                and not (level < 0 and all(x < b.x0 or x > b.x1 or y < b.y0 or y > b.y1 for x, y in p))]
        walls = [(k, n, p, z0, h) for k, n, p, z0, h, _b in part if " duvar " in f" {n} " and z0 + h > cut - 0.01]
        part += [(CUT, n, p, cut, 0.012, "") for _k, n, p, _z, _h in walls]                          # what the knife went through is black
        box = am.bounds(part, [])
        return polygons(part, [], b), _iso(box, 25, 52)
    if title == "KESİT PERSPEKTİFİ":
        return _section(own, b)
    if title.startswith("İÇ PERSPEKTİF"):
        return _inside(own, b, title)
    solids, faces = am.scene(own)
    solids = _above(solids)
    box = am.bounds(solids, faces)
    high = box[5] - max(0, box[2])
    if title == "İZOMETRİK GÖRÜNÜŞ":
        return polygons(solids, faces), _iso(box)
    ground = _ground(box, 40 if "KUŞ" not in title else 6)
    if title == "KUŞBAKIŞI PERSPEKTİF":
        eye, c = _around(box, 38, None, 40)
        return polygons(solids + ground, faces), Camera(eye, c, 40)
    corner = next((yaw for name, yaw in CORNERS.items() if title.endswith(" " + name)), None)
    if corner is not None and title.startswith("KUŞ"):
        eye, c = _around(box, corner, None, 40)
        return polygons(solids + ground, faces), Camera(eye, c, 40)
    eye, c = _around(box, corner if corner is not None else 34 if title.startswith("ÖN") else 214, max(1.65, high * 0.12), 48)
    return polygons(solids + ground, faces), Camera(eye, c, 48, upright=True)


def _inside(plan, b, title):
    """A room from the corner it is best seen from, at eye height: the longest look, with a door or nothing behind, the windows ahead."""
    name = title.removeprefix("İÇ PERSPEKTİF ")
    rooms = [(f.level, f.z, [float(v) for v in r["rect"]]) for f in b.levels for r in f.rooms if "rect" in r and _upper(r.get("name")) == name]
    if not rooms and b.cellar:
        rooms = [(-1, f.z, [float(v) for v in r["rect"]]) for f in b.cellar.levels for r in f.rooms if "rect" in r and _upper(r.get("name")) == name]
    level, z, q = rooms[0]
    x0, x1, y0, y1 = min(q[0], q[2]), max(q[0], q[2]), min(q[1], q[3]), max(q[1], q[3])
    f = (b.cellar if level < 0 else b).levels[0 if level < 0 else level]
    glass = [w.point(o.u) for w in f.walls if w.side for o in w.openings if o.kind in ("window", "balcony") and x0 - 0.4 < w.point(o.u)[0] < x1 + 0.4 and y0 - 0.4 < w.point(o.u)[1] < y1 + 0.4]
    m = ((x0 + x1) / 2, (y0 + y1) / 2)
    from core import arch_interior as ai
    tall = [p.rect for p in ai.furniture(b.cellar if level < 0 else b, 0 if level < 0 else level) if p.height > 1.1]
    from_ = [(x, y) for x in (x0 + 0.35, x1 - 0.35) for y in (y0 + 0.35, y1 - 0.35)]
    free = [p for p in from_ if not any(r[0] - 0.25 < p[0] < r[2] + 0.25 and r[1] - 0.25 < p[1] < r[3] + 0.25 for r in tall)] or from_
    eye = max(free, key=lambda p: sum(math.dist(p, g) for g in glass) / max(1, len(glass)) if glass else math.dist(p, m))
    aim = (2 * m[0] - eye[0], 2 * m[1] - eye[1])
    solids, faces = am.building(plan)
    top = z + b.wall_h + 0.5
    near = [(k, n, p, z0, h, "") for k, n, p, z0, h in solids if z0 < top and z0 + h > z - 0.3]
    out = [s for s in near if s[0] != "ELEKTRIK"]
    cam = Camera((*eye, z + 1.55), (*aim, z + 1.35), 78, upright=True)
    t = math.tan(math.radians(78) / 2) * cam.k
    cam.window = (-t, -t * 0.62, t, t * 0.62)
    return polygons(out + _ground((b.x0, b.y0, 0, b.x1, b.y1, 0), 60), [(*q, "") for q in faces] if level == b.floors - 1 else [], b), cam


def _section(plan, b):
    """The building cut through its stair (or its middle), seen from the front into the rooms."""
    y = (b.y0 + b.y1) / 2
    if b.stairs:
        y = min(float(b.stairs[1]), float(b.stairs[3])) + 0.35
        y = min(max(y, b.y0 + 1.2), b.y1 - 1.6)
    solids, faces = am.building(plan)
    part, black = [], []
    for k, n, p, z0, h in solids:
        q = am.clip(p, 0, 1, y)
        if not q or k == "ELEKTRIK":
            continue
        part.append((k, n, q, z0, h, ""))
        if min(v[1] for v in p) < y - 0.02 and k not in ("CAM", "KAPI", "MOBILYA", "SIHHI", "KUMAS", "CIM", "SU"):
            on = sorted(v[0] for v in q if abs(v[1] - y) < 1e-4)
            for x0, x1 in zip(on[::2], on[1::2]):
                if x1 - x0 > 0.01:
                    black.append((CUT, np.array([(x0, y - 0.004, z0), (x1, y - 0.004, z0), (x1, y - 0.004, z0 + h), (x0, y - 0.004, z0 + h)]), np.array([0, -1.0, 0])))
    cut_faces = []
    for k, n, q in faces:
        out = []
        for i, a in enumerate(q):
            c = q[(i + 1) % len(q)]
            if a[1] >= y - 1e-9:
                out.append(a)
            if (a[1] - y) * (c[1] - y) < -1e-12:
                t = (y - a[1]) / (c[1] - a[1])
                out.append(tuple(a[j] + (c[j] - a[j]) * t for j in range(3)))
        if len(out) > 2:
            cut_faces.append((k, n, out, ""))
            edge = [p for p in out if abs(p[1] - y) < 1e-6]
            if len(edge) == 2 and abs(edge[0][0] - edge[1][0]) > 0.05:                             # a roof's skin has a thickness on paper
                (p, r) = sorted(edge)
                black.append((CUT, np.array([(p[0], y - 0.004, p[2] - 0.18), (r[0], y - 0.004, r[2] - 0.18), (r[0], y - 0.004, r[2]), (p[0], y - 0.004, p[2])]), np.array([0, -1.0, 0])))
    low = min([z0 for _k, _n, _p, z0, _h, _b in part] or [0])
    box = am.bounds(part, cut_faces)
    wide = max(box[3] - box[0], (box[5] - box[2]) * 1.4)
    earth = -0.0
    for x0, x1 in ((box[0] - 3, b.x0), (b.x1, box[3] + 3)):
        black.append(("TOPRAK", np.array([(x0, y - 0.003, low - 0.5), (x1, y - 0.003, low - 0.5), (x1, y - 0.003, earth), (x0, y - 0.003, earth)]), np.array([0, -1.0, 0])))
    black.append(("TOPRAK", np.array([(b.x0, y - 0.003, low - 0.5), (b.x1, y - 0.003, low - 0.5), (b.x1, y - 0.003, low), (b.x0, y - 0.003, low)]), np.array([0, -1.0, 0])))
    mid = (box[0] + box[3]) / 2
    fov = 40
    eye = (mid, y - wide / 2 / math.tan(math.radians(fov) / 2) * 1.15, (max(0, box[2]) + box[5]) / 2)
    return polygons(part, cut_faces, b) + black, Camera(eye, (mid, y, eye[2]), fov, upright=True)


LAYER = {CUT: "duvar", "CAM": "0.20", "KAPI": "0.20", "MOBILYA": "TEFRİŞ", "KUMAS": "TEFRİŞ", "SIHHI": "TEFRİŞ", "CATI": "030", "CIM": "TARAMA", "YAPRAK": "TARAMA", "ASFALT": "TARAMA", "PARKE": "TARAMA",
         "CIZGI": "TARAMA", "KUM": "TARAMA", "MERDIVEN": "MERDİVEN", "TOPRAK": "TARAMA", "TAS": "002", "AHSAP": "002", "SU": "0.20"}
WIDE = {"3B PLANI": 13.0, "SİTE": 22.0}


def draw(plan: dict, title: str, dots: int = 1400, colour=True):
    """The view as a drawing of the office's: its lines, its shaded picture under them, its name."""
    polys, cam = _model(plan, title)
    pic = Picture(polys, cam, dots, window=getattr(cam, "window", None))
    d = ao.Drawing(title, 100)
    width = next((w for k, w in WIDE.items() if k in title), 18.0)
    k = width / pic.W
    if pic.H * k > 17.0:
        k = 17.0 / pic.H
    if colour:
        d.items.append(("image", "duvar", ((0.0, 0.0), pic.W * k, pic.H * k, pic.shaded(am.colours(plan), title.startswith("İÇ")))))
    for kind, a, b in pic.lines():
        d.line((a[0] * k, a[1] * k), (b[0] * k, b[1] * k), LAYER.get(kind, "duvar"))
    d.text((pic.W * k / 2, -0.9), title, 0.45, "OLCU")
    if not cam.flat:
        d.text((pic.W * k / 2, -1.45), "Perspektif, ölçü alınmaz", 0.2, "yazı")
    d.camera, d.free = cam, True                                      # no scale: a picture is not measured
    return d


def drawings(plan: dict, which=None, dots: int = 1400) -> list:
    return [draw(plan, t, dots) for t in (which or views(plan))]
