"""What a piece of furniture looks like in 3D: a few plain solids (seat, back, legs …) for every program that gets the model.

shapes(piece) → [(kind, outline, height above the floor, height)]; the solids of a piece touch and never overlap."""


def _turn(back):
    """From the piece's own frame (u along its back, v from the back outwards, both 0–1) to the room's."""
    return {"S": lambda u, v: (u, v), "N": lambda u, v: (1 - u, 1 - v), "W": lambda u, v: (v, 1 - u), "E": lambda u, v: (1 - v, u)}[back]


def shapes(p) -> list:
    x0, y0, x1, y1 = (float(v) for v in p.rect)
    back = p.side or p.front or "S"
    put = _turn(back)
    W, D = (x1 - x0, y1 - y0) if back in "SN" else (y1 - y0, x1 - x0)            # along the back, away from it
    out = []

    def box(u0, v0, u1, v1, z0, z1, kind="MOBILYA"):
        """In metres of the piece's own frame."""
        if u1 - u0 < 0.004 or v1 - v0 < 0.004 or z1 - z0 < 0.004:
            return
        a, b = put(u0 / W, v0 / D), put(u1 / W, v1 / D)
        ax, bx = sorted((x0 + a[0] * (x1 - x0), x0 + b[0] * (x1 - x0)))
        ay, by = sorted((y0 + a[1] * (y1 - y0), y0 + b[1] * (y1 - y0)))
        out.append((kind, [(ax, ay), (bx, ay), (bx, by), (ax, by)], z0, z1 - z0))

    def legs(top, t=0.05, inset=0.04, kind="MOBILYA"):
        for u in (inset, W - inset - t):
            for v in (inset, D - inset - t):
                box(u, v, u + t, v + t, 0, top, kind)
    H, k = float(p.height), p.kind
    if W < 0.12 or D < 0.12:
        box(0, 0, W, D, 0, H)
    elif k == "chair":
        legs(0.42, 0.035, 0.02)
        box(0, 0.05, W, D, 0.42, 0.47, "KUMAS")
        box(0, 0, W, 0.05, 0.42, H)
    elif k in ("sofa", "armchair"):
        arm = min(0.18, W * 0.16)
        box(0, 0, W, 0.2, 0.08, H, "KUMAS")
        box(0, 0.2, arm, D, 0.08, 0.62, "KUMAS")
        box(W - arm, 0.2, W, D, 0.08, 0.62, "KUMAS")
        n = max(1, round((W - 2 * arm) / 0.75))
        w = (W - 2 * arm) / n
        for i in range(n):
            box(arm + i * w + 0.008, 0.2, arm + (i + 1) * w - 0.008, D, 0.08, 0.44, "KUMAS")
        box(0.03, 0.03, W - 0.03, D - 0.03, 0, 0.08)
    elif k == "bed":
        box(0, 0, W, 0.07, 0, 1.05)
        box(0, 0.07, W, D, 0, 0.28)
        box(0.03, 0.07, W - 0.03, D - 0.03, 0.28, 0.5, "SIHHI")
        n = 2 if W > 1.3 else 1
        for i in range(n):
            box(W * i / n + 0.1, 0.12, W * (i + 1) / n - 0.1, 0.5, 0.5, 0.6, "SIHHI")
        box(0.02, 0.75, W - 0.02, D - 0.02, 0.5, 0.54, "KUMAS")
    elif k in ("table", "desk", "meeting", "coffee"):
        legs(H - 0.04)
        box(0, 0, W, D, H - 0.04, H)
    elif k == "counter":
        box(0, 0, W, max(0.1, D - 0.05), 0, 0.1, "METAL")
        box(0, 0, W, D - 0.02, 0.1, H - 0.04, "BEYAZ")
        box(0, 0, W, D, H - 0.04, H, "TAS")
    elif k == "wc":
        box(0, 0, W, 0.17, 0, 0.8, "SIHHI")
        box(W * 0.05, 0.17, W * 0.95, D, 0.05, H, "SIHHI")
    elif k == "basin":
        box(0.02, 0, W - 0.02, D - 0.03, 0.25, H - 0.13)
        box(0, 0, W, D, H - 0.13, H, "SIHHI")
    elif k == "bath":
        e = 0.07
        box(0, 0, W, D, 0, 0.18, "SIHHI")
        for q in ((0, 0, W, e), (0, D - e, W, D), (0, e, e, D - e), (W - e, e, W, D - e)):
            box(*q, 0.18, H, "SIHHI")
    elif k in ("wardrobe", "shelf") and W > 0.7:
        n = max(2, round(W / 0.6))
        box(0, 0, W, D - 0.025, 0, H)
        for i in range(n):
            box(W * i / n + 0.004, D - 0.025, W * (i + 1) / n - 0.004, D, 0.06, H - 0.02)
    elif k == "tv":
        box(0, 0, W, D, 0.05, H)
        box(W * 0.15, 0.04, W * 0.85, 0.08, H + 0.05, H + 0.05 + min(0.8, W * 0.4), "METAL")
    elif k == "lamp":
        c = (W / 2, D / 2)
        box(c[0] - 0.02, c[1] - 0.02, c[0] + 0.02, c[1] + 0.02, 0, H - 0.3, "METAL")
        r = min(W, D) / 2
        box(c[0] - r, c[1] - r, c[0] + r, c[1] + r, H - 0.3, H, "SIHHI")
    elif k == "bench":
        legs(H - 0.1, 0.05, 0.02, "METAL")
        box(0, 0, W, D, H - 0.1, H, "KUMAS")
    elif k in ("wc", "shower", "washer", "fridge"):
        box(0, 0, W, D, 0, H, "SIHHI" if k != "fridge" else "METAL")
    else:
        box(0, 0, W, D, 0, H)
    return out


def balcony_rail(rect, glass=True) -> list:
    """[(kind, outline, height above the floor, height)] round a balcony; rect: at the wall, at the wall, outside, outside."""
    a, b, c, d = rect
    out = []
    t = 0.05

    def strip(p, q, inward, z0, z1, kind, wide=t):
        out.append((kind, [p, q, (q[0] + inward[0] * wide, q[1] + inward[1] * wide), (p[0] + inward[0] * wide, p[1] + inward[1] * wide)], z0, z1 - z0))
    L, D = _len(a, b), _len(b, c)
    along = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    away = ((c[0] - b[0]) / D, (c[1] - b[1]) / D)
    move = lambda p, u, v: (p[0] + along[0] * u + away[0] * v, p[1] + along[1] * u + away[1] * v)      # noqa: E731
    for p, q, inward in ((d, c, (-away[0], -away[1])), (a, move(d, 0, -t), along), (b, move(c, 0, -t), (-along[0], -along[1]))):
        strip(p, q, inward, 1.02, 1.10, "METAL")
        if glass:
            m = ((inward[0]) * 0.015, inward[1] * 0.015)
            strip((p[0] + m[0], p[1] + m[1]), (q[0] + m[0], q[1] + m[1]), inward, 0.06, 1.02, "CAM", 0.02)
        else:
            n = max(2, int(_len(p, q) / 0.12))
            for i in range(n + 1):
                f = i / n * (1 - 0.02 / _len(p, q))
                s = (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)
                e = (s[0] + (q[0] - p[0]) / _len(p, q) * 0.02, s[1] + (q[1] - p[1]) / _len(p, q) * 0.02)
                strip(s, e, inward, 0.0, 1.02, "METAL", 0.02)
    return out


def _len(p, q):
    return ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5 or 1e-9
