"""A site of several blocks in Blender: each different building is built once, the others are copies that share its shapes, every block hangs on a
handle of its own ("A Blok") so it is moved as one thing; the road, the parking and the garden come from plugins/_arch_campus.py.

Runs after the kit, _blender_arch.py and _blender_modern.py in the same names; building() and room_lights() take a site from here on too."""


def _campus():
    import sys
    import types
    mod = sys.modules.get("_arch_campus")
    if mod is None:
        path = Path(sys.modules["_arch_layout"].__file__).with_name("_arch_campus.py")
        mod = types.ModuleType("_arch_campus")
        mod.__file__ = str(path)
        sys.modules["_arch_campus"] = mod
        exec(compile(path.read_text(encoding="utf8"), str(path), "exec"), mod.__dict__)
    return mod


_one_building, _one_lights, _one_inside = building, room_lights, interior_camera


def building(plan):
    if not (isinstance(plan, dict) and isinstance(plan.get("campus"), dict) and plan["campus"].get("blocks")):
        return _one_building(plan)
    return _site(plan)


def _handle(block):
    h = bpy.data.objects.new(block["label"], None)
    bpy.context.scene.collection.objects.link(h)
    h.empty_display_type, h.empty_display_size = "PLAIN_AXES", 2.0
    h.location = (*block["at"], 0.0)
    h.rotation_euler = (0.0, 0.0, math.radians(block["turn"]))
    h["friday_block"] = block["name"]
    return h


def _hang(objects, handle, label):
    """The parts of a block on its handle, named after it."""
    inside = set(objects)
    for o in objects:
        if o.parent is None or o.parent not in inside:
            o.parent = handle
        o.name = f"{label} · {o.get('friday_part') or o.name}"[:60]


def _copies(objects, handle, label):
    """The same parts once more: their shapes and materials are shared, so ten blocks weigh like one."""
    twin = {}
    for o in objects:
        c = o.copy()
        bpy.context.scene.collection.objects.link(c)
        twin[o] = c
    for o, c in twin.items():
        c.parent = twin.get(o.parent, handle)
        c.name = f"{label} · {o.get('friday_part') or o.name}"[:60]
        for m in c.modifiers:                                         # an opening is cut by the copy's own cutter
            if getattr(m, "object", None) in twin:
                m.object = twin[m.object]
    return list(twin.values())


def _site(plan):
    C = _campus()
    scene = bpy.context.scene
    root, holes, top = None, [], 0.0
    for own, group in C.kinds(plan):
        before = set(scene.objects)
        r = _one_building(own)
        own_holes = [tuple(h) for h in (r.get("friday_holes") or [])]
        top = max(top, r["friday_bbox"][5])
        if root is None:
            root = r
        else:
            bpy.data.objects.remove(r, do_unlink=True)
        parts = [o for o in scene.objects if o not in before and o is not root]
        for o in parts:
            o["friday_part"] = o.name
        for k, block in enumerate(group):
            handle = _handle(block)
            _copies(parts, handle, block["label"]) if k else None
            for h in own_holes:
                pts = [C.spot(block, x, y) for x, y in ((h[0], h[1]), (h[2], h[1]), (h[2], h[3]), (h[0], h[3]))]
                holes.append((min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)))
            block["handle"] = handle
        _hang(parts, group[0]["handle"], group[0]["label"])
    _grounds(C, plan)
    around = [C.outline(b, 1.5) for b in C.placed(plan)]
    root.name = str(plan.get("name") or "Site")[:50] + " sitesi"
    root["friday_bbox"] = [min(q[0] for q in around), min(q[1] for q in around), 0.0, max(q[2] for q in around), max(q[3] for q in around), float(top)]
    root["friday_holes"] = [list(h) for h in holes]
    root["friday_plan"] = json.dumps(plan, ensure_ascii=False)
    bpy.context.view_layer.update()
    return root


def _grounds(C, plan):
    looks = {"ASFALT": lambda: stone("Asfalt", (0.06, 0.06, 0.065)), "PARKE": lambda: pavers("Parke taşı", (0.46, 0.44, 0.41), 0.4), "CIZGI": lambda: paint("Yol çizgisi", (0.85, 0.85, 0.82), 0.6, 0.0),
             "SU": lambda: paint("Engelli işareti", (0.05, 0.2, 0.6), 0.6, 0.0), "KUM": lambda: stone("Oyun zemini", (0.62, 0.34, 0.16)), "AHSAP": lambda: wood("Bahçe ahşabı", (0.4, 0.24, 0.12)),
             "TAS": lambda: stone("Bahçe duvarı taşı", (0.6, 0.56, 0.5))}
    made, count = {}, {}
    for kind, name, poly, z0, h in C.solids(plan):
        if kind in ("CIM", "YAPRAK") or name == "Ağaç gövdesi":            # the lawn is outdoor()'s, the trees are real ones
            continue
        count[name] = count.get(name, 0) + 1
        o = _prism(f"{name} {count[name]}", poly if area2_(poly) > 0 else poly[::-1], max(z0, -0.004), z0 + h)
        assign(o, made.setdefault(kind, None) or made.update({kind: looks[kind]()}) or made[kind])
    first = {}
    for k, (x, y, h) in enumerate(plan["campus"]["site"]["trees"]):          # three trees, grown again at every spot
        seed = k % 3
        if seed not in first:
            first[seed] = [(o, h) for o in tree(f"Ağaç {k + 1}", 0.0, 0.0, h, "round", seed + 1)]
            handle = _tree_handle(k, x, y, 1.0, k * 47 % 360)
            for o, _h in first[seed]:
                o.parent = handle
            continue
        handle = _tree_handle(k, x, y, h / first[seed][0][1], k * 47 % 360)
        for o, _h in first[seed]:
            c = o.copy()
            bpy.context.scene.collection.objects.link(c)
            c.parent = handle
            c.name = f"Ağaç {k + 1} " + o.name.split(" ", 2)[-1]


def _tree_handle(k, x, y, size_, turn):
    h = bpy.data.objects.new(f"Ağaç {k + 1} yeri", None)
    bpy.context.scene.collection.objects.link(h)
    h.empty_display_size = 0.5
    h.location, h.scale, h.rotation_euler = (x, y, 0.0), (size_,) * 3, (0.0, 0.0, math.radians(turn))
    h["friday_plant"] = True
    return h


def _handles():
    return {o["friday_block"]: o for o in bpy.context.scene.objects if o.get("friday_block")}


def room_lights(b, warmth=(1.0, 0.8, 0.6), watts_m2=6.0):
    """On a site the lamps burn in every block; many lamps are slow to draw, so past six blocks only the nearest six have them."""
    plan = b.plan
    if not (isinstance(plan, dict) and isinstance(plan.get("campus"), dict)):
        return _one_lights(b, warmth, watts_m2)
    C, out, at = _campus(), [], _handles()
    for block in sorted(C.placed(plan), key=lambda q: q["at"][1])[:6]:
        made = _one_lights(_layout().Building(block["plan"]), warmth, watts_m2)
        _hang(made, at[block["name"]], block["label"])
        out += made
    return out


def interior_camera(b, *args, **kw):
    cam = _one_inside(b, *args, **kw)
    plan = b.plan
    if cam is not None and isinstance(plan, dict) and isinstance(plan.get("campus"), dict):          # into the first block that is built so
        C = _campus()
        block = next((q for q in C.placed(plan) if q["name"] not in plan["campus"].get("types", {})), None) or C.placed(plan)[0]
        a = math.radians(block["turn"])
        c, s = math.cos(a), math.sin(a)
        _move_new([cam], ((c, -s, block["at"][0]), (s, c, block["at"][1])))
    return cam
