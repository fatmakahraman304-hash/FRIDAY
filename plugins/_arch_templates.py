"""Ready, checked building plans FRIDAY falls back on when the model cannot write one.

Before this, "Blender'da havuzlu modern villa yap" with a model that returned no usable plan (a free model on the
user's FreeLLMAPI, a full quota …) dropped the architecture engine and asked the model for a free-form script —
which came back as a few floating boxes and spheres. Now the request's own words (floors, pool, garden, roof,
apartment, modern) pick and adapt one of these plans, and the engine builds it exactly.
"""
from __future__ import annotations

import copy
import re

MODERN_VILLA = {
 "name": "Modern villa",
 "floors": 2,
 "floor_height": 3.3,
 "footprint": [
  [
   -10,
   -5.5
  ],
  [
   10,
   -5.5
  ],
  [
   10,
   5.5
  ],
  [
   -10,
   5.5
  ]
 ],
 "floor_footprints": {
  "1": [
   [
    -10,
    -5.5
   ],
   [
    3,
    -5.5
   ],
   [
    3,
    5.5
   ],
   [
    -10,
    5.5
   ]
  ]
 },
 "rooms": [
  {
   "name": "Salon",
   "rect": [
    -9.75,
    -5.25,
    0,
    1
   ]
  },
  {
   "name": "Mutfak",
   "rect": [
    0,
    -5.25,
    9.75,
    1
   ]
  },
  {
   "name": "Hol",
   "rect": [
    -9.75,
    1,
    -3,
    5.25
   ]
  },
  {
   "name": "Merdiven",
   "rect": [
    -3,
    1,
    -0.25,
    5.25
   ]
  },
  {
   "name": "Misafir odası",
   "rect": [
    -0.25,
    1,
    9.75,
    5.25
   ]
  }
 ],
 "floor_rooms": {
  "1": [
   {
    "name": "Yatak 1",
    "rect": [
     -9.75,
     -5.25,
     -3,
     1
    ]
   },
   {
    "name": "Yatak 2",
    "rect": [
     -3,
     -5.25,
     2.75,
     1
    ]
   },
   {
    "name": "Banyo",
    "rect": [
     -9.75,
     1,
     -3,
     5.25
    ]
   },
   {
    "name": "Merdiven",
    "rect": [
     -3,
     1,
     -0.25,
     5.25
    ]
   },
   {
    "name": "Giyinme",
    "rect": [
     -0.25,
     1,
     2.75,
     5.25
    ]
   }
  ]
 },
 "windows": {
  "sides": [
   "front",
   "back",
   "left",
   "right"
  ]
 },
 "entrance": {
  "side": "front",
  "x": -7.6,
  "width": 1.4,
  "height": 2.6,
  "canopy": False
 },
 "stairs": {
  "rect": [
   -2.8,
   1.2,
   -0.45,
   5.1
  ]
 },
 "roof": {
  "type": "flat"
 },
 "style": {
  "facade": "modern"
 },
 "modern": {
  "glazing": "full",
  "overhang": 1.1,
  "overhang_sides": [
   "front",
   "back",
   "left",
   "right"
  ],
  "frames": [
   "front"
  ],
  "frame_floors": [
   1
  ],
  "cladding": [
   {
    "material": "wood",
    "floors": [
     1
    ],
    "sides": [
     "front",
     "left",
     "right",
     "back"
    ]
   }
  ],
  "louvers": [
   {
    "sides": [
     "front"
    ],
    "floors": [
     1
    ],
    "span": [
     0.62,
     0.98
    ],
    "spacing": 0.14
   }
  ]
 },
 "pool": {
  "rect": [
   -3,
   -15.5,
   9,
   -10.5
  ],
  "depth": 1.4,
  "loungers": 4,
  "infinity": "front",
  "deck": 1.8
 },
 "landscape": {
  "tree": "birch",
  "trees": [
   [
    -13.5,
    -9,
    8.5
   ],
   [
    13.5,
    -7.5,
    9
   ],
   [
    -14,
    3,
    7.5
   ],
   [
    14,
    4,
    8
   ],
   [
    11.5,
    -18,
    7
   ]
  ],
  "hedges": [
   [
    -12.5,
    -16.8,
    -5.5,
    -16.0
   ]
  ],
  "planters": [
   [
    -9.6,
    -8.5,
    -6.2,
    -7.5
   ]
  ],
  "path": True
 }
}

APARTMENT = {
 "name": "Apartman",
 "width": 16,
 "depth": 11,
 "floors": 4,
 "floor_height": 3.0,
 "rooms": [
  {
   "name": "Merdiven holü",
   "rect": [
    -1.5,
    -5.25,
    1.5,
    5.25
   ]
  },
  {
   "name": "Daire A salon",
   "rect": [
    -7.75,
    -5.25,
    -1.5,
    0.5
   ]
  },
  {
   "name": "Daire A yatak",
   "rect": [
    -7.75,
    0.5,
    -4.5,
    5.25
   ]
  },
  {
   "name": "Daire A mutfak",
   "rect": [
    -4.5,
    0.5,
    -1.5,
    5.25
   ]
  },
  {
   "name": "Daire B salon",
   "rect": [
    1.5,
    -5.25,
    7.75,
    0.5
   ]
  },
  {
   "name": "Daire B yatak",
   "rect": [
    4.5,
    0.5,
    7.75,
    5.25
   ]
  },
  {
   "name": "Daire B mutfak",
   "rect": [
    1.5,
    0.5,
    4.5,
    5.25
   ]
  }
 ],
 "windows": {
  "width": 1.4,
  "height": 1.5,
  "sill": 0.9,
  "spacing": 3.2
 },
 "entrance": {
  "side": "front",
  "x": 0.0,
  "width": 1.6,
  "height": 2.5
 },
 "balconies": {
  "side": "front",
  "width": 3.4,
  "depth": 1.4,
  "from_floor": 1,
  "positions": [
   -4.6,
   4.6
  ],
  "rail": "glass"
 },
 "stairs": {
  "rect": [
   -1.2,
   1.0,
   1.2,
   5.0
  ]
 },
 "roof": {
  "type": "gable",
  "pitch": 30,
  "overhang": 0.5
 },
 "style": {
  "facade": "plaster",
  "facade_color": [
   0.85,
   0.8,
   0.7
  ]
 }
}

_NUM = {"bir": 1, "tek": 1, "iki": 2, "üç": 3, "uc": 3, "dört": 4, "dort": 4, "beş": 5, "bes": 5, "altı": 6, "alti": 6,
        "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10}


def floors_in(text: str) -> int | None:
    m = re.search(r"(\d+|bir|tek|iki|üç|uc|dört|dort|beş|bes|altı|alti|yedi|sekiz|dokuz|on)\s*-?\s*kat", text, re.I)
    if not m:
        return None
    w = m.group(1).lower()
    return int(w) if w.isdigit() else _NUM.get(w)


def _has(text, *words):
    return any(re.search(r"\b" + w, text, re.I) for w in words)


def fallback_plan(request: str) -> dict:
    """A plan from the request's own words — only what it names (no pool or trees unless asked)."""
    text = str(request or "")
    if _has(text, "apartman", "apartment", "daire", "blok"):
        plan = copy.deepcopy(APARTMENT)
        n = floors_in(text)
        if n:
            plan["floors"] = max(2, min(12, n))
        if not _has(text, "balkon"):
            plan.pop("balconies", None)
        plan["name"] = "Apartman"
    else:
        plan = copy.deepcopy(MODERN_VILLA)
        n = floors_in(text) or 2
        n = max(1, min(4, n))
        plan["floors"] = n
        if n == 1:
            for k in ("floor_footprints", "floor_rooms", "stairs"):
                plan.pop(k, None)
            plan["rooms"] = [r for r in plan["rooms"] if r["name"] != "Merdiven"] + \
                [{"name": "Yatak", "rect": [-3, 1, -0.25, 5.25]}]
            plan["modern"]["frame_floors"] = [0]
            plan["modern"]["cladding"][0]["floors"] = [0]
            plan["modern"]["louvers"][0]["floors"] = [0]
        else:
            upper = plan["floor_footprints"]["1"]
            rooms = plan["floor_rooms"]["1"]
            for k in range(2, n):
                plan["floor_footprints"][str(k)] = upper
                plan["floor_rooms"][str(k)] = rooms
            top = list(range(1, n))
            plan["modern"]["frame_floors"] = top
            plan["modern"]["cladding"][0]["floors"] = top
            plan["modern"]["louvers"][0]["floors"] = top
        if not _has(text, "havuz", "pool"):
            plan.pop("pool", None)
        if not _has(text, "bahçe", "bahce", "ağaç", "agac", "peyzaj", "garden", "tree", "çit", "cit"):
            plan.pop("landscape", None)
        if _has(text, "beşik", "besik", "kırma", "kirma", "kiremit", "eğimli", "egimli"):
            plan["roof"] = {"type": "hip" if _has(text, "kırma", "kirma") else "gable", "pitch": 30, "overhang": 0.6}
            plan["modern"].pop("overhang_sides", None)
        if _has(text, "klasik", "geleneksel", "tuğla", "tugla"):
            plan["style"] = {"facade": "brick" if _has(text, "tuğla", "tugla") else "plaster"}
            plan.pop("modern", None)
        plan["name"] = "Villa" if _has(text, "villa") else "Ev"
    plan["brief"] = text[:300]
    plan["fallback"] = True
    return plan
