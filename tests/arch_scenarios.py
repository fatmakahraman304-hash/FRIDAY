"""25 buildings for the architecture tests: shapes, storeys, roofs, sites, pools, furniture, curved walls."""
import copy
import json
from pathlib import Path

HERE = Path(__file__).parent


def rooms(x0, y0, x1, y1, stairs=True):
    mx, my = round(x0 + (x1 - x0) * 0.55, 2), round((y0 + y1) / 2 + 0.3, 2)
    out = [{"name": "Salon", "rect": [x0, y0, mx, my]}, {"name": "Mutfak", "rect": [mx, y0, x1, my]},
           {"name": "Hol", "rect": [x0, my, round(x1 - 3, 2), y1]}]
    out.append({"name": "Merdiven" if stairs else "Banyo", "rect": [round(x1 - 3, 2), my, x1, y1]})
    return out


def rect_plan(w=12, d=9, floors=2, **more):
    x, y = w / 2 - 0.25, d / 2 - 0.25
    r = rooms(-x, -y, x, y, floors > 1)
    p = {"name": "Ev", "width": w, "depth": d, "floors": floors, "floor_height": 3.0, "wall": 0.25, "rooms": r,
         "windows": {"width": 1.4, "height": 1.5, "sill": 0.9, "spacing": 3.2, "sides": ["front", "back", "left"]},
         "entrance": {"side": "front", "x": -1.7, "width": 1.4, "height": 2.4, "canopy": True},
         "roof": {"type": "gable", "pitch": 30, "overhang": 0.5}, "style": {"facade": "plaster"}}
    if floors > 1:
        s = r[-1]["rect"]
        p["stairs"] = {"rect": [round(s[0] + 0.2, 2), round(s[1] + 0.1, 2), round(s[2] - 0.2, 2), round(s[3] - 0.1, 2)]}
    p.update(more)
    return p


L = [[-8, -6], [8, -6], [8, 0], [0, 0], [0, 6], [-8, 6]]
U = [[-9, -6], [9, -6], [9, 6], [4, 6], [4, -1], [-4, -1], [-4, 6], [-9, 6]]
T = [[-9, 0], [-9, 6], [9, 6], [9, 0], [3, 0], [3, -7], [-3, -7], [-3, 0]]
ANGLED = [[-7, -5], [6, -5], [9, 1], [5, 6], [-7, 6]]
CURVED = [[-7, -5], [4, -5], {"arc": {"center": [4, 0], "radius": 5, "from": -90, "to": 90}}, [-7, 5]]


def shape(foot, **more):
    p = rect_plan(12, 9, 1, **more)
    p.pop("width"), p.pop("depth")
    p["footprint"] = foot
    p["rooms"] = [{"name": "Salon", "rect": [-6.5, 0.4, -1.2, 5.4]}] if foot is not T else [{"name": "Salon", "rect": [-8, 0.6, 0, 5.5]}]
    return p


def scenarios():
    villa = json.loads((HERE / "data_modern_villa.json").read_text(encoding="utf-8"))
    site = {"boundary": [[-14, -14], [14, -14], [14, 14], [-14, 14]], "setbacks": {"front": 5, "side": 3, "back": 3}, "road": "front",
            "north": 0}
    s = {
        "tek kat düz çatı": rect_plan(10, 8, 1, roof={"type": "flat"}),
        "iki kat beşik": rect_plan(),
        "üç kat kırma": rect_plan(13, 10, 3, roof={"type": "hip", "pitch": 28, "overhang": 0.6}),
        "kare beşik": rect_plan(10, 10, 1),
        "kare kırma": rect_plan(10, 10, 2, roof={"type": "hip", "pitch": 30, "overhang": 0.4}),
        "L beşik": shape(L), "L kırma": shape(L, roof={"type": "hip", "pitch": 30, "overhang": 0.5}),
        "U düz": shape(U, roof={"type": "flat"}), "U beşik": shape(U),
        "T beşik": shape(T), "açılı duvar": shape(ANGLED, roof={"type": "flat"}), "eğri duvar": shape(CURVED, roof={"type": "flat"}),
        "balkonlu": rect_plan(14, 9, 3, balconies={"side": "front", "width": 3, "depth": 1.4, "from_floor": 1, "positions": [-4, 3.5], "rail": "glass"}),
        "yan balkon": rect_plan(12, 10, 2, balconies={"side": "left", "width": 3, "depth": 1.2, "from_floor": 1, "positions": [2.2]}),
        "geri çekilmiş üst kat": rect_plan(14, 10, 3, floor_footprints={"2": [[-7, -2], [4, -2], [4, 5], [-7, 5]]}, roof={"type": "flat"}),
        "kata göre plan": rect_plan(12, 9, 2, floor_rooms={"1": [{"name": "Yatak", "rect": [-5.75, -4.25, 0, 4.25]}, {"name": "Merdiven", "rect": [0, -4.25, 5.75, 4.25]}]}),
        "U merdiven": rect_plan(12, 9, 2, stairs={"rect": [3, 0.6, 5.6, 4.1], "type": "u"}),
        "düz merdiven": rect_plan(14, 9, 2, stairs={"rect": [0.5, 2.6, 6.4, 3.9], "type": "straight"}),
        "yan giriş": rect_plan(12, 9, 2, entrance={"side": "right", "x": -2.0, "width": 1.3, "height": 2.3}),
        "arsalı": rect_plan(12, 12, 2, site=site),
        "modern villa": villa,
        "havuz ve bahçe": rect_plan(12, 8, 2, pool={"rect": [-4, -11, 3, -7.5], "depth": 1.4, "loungers": 3, "infinity": "front"},
                                    terrace={"rect": [-5, -7, 5, -4.2], "height": 0.2},
                                    landscape={"tree": "round", "trees": [[-9, 2, 6], [9, -3]], "hedges": [[-10, -12, -6, -11.4]],
                                               "planters": [[4.5, -6.5, 6, -5.8]], "path": True}),
        "mobilyalı": rect_plan(12, 9, 1, furniture={"Salon": [{"item": "sofa", "rect": [-5.5, -4, -3.3, -3.1]}, {"item": "tv", "rect": [-1, -2, -0.6, 0]}]}),
        "yalnız ön pencere": rect_plan(11, 8, 1, windows={"width": 1.2, "height": 1.4, "sill": 0.9, "spacing": 3, "sides": ["front"]}),
        "merkezden kaçık": {**rect_plan(10, 8, 1, roof={"type": "flat"}), "footprint": [[2, 1], [12, 1], [12, 9], [2, 9]],
                             "rooms": [{"name": "Salon", "rect": [2.25, 1.25, 7, 8.75]}, {"name": "Mutfak", "rect": [7, 1.25, 11.75, 8.75]}],
                             "entrance": {"side": "front", "x": 5.0, "width": 1.2, "height": 2.3}},
    }
    return copy.deepcopy(s)
