"""A plan sheet as it is drawn: what comes first, what after it. gui/live_plan.py draws it line by line before the user's eyes.

    steps(drawing)   {"title", "bounds", "steps": [(words, [stroke, ...]), ...]}      in metres of the building, y upwards
    stroke           ("line", rgb, pen, (a, b)) | ("poly", rgb, pen, (points, closed, filled)) | ("arc", rgb, pen, (centre, r, from, to))
                     | ("circle", rgb, pen, (centre, r, filled)) | ("text", rgb, pen, (point, words, height, align, turned))

Everything on the sheet is here and nothing else: the finished drawing is the sheet itself. No Qt.
"""
from __future__ import annotations

ORDER = ("Akslar", "Kolonlar", "Duvarlar", "Kapı ve pencereler", "Merdiven", "Mobilya", "Taramalar", "Yazılar", "Ölçüler")
_BY_LAYER = {"AXIS2": 0, "0002": 0, "COLUMN4": 1, "duvar": 2, "020": 2, "06": 2, "030": 2, "KESİT": 0, "YENİ_PARSEL_SINIR": 0, "0.20": 3, "kap-penc": 3, "MERDİVEN": 4, "02": 4, "furniture": 5, "TEFRİŞ": 5,
             "HATCH": 6, "TARAMA": 6}


def rank(kind: str, layer: str) -> int:
    return 8 if kind == "dim" else 7 if kind == "text" else 6 if kind == "hatch" else _BY_LAYER.get(layer, 5)


def steps(d) -> dict:
    from core import arch_office as ao, office_style as st
    rows: list[list] = [[] for _ in ORDER]
    for kind, layer, data in d.items:
        one = ao.Drawing("")
        one.items = [(kind, layer, data)]
        put = rows[rank(kind, layer)]
        for k, lay, v in ao.flat_items(one):
            _c, weight, rgb = st.LAYERS.get(lay, (7, 20, (30, 30, 30)))
            pen = (25 if weight < 0 else weight) / 100
            if k == "line":
                put.append((k, rgb, pen, (tuple(v[0]), tuple(v[1]))))
            elif k == "poly":
                put.append((k, rgb, pen, ([tuple(p) for p in v[0]], bool(v[1]), bool(v[2]))))
            elif k == "arc":
                put.append((k, rgb, pen, (tuple(v[0]), *map(float, v[1:4]))))
            elif k == "circle":
                put.append((k, rgb, pen, (tuple(v[0]), float(v[1]), bool(v[2]))))
            elif k == "text":
                put.append((k, rgb, pen, (tuple(v[0]), str(v[1]), float(v[2]), v[3], float(v[4]))))

    def place(s):
        """From left to right, as a hand goes."""
        v = s[3]
        p = v[0][0] if s[0] == "poly" else v[0]
        return round(p[0]), -p[1]
    return {"title": str(d.title), "bounds": tuple(float(v) for v in d.bounds()), "steps": [(w, sorted(r, key=place)) for w, r in zip(ORDER, rows) if r]}
