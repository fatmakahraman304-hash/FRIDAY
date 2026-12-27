/* Turns a blueprint (core/holo_blueprint.py has checked it) into meshes with real materials, part by part.
   A blueprint is data: nothing in it is ever run as code. */
(function () {
  'use strict';
  const T = THREE;
  const LOOK = {
    steel: { color: '#b9c0c7', metal: 1, rough: .28 }, dark_steel: { color: '#4d545c', metal: 1, rough: .38 }, iron: { color: '#3a3d41', metal: .85, rough: .62 },
    aluminium: { color: '#d3d7da', metal: 1, rough: .4 }, chrome: { color: '#dfe3e7', metal: 1, rough: .13 }, copper: { color: '#c8754a', metal: 1, rough: .28 },
    brass: { color: '#c9a24a', metal: 1, rough: .26 }, gold: { color: '#e3b04b', metal: 1, rough: .18 }, titanium: { color: '#8f8a86', metal: 1, rough: .34 },
    black: { color: '#121316', metal: .1, rough: .45 }, white: { color: '#eceae5', metal: 0, rough: .5 }, plastic: { color: '#3b4048', metal: 0, rough: .42, clear: .4 },
    rubber: { color: '#17181a', metal: 0, rough: .92 }, paint_red: { color: '#a3141a', metal: .35, rough: .3, clear: 1 }, paint_blue: { color: '#17407e', metal: .35, rough: .3, clear: 1 },
    glass: { color: '#cfe4ea', metal: 0, rough: .05, glass: .88 }, dark_glass: { color: '#22303a', metal: 0, rough: .06, glass: .55 }, water: { color: '#2b7f9e', metal: 0, rough: .08, glass: .5 },
    wood: { color: '#8a5a34', metal: 0, rough: .62 }, light_wood: { color: '#c39a68', metal: 0, rough: .6 }, concrete: { color: '#a9a69f', metal: 0, rough: .9 },
    plaster: { color: '#ece7dd', metal: 0, rough: .88 }, stone: { color: '#8d8577', metal: 0, rough: .86 }, brick: { color: '#94523c', metal: 0, rough: .88 },
    tile: { color: '#5b3a30', metal: 0, rough: .7 }, grass: { color: '#4d6b36', metal: 0, rough: .97 }, earth: { color: '#5b4632', metal: 0, rough: .97 },
    leather: { color: '#5a3322', metal: 0, rough: .6 }, fabric: { color: '#6f7277', metal: 0, rough: .95 }, bone: { color: '#e2d6bd', metal: 0, rough: .6 },
    muscle: { color: '#9d3a35', metal: 0, rough: .5, clear: .3 }, skin: { color: '#cf9b7c', metal: 0, rough: .6 }, leaf: { color: '#3f7a35', metal: 0, rough: .7 },
    glow_blue: { color: '#6fd0ff', glow: 2.4 }, glow_orange: { color: '#ff8a3a', glow: 2.4 }, glow_white: { color: '#fff4e0', glow: 2 }, glow_red: { color: '#ff3b30', glow: 2.2 }, glow_green: { color: '#5dff9b', glow: 2 }
  };
  function material(def) {
    const d = def || LOOK.steel, m = new T.MeshPhysicalMaterial({
      color: d.color || '#b9c0c7', metalness: d.metal ?? 0, roughness: d.rough ?? .5, side: T.DoubleSide,
      clearcoat: d.clear || 0, clearcoatRoughness: .12
    });
    if (d.glass) { m.transparent = true; m.opacity = 1 - d.glass * .93; m.depthWrite = false; m.envMapIntensity = 1.6; }
    if (d.glow) { m.emissive = new T.Color(d.color); m.emissiveIntensity = d.glow; m.metalness = 0; m.roughness = .6; }
    return m;
  }
  const V2 = p => new T.Vector2(p[0], p[1]), V3 = p => new T.Vector3(p[0], p[1], p[2]);
  function outline(points, holes) {
    const s = new T.Shape(points.map(V2));
    for (const h of holes || []) s.holes.push(new T.Path(h.map(V2)));
    return s;
  }
  function circle(r, n) { return Array.from({ length: n }, (_, i) => [Math.cos(i / n * Math.PI * 2) * r, Math.sin(i / n * Math.PI * 2) * r]); }
  function upright(shape, h, bevel, curve) {                                   // an outline seen from above, raised by h, its middle at 0
    const b = Math.min(bevel || 0, h * .45);
    const g = new T.ExtrudeGeometry(shape, { depth: Math.max(1e-4, h - 2 * b), bevelEnabled: b > 0, bevelThickness: b, bevelSize: b, bevelOffset: -b, bevelSegments: 3, curveSegments: curve || 24 });
    g.translate(0, 0, b - h / 2); g.rotateX(-Math.PI / 2);
    return g;
  }
  function gear(s) {
    const n = Math.max(6, Math.round(s.teeth || 24)), r = s.r, d = s.tooth || r * 2 / n * 1.1, pts = [];
    for (let i = 0; i < n; i++) for (const [f, out] of [[0, 0], [.22, 0], [.36, 1], [.64, 1], [.78, 0]]) {
      const a = (i + f) / n * Math.PI * 2, q = out ? r : r - d;
      pts.push([Math.cos(a) * q, Math.sin(a) * q]);
    }
    return upright(outline(pts, s.hole ? [circle(s.hole, 40).reverse()] : []), s.h, s.h * .06);
  }
  function blade(s) {                                                          // an aerofoil that twists and narrows towards its tip; grows along +y
    const rows = 14, around = 22, L = s.len, c0 = s.chord, c1 = s.tip ?? c0 * .7, th = s.thick || .1, tw = (s.twist ?? 35) * Math.PI / 180, p0 = (s.pitch ?? 35) * Math.PI / 180;
    const pos = [], idx = [];
    for (let i = 0; i <= rows; i++) {
      const t = i / rows, c = c0 + (c1 - c0) * t + Math.sin(t * Math.PI) * c0 * .1, a = p0 + tw * t;
      for (let j = 0; j < around; j++) {
        const u = j / around * Math.PI * 2, x = Math.cos(u) * .5, q = x + .5, y = Math.sin(u) * th * .9 * Math.sqrt(Math.max(.02, 1 - q * .85)) + Math.sin(q * Math.PI) * .09;
        const X = x * c, Z = y * c;
        pos.push(X * Math.cos(a) - Z * Math.sin(a), t * L, X * Math.sin(a) + Z * Math.cos(a));
      }
    }
    for (let i = 0; i < rows; i++) for (let j = 0; j < around; j++) {
      const a = i * around + j, b = i * around + (j + 1) % around, c = a + around, d = b + around;
      idx.push(a, c, b, b, c, d);
    }
    const tip = rows * around;
    for (let j = 1; j < around - 1; j++) { idx.push(tip, tip + j + 1, tip + j); idx.push(0, j, j + 1); }
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
    return g;
  }
  class Coil extends T.Curve {
    constructor(r, h, n) { super(); this.r = r; this.h = h; this.n = n; }
    getPoint(t, out = new T.Vector3()) { const a = t * this.n * Math.PI * 2; return out.set(Math.cos(a) * this.r, (t - .5) * this.h, Math.sin(a) * this.r); }
  }
  const MAKE = {
    box: s => s.round ? new T.RoundedBoxGeometry(s.size[0], s.size[1], s.size[2], 4, Math.min(s.round, Math.min(...s.size) * .49)) : new T.BoxGeometry(...s.size),
    cylinder: s => {
      const r = s.r, top = s.top ?? r, h = s.h;
      if (s.hole) {
        const k = Math.min(s.hole, r * .99), kt = Math.min(s.hole, top * .99);
        return new T.LatheGeometry([[k, -h / 2], [r, -h / 2], [r, -h / 2], [top, h / 2], [top, h / 2], [kt, h / 2], [kt, h / 2], [k, -h / 2]].map(V2), 72);
      }
      const b = s.round ? Math.min(s.round, h * .45, Math.max(1e-4, Math.min(r, top || r)) * .9) : 0;
      if (b) {
        const p = [[0, -h / 2]];
        for (let i = 0; i <= 6; i++) p.push([r - b + Math.sin(i / 6 * Math.PI / 2) * b, -h / 2 + b - Math.cos(i / 6 * Math.PI / 2) * b]);
        for (let i = 0; i <= 6; i++) p.push([top - b + Math.cos(i / 6 * Math.PI / 2) * b, h / 2 - b + Math.sin(i / 6 * Math.PI / 2) * b]);
        p.push([0, h / 2]);
        return new T.LatheGeometry(p.map(V2), 72);
      }
      return new T.CylinderGeometry(top, r, h, s.sides || 72);
    },
    sphere: s => { const g = new T.SphereGeometry(s.r, 64, 40, 0, Math.PI * 2, 0, Math.PI * (s.part ?? 1)); if (s.scale) g.scale(...s.scale); return g; },
    torus: s => { const g = new T.TorusGeometry(s.r, s.wire, 24, 96, (s.arc ?? 360) * Math.PI / 180); g.rotateX(Math.PI / 2); return g; },
    cone: s => new T.ConeGeometry(s.r, s.h, s.sides || 72),
    capsule: s => new T.CapsuleGeometry(s.r, s.h, 12, 40),
    lathe: s => new T.LatheGeometry(s.points.map(V2), 96, 0, (s.arc ?? 360) * Math.PI / 180),
    extrude: s => upright(outline(s.points, s.holes), s.h, s.bevel),
    tube: s => new T.TubeGeometry(new T.CatmullRomCurve3(s.points.map(V3), !!s.closed, 'centripetal'), Math.min(320, 24 * s.points.length), s.r, 20, !!s.closed),
    coil: s => new T.TubeGeometry(new Coil(s.r, s.h, s.turns), Math.min(900, Math.round(s.turns * 48)), s.wire, 12),
    gear, blade
  };
  const E = new T.Euler(), Q = new T.Quaternion(), ONE = new T.Vector3(1, 1, 1);
  function place(s) {
    const m = new T.Matrix4(), r = s.rot || [0, 0, 0], k = Math.PI / 180;
    return m.compose(V3(s.at || [0, 0, 0]), new T.Quaternion().setFromEuler(E.set(r[0] * k, r[1] * k, r[2] * k)), ONE);
  }
  function copies(s) {
    const own = place(s), rep = s.repeat;
    if (!rep) return [own];
    const out = [];
    for (let i = 0; i < rep.n; i++) {
      if (rep.step) out.push(new T.Matrix4().makeTranslation(rep.step[0] * i, rep.step[1] * i, rep.step[2] * i).multiply(own));
      else {
        const axis = rep.around === 'x' ? new T.Vector3(1, 0, 0) : rep.around === 'z' ? new T.Vector3(0, 0, 1) : new T.Vector3(0, 1, 0);
        out.push(new T.Matrix4().makeRotationFromQuaternion(Q.setFromAxisAngle(axis, (rep.arc ?? 360) * Math.PI / 180 * i / rep.n)).multiply(own));
      }
    }
    return out;
  }
  /* → [{name, info, group, explode, spin, move, meshes}] with one mesh for each material of a part */
  window.holoBuild = function (plan) {
    const cache = {}, get = name => cache[name] ||= material((plan.materials || {})[name] || LOOK[name] || LOOK.steel);
    return plan.parts.map(part => {
      const byLook = new Map();
      for (const s of part.shapes) {
        let g = MAKE[s.type](s);
        g = g.index ? g.toNonIndexed() : g;
        for (const n of Object.keys(g.attributes)) if (n !== 'position' && n !== 'normal') g.deleteAttribute(n);
        if (!byLook.has(s.mat)) byLook.set(s.mat, []);
        for (const m of copies(s)) byLook.get(s.mat).push(g.clone().applyMatrix4(m));
        g.dispose();
      }
      const meshes = [...byLook].map(([look, list]) => {
        const g = T.mergeVertices(T.mergeGeometries(list), 1e-5); list.forEach(x => x.dispose());
        return new T.Mesh(g, get(look));
      });
      return { name: part.name, info: part.info || '', group: part.group || '', explode: part.explode || null, spin: part.spin || null, move: part.move || null, link: part.link || null, meshes };
    });
  };
  window.HOLO_LOOKS = Object.keys(LOOK);
})();
