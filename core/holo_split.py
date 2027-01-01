"""The parts of a 3D model, found on this computer from its shape alone: no key, no quota, nothing is sent anywhere.

    parts(corners, n)   triangles (F, 3, 3) → the part of each triangle; n: how many are wanted, 0 when it may decide

What is already separate bodies (plates, screws, wheels) is told apart exactly; the smallest join what they sit on. One single skin is cut
where a thing narrows or folds inwards, as an arm does at the shoulder ("the minima rule"). It knows shapes, not things: where a smooth
surface only changes colour it sees no border.
"""
from __future__ import annotations

import heapq

import numpy as np

BODIES, CUTS, SEEDS = 24, 12, 220                                               # parts at most: of bodies, of one skin; patches a skin is first laid out in


def _weld(corners: np.ndarray) -> np.ndarray:
    p = corners.reshape(-1, 3)
    low = p.min(0)
    step = max(float((p.max(0) - low).max()) * 1e-5, 1e-12)
    return np.unique(((p - low) / step).round().astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)


def _nearest(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each of a: which of b is nearest, and how far."""
    at, far = np.empty(len(a), np.int64), np.empty(len(a))
    for s in range(0, len(a), 512):
        d = ((a[s:s + 512, None] - b[None]) ** 2).sum(2)
        at[s:s + 512] = d.argmin(1)
        far[s:s + 512] = np.sqrt(d.min(1))
    return at, far


def _area(corners: np.ndarray) -> np.ndarray:
    return np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / 2


def _gather(corners: np.ndarray, body: np.ndarray, area: np.ndarray, most: int) -> np.ndarray:
    """Small bodies join the one they touch, until no more than `most` are left."""
    total, mid = np.bincount(body, area), corners.mean(1)
    order = np.argsort(-total, kind="stable")
    big = order[:max(1, min(200, int((total > total.sum() * .003).sum())))]
    rng, pts, of = np.random.default_rng(5), [], []
    for i, b in enumerate(big):
        own = np.flatnonzero(body == b)
        w = area[own] / area[own].sum() if area[own].sum() > 0 else None
        face = rng.choice(own, 60, p=w)
        x, y = rng.random((2, 60))
        x, y = np.where(x + y > 1, 1 - x, x), np.where(x + y > 1, 1 - y, y)
        t = corners[face]
        pts.append(t[:, 0] + (t[:, 1] - t[:, 0]) * x[:, None] + (t[:, 2] - t[:, 0]) * y[:, None])
        of.append(np.full(60, i))
    pts, of = np.concatenate(pts), np.concatenate(of)
    to = np.full(len(total), -1)
    to[big] = np.arange(len(big))
    small = np.flatnonzero(to < 0)
    if len(small):
        count = np.bincount(body, minlength=len(total))
        centre = np.stack([np.bincount(body, mid[:, k], len(total)) for k in range(3)], 1) / count[:, None]
        to[small] = of[_nearest(centre[small], pts)[0]]
    k = len(big)
    if k > most:
        gap = np.full((k, k), np.inf)
        for i in range(k):
            far = _nearest(pts, pts[of == i])[1]
            gap[i] = np.minimum.reduceat(far, np.arange(0, len(pts), 60))
        gap = np.minimum(gap, gap.T)
        np.fill_diagonal(gap, np.inf)
        weight, name, left = total[big].copy(), np.arange(k), set(range(k))
        while len(left) > most:
            i = min(left, key=lambda q: weight[q])
            left.discard(i)
            rest = np.array(sorted(left))
            j = int(rest[gap[i, rest].argmin()])
            weight[j] += weight[i]
            gap[j] = np.minimum(gap[j], gap[i])
            gap[:, j] = gap[j]
            gap[j, j] = np.inf
            name[name == i] = j
        to = name[to]
    return np.unique(to[body], return_inverse=True)[1].ravel()


def _skin(corners: np.ndarray, weld: np.ndarray, area: np.ndarray, n: int, free: bool) -> np.ndarray:
    """One skin → patches → parts, joined again wherever the border between two is neither a fold nor a neck."""
    f = len(corners)
    a = np.concatenate([weld[:, [0, 1]], weld[:, [1, 2]], weld[:, [2, 0]]])
    key = np.sort(a, 1)
    key = key[:, 0] * (int(weld.max()) + 1) + key[:, 1]
    order = np.argsort(key, kind="stable")
    same = np.flatnonzero(key[order][1:] == key[order][:-1])
    one, two = order[same], order[same + 1]
    ends = corners.reshape(-1, 3)
    start = ends[np.concatenate([np.arange(f) * 3, np.arange(f) * 3 + 1, np.arange(f) * 3 + 2])]
    stop = ends[np.concatenate([np.arange(f) * 3 + 1, np.arange(f) * 3 + 2, np.arange(f) * 3])]
    long = np.linalg.norm(start[one] - stop[one], axis=1)
    i, j = one % f, two % f
    ok = i != j
    i, j, long = i[ok], j[ok], long[ok]
    if not len(i):
        return np.zeros(f, np.int64)
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
    mid = corners.mean(1)
    if (area * (normal * (mid - mid.mean(0))).sum(1)).sum() < 0:               # wound inwards: folds and ridges would change places
        normal = -normal
    step = mid[j] - mid[i]
    dist = np.linalg.norm(step, axis=1) + 1e-12
    bend = np.arccos(np.clip((normal[i] * normal[j]).sum(1), -1, 1))
    fold = np.where(((normal[i] - normal[j]) * step).sum(1) > 0, bend, 0)       # only what folds inwards
    size = float(np.sqrt(area.sum()))
    cost = dist + size * np.minimum(fold, 1.2)

    # patches round points spread evenly over the surface
    rng = np.random.default_rng(11)
    pool = np.unique(rng.choice(f, 6000, p=area / area.sum()))
    seed, far = [int(pool[0])], ((mid[pool] - mid[pool[0]]) ** 2).sum(1)
    while len(seed) < min(SEEDS, len(pool)):
        q = int(far.argmax())
        if far[q] <= 0:
            break
        seed.append(int(pool[q]))
        far = np.minimum(far, ((mid[pool] - mid[pool[q]]) ** 2).sum(1))
    reach, patch = np.full(f, np.inf), np.full(f, -1)
    reach[seed], patch[seed] = 0, np.arange(len(seed))
    u, v, w = np.concatenate([i, j]), np.concatenate([j, i]), np.concatenate([cost, cost])
    for _ in range(4000):
        new = reach[u] + w
        better = np.flatnonzero(new < reach[v] - 1e-12)
        if not len(better):
            break
        better = better[np.argsort(-new[better], kind="stable")]                # the nearest is written last and stays
        reach[v[better]], patch[v[better]] = new[better], patch[u[better]]
    lost = patch < 0
    if lost.any():
        near = pool[patch[pool] >= 0]                                           # a loose bit no path leads to
        patch[lost] = patch[near][_nearest(mid[lost], mid[near])[0]]

    # patches → parts
    many = len(seed)
    weight = np.bincount(patch, area, many)
    border: list[dict] = [{} for _ in range(many)]
    cut = patch[i] != patch[j]
    x, y = np.minimum(patch[i], patch[j])[cut], np.maximum(patch[i], patch[j])[cut]
    code, at = np.unique(x * many + y, return_inverse=True)
    lengths, folds = np.bincount(at.ravel(), long[cut]), np.bincount(at.ravel(), (long * np.minimum(fold, 1.2))[cut])
    for c, l, d in zip(code.tolist(), lengths.tolist(), folds.tolist()):
        border[c // many][c % many] = border[c % many][c // many] = (l, d)
    whole = weight.sum()

    def score(p, q):
        """How good a border this is to cut at: 0 none at all. A deep fold all along, or a neck far thinner than what hangs on it."""
        l, d = border[p][q]
        less = min(weight[p], weight[q])
        return (d / max(l, 1e-12) * 2 + max(0.0, 1 - l / (2.2 * np.sqrt(less) + 1e-12)) * .7) * min(1.0, less / whole / .03)
    alive, age = [True] * many, [0] * many
    heap = [(score(p, q), p, q, 0, 0) for p in range(many) for q in border[p] if p < q]
    heapq.heapify(heap)
    left, parent = many, list(range(many))
    while heap and left > 1:
        s, p, q, ap, aq = heapq.heappop(heap)
        if not (alive[p] and alive[q] and age[p] == ap and age[q] == aq):
            continue
        if left <= n and (not free or s > .42):
            break
        if weight[p] < weight[q]:
            p, q = q, p
        alive[q], parent[q] = False, p
        weight[p] += weight[q]
        for r, (l, d) in border[q].items():
            if r == p:
                continue
            had = border[p].get(r, (0, 0))
            border[p][r] = border[r][p] = (had[0] + l, had[1] + d)
            border[r].pop(q, None)
        border[p].pop(q, None)
        border[q] = {}
        age[p] += 1
        left -= 1
        for r in border[p]:
            a_, b_ = min(p, r), max(p, r)
            heapq.heappush(heap, (score(p, r), a_, b_, age[a_], age[b_]))

    def head(k):
        while parent[k] != k:
            k = parent[k]
        return k
    return np.unique(np.array([head(k) for k in range(many)])[patch], return_inverse=True)[1].ravel()


def parts(corners: np.ndarray, n: int = 0) -> np.ndarray:
    from core.holo_parts import _bodies
    area = _area(corners) + 1e-30
    body = _bodies(corners)
    total = np.bincount(body, area)
    real = int((total > total.sum() * .004).sum())
    out = _gather(corners, body, area, n or BODIES) if real > 1 else np.zeros(len(corners), np.int64)
    found = int(out.max()) + 1
    want = n or (CUTS if real < 4 else 0)
    if found >= want:
        return out
    weld = _weld(corners)
    while found < want:                                                         # the biggest single skin is cut further
        share = np.bincount(out, area)
        k = int(share.argmax())
        own = out == k
        room = want - found + 1
        if n == 0:
            room = max(2, round(room * share[k] / share.sum() + .5))
        cut = _skin(corners[own], weld[own], area[own], room, n == 0)
        if int(cut.max()) >= room:                                              # bits that no edge ties together do not merge by their borders
            cut = _gather(corners[own], cut, area[own], room)
        new = int(cut.max())
        if new < 1:
            break
        out = out.copy()
        out[own] = np.where(cut == 0, k, found + cut - 1)
        found += new
        if n == 0:
            break
    return out
