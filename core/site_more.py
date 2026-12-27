"""More of an architect's sums: an accessible ramp, the parking places a building owes, what a wall insulates, a pitched roof, daylight, a pool.

plugins/site_tools.py asks and says; here are the numbers. Rules that change are named with their source and the reader is sent to the text in force.
"""
from __future__ import annotations

import math

# TS 9111, table 1: up to this height (m) → the steepest slope allowed, as 1:n
RAMP = ((0.15, 12), (0.50, 14), (1.00, 16), (math.inf, 20))
FLIGHT = 10.0                                  # longer than this: a landing in between
# Otopark Yönetmeliği (25.3.2021): gross area of a flat up to (m²) → places for one flat
HOMES = ((80, 1 / 3), (120, 1 / 2), (180, 1), (math.inf, 2))
# λ, W/mK: usual design values; the product's own sheet comes first
LAMBDA = {"eps": .036, "strafor": .036, "karbonlu eps": .032, "xps": .034, "tasyunu": .037, "tas yunu": .037, "camyunu": .040, "cam yunu": .040, "poliuretan": .025, "pir": .023, "gazbeton": .11, "ytong": .11,
          "bims": .20, "tugla": .45, "delikli tugla": .33, "beton": 2.1, "betonarme": 2.5, "siva": 1.0, "alci": .51, "alcipan": .25, "ahsap": .13, "tas": 2.3, "seramik": 1.3, "sap": 1.4, "osb": .13}
SURFACE = {"duvar": .13 + .04, "cati": .10 + .04, "doseme": .17 + .04}        # Rsi + Rse, EN ISO 6946


def ramp(rise: float, landing: float = 1.5) -> dict:
    n = next(k for top, k in RAMP if rise <= top + 1e-9)
    run = rise * n
    flights = max(1, math.ceil(run / FLIGHT - 1e-9))
    return {"n": n, "percent": 100 / n, "run": run, "flights": flights, "each": run / flights, "total": run + (flights - 1) * landing, "landing": landing}


def parking(flats: list[tuple[int, float]]) -> tuple[int, list[tuple[int, float, float]]]:
    """[(how many, gross m²)] → (places, [(how many, m², places before rounding)]); each group of size is rounded up as the table counts it."""
    groups: dict = {}
    rows = []
    for count, area in flats:
        k = next(i for i, (top, _s) in enumerate(HOMES) if area < top or top == math.inf)
        groups[k] = groups.get(k, 0) + count
        rows.append((count, area, count * HOMES[k][1]))
    return sum(math.ceil(n * HOMES[k][1] - 1e-9) for k, n in groups.items()), rows


def conductivity(name: str) -> tuple[str, float] | None:
    from core.turkish import fold
    t = " ".join(fold(name).split())
    hit = max((k for k in LAMBDA if k in t), key=len, default="")
    return (hit, LAMBDA[hit]) if hit else None


def u_value(layers: list[tuple[float, float]], kind: str = "duvar") -> float:
    """[(cm, λ)] → W/m²K"""
    return 1 / (SURFACE[kind] + sum(cm / 100 / lam for cm, lam in layers))


def needed(layers: list[tuple[float, float]], lam: float, target: float, kind: str = "duvar") -> float:
    """cm of insulation that brings these layers to the target U; 0 when they are there already."""
    return max(0.0, (1 / target - 1 / u_value(layers, kind)) * lam * 100)


def roof(width: float, length: float, percent: float, eaves: float = 0.0, hipped: bool = False) -> dict:
    """A roof over width × length: two slopes, or hipped on all four sides; the ridge runs along the length."""
    w, ln = width + 2 * eaves, length + 2 * eaves
    if hipped and ln < w:
        w, ln = ln, w
    slope = math.hypot(1, percent / 100)
    height = w / 2 * percent / 100
    rafter = w / 2 * slope
    return {"height": width / 2 * percent / 100 if not hipped else min(width, length) / 2 * percent / 100, "over": height, "rafter": rafter, "area": w * ln * slope, "degrees": math.degrees(math.atan(percent / 100)),
            "ridge": ln - w if hipped else ln, "hip": math.hypot(math.hypot(w / 2, w / 2), height) if hipped else 0.0}


def daylight(floor: float, glass: float, depth: float = 0, head: float = 0) -> dict:
    """Glass to floor, and how deep the light of a window whose top is at `head` reaches (2–2.5 times)."""
    return {"ratio": glass / floor, "reach": head * 2.5 if head else 0.0, "deep": bool(head and depth and depth > head * 2.5)}


def pool(width: float, length: float, shallow: float, deep: float, litres_min: float = 25) -> dict:
    mean = (shallow + deep) / 2
    m3 = width * length * mean
    walls = 2 * length * mean + width * shallow + width * deep
    return {"m3": m3, "tiles": walls + width * math.hypot(length, deep - shallow), "hours": m3 * 1000 / litres_min / 60, "pump": m3 / 5}
