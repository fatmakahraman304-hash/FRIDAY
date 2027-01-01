/* Turns a blueprint (core/holo_blueprint.py has checked it) into meshes with real materials, part by part.
   A blueprint is data: nothing in it is ever run as code. */
(function () {
  'use strict';
  const T = THREE;
  const LOOK = {
    steel: { color: '#b9c0c7', metal: 1, rough: .28 }, dark_steel: { color: '#4d545c', metal: 1, rough: .38 }, iron: { color: '#3a3d41', metal: .85, rough: .62 },
    aluminium: { color: '#d3d7da', metal: 1, rough: .4, tex: 'brushed' }, chrome: { color: '#dfe3e7', metal: 1, rough: .13 }, copper: { color: '#c8754a', metal: 1, rough: .28 },
    brass: { color: '#c9a24a', metal: 1, rough: .26 }, gold: { color: '#e3b04b', metal: 1, rough: .18 }, titanium: { color: '#8f8a86', metal: 1, rough: .34 },
    black: { color: '#121316', metal: .1, rough: .45 }, white: { color: '#eceae5', metal: 0, rough: .5 }, plastic: { color: '#3b4048', metal: 0, rough: .42, clear: .4 },
    rubber: { color: '#17181a', metal: 0, rough: .92 }, paint_red: { color: '#a3141a', metal: .35, rough: .3, clear: 1 }, paint_blue: { color: '#17407e', metal: .35, rough: .3, clear: 1 },
    glass: { color: '#cfe4ea', metal: 0, rough: .05, glass: .88 }, dark_glass: { color: '#22303a', metal: 0, rough: .06, glass: .55 }, water: { color: '#2b7f9e', metal: 0, rough: .08, glass: .5 },
    wood: { color: '#8a5a34', metal: 0, rough: .62, tex: 'wood' }, light_wood: { color: '#c39a68', metal: 0, rough: .6, tex: 'wood' }, concrete: { color: '#a9a69f', metal: 0, rough: .9, tex: 'concrete' },
    plaster: { color: '#ece7dd', metal: 0, rough: .88, tex: 'plaster' }, stone: { color: '#8d8577', metal: 0, rough: .86, tex: 'stone' }, brick: { color: '#94523c', metal: 0, rough: .88, tex: 'brick' },
    tile: { color: '#5b3a30', metal: 0, rough: .7, tex: 'tile' }, grass: { color: '#4d6b36', metal: 0, rough: .97, tex: 'grass' }, earth: { color: '#5b4632', metal: 0, rough: .97, tex: 'grass' },
    leather: { color: '#5a3322', metal: 0, rough: .6, tex: 'leather' }, fabric: { color: '#6f7277', metal: 0, rough: .95, tex: 'fabric' }, bone: { color: '#e2d6bd', metal: 0, rough: .6 },
    muscle: { color: '#9d3a35', metal: 0, rough: .5, clear: .3 }, skin: { color: '#cf9b7c', metal: 0, rough: .6 }, leaf: { color: '#3f7a35', metal: 0, rough: .7 },
    glow_blue: { color: '#6fd0ff', glow: 2.4 }, glow_orange: { color: '#ff8a3a', glow: 2.4 }, glow_white: { color: '#fff4e0', glow: 2 }, glow_red: { color: '#ff3b30', glow: 2.2 }, glow_green: { color: '#5dff9b', glow: 2 }
  };
  /* Surfaces are worked out on the graphics card from the place on the part itself: no picture files, sharp at any distance,
     and in their true size (a brick is 25 cm) when the size of the thing is known. */
  const TEX = { wood: 1, concrete: 2, brick: 3, tile: 4, stone: 5, grass: 6, fabric: 7, leather: 8, plaster: 9, brushed: 10 };
  const NOISE = `varying vec3 vOP;varying vec3 vON;uniform float mu;
float h31(vec3 p){p=fract(p*.1031);p+=dot(p,p.zyx+31.32);return fract((p.x+p.y)*p.z);}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fb(vec3 p){return vn(p)*.5+vn(p*2.03+7.)*.27+vn(p*4.1+3.)*.15+vn(p*8.2)*.08;}
float seam(vec2 q,vec2 s,float w,float off,out float id){float r=floor(q.y/s.y);q.x+=off*s.x*mod(r,2.);vec2 c=floor(q/s);id=h31(vec3(c,3.));vec2 f=fract(q/s)*s,d=min(f,s-f),a=fwidth(q)+1e-5;vec2 g=1.-smoothstep(vec2(w)-a,vec2(w)+a,d);return max(g.x,g.y)*clamp(1.5-max(a.x,a.y)/w*.35,0.,1.);}
vec3 surf(out float h,out float r){vec3 p=vOP*mu,n=abs(vON);vec2 q=n.y>n.x&&n.y>n.z?p.xz:n.x>n.z?p.zy:p.xy;float w=max(fwidth(q.x),fwidth(q.y)),far=clamp(1.-w*90.,0.,1.),id=0.,g=0.,b=1.;h=0.;r=0.;vec3 t=vec3(1.);
#if KIND==1
g=seam(q.yx,vec2(1.9,.14),.0016,.37,id);vec3 k=vec3(q.x*1.6,q.y*26.,id*40.);float v=fb(k),l=vn(vec3(q.x*3.,q.y*150.,id*9.));b=.74+v*.42+(l-.5)*.16*far+(id-.5)*.2;t=mix(vec3(1.),vec3(1.04,.97,.9),v);h=-g*.8+l*.12;r=(v-.5)*.2;b*=1.-g*.5;
#elif KIND==2
float v=fb(p*2.2),c=vn(p*70.);b=.84+v*.3;float o=smoothstep(.8,.9,c)*far;b*=1.-o*.25;h=-o*.5+vn(p*160.)*.12*far;
#elif KIND==3
g=seam(q,vec2(.25,.075),.006,.5,id);b=mix(.74+id*.4+(fb(p*30.)-.5)*.3*far,1.,g);t=mix(vec3(1.),vec3(1.5,2.1,2.4),g);h=-g+vn(p*120.)*.2*far;r=g*.1;
#elif KIND==4
g=seam(q,vec2(.3,.3),.0035,0.,id);b=(.88+id*.18+(fb(p*6.)-.5)*.14)*(1.-g*.45);h=-g;r=g*.3;
#elif KIND==5
g=seam(q,vec2(.6,.3),.004,.5,id);float v=fb(p*vec3(5.,9.,5.)+id*20.);b=(.72+v*.4+id*.16)*(1.-g*.5);h=-g+v*.25;
#elif KIND==6
float v=fb(p*1.4),c=vn(p*vec3(95.,30.,95.));b=.62+v*.4+(c-.3)*.55*far;t=mix(vec3(1.),vec3(1.16,1.03,.75),smoothstep(.45,.75,v)*.6);h=c*far;
#elif KIND==7
vec2 c=sin(q*2200.);float f=clamp(1.-w*700.,0.,1.);b=.93+fb(p*8.)*.14+c.x*c.y*.12*f;h=c.x*c.y*.4*f;
#elif KIND==8
float v=vn(p*220.),c=fb(p*9.);b=.86+c*.26-smoothstep(.55,.8,v)*.12*far;h=v*.6*far;r=(c-.5)*.25;
#elif KIND==9
float v=fb(p*1.7);b=.95+v*.1;h=fb(p*90.)*.3*far;
#else
float v=vn(vec3(q.x*6.,q.y*900.,1.));b=.97+v*.05;r=(v-.5)*.22*clamp(1.-w*300.,0.,1.);
#endif
return t*b;}`;
  function surface(m, kind, mu) {
    m.onBeforeCompile = s => {
      s.uniforms.mu = mu;
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vOP;varying vec3 vON;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvOP=position;vON=normal;');
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\n#define KIND ' + kind + '\n' + NOISE)
        .replace('#include <color_fragment>', '#include <color_fragment>\nfloat sH,sR;diffuseColor.rgb*=surf(sH,sR);')
        .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor=clamp(roughnessFactor+sR,.05,1.);')
        .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n{vec3 X=dFdx(-vViewPosition),Y=dFdy(-vViewPosition);float hx=dFdx(sH),hy=dFdy(sH);vec3 a=cross(Y,normal),b=cross(normal,X);float D=dot(X,a);vec3 G=sign(D)*(hx*a+hy*b);normal=normalize(abs(D)*normal-clamp(G*.0035/mu,-abs(D)*.55,abs(D)*.55));}');
    };
    m.customProgramCacheKey = () => 'surface' + kind;
  }
  function material(def, mu) {
    const d = { ...(def?.base ? LOOK[def.base] : {}), ...(def || LOOK.steel) }, m = new T.MeshPhysicalMaterial({
      color: d.color || '#b9c0c7', metalness: d.metal ?? 0, roughness: d.rough ?? .5, side: T.DoubleSide,
      clearcoat: d.clear || 0, clearcoatRoughness: .12
    });
    if (d.glass) { m.transparent = true; m.opacity = 1 - d.glass * .93; m.depthWrite = false; m.envMapIntensity = 1.6; }
    if (TEX[d.tex] && !d.glass) surface(m, TEX[d.tex], mu);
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
    g.translate(0, 0, b - h / 2); g.rotateX(Math.PI / 2);                       // the outline's second number is z, towards the viewer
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
  function outward(g) {                                                        // 1 when its faces look outwards, -1 when inwards (web/holo/strength.js has to know what is inside)
    const p = g.attributes.position.array, [a, b, c] = p; let v = 0;
    for (let i = 0; i < p.length; i += 9) { const x = p[i] - a, y = p[i + 1] - b, z = p[i + 2] - c, X = p[i + 3] - a, Y = p[i + 4] - b, Z = p[i + 5] - c, u = p[i + 6] - a, w = p[i + 7] - b, t = p[i + 8] - c; v += x * (Y * t - Z * w) - y * (X * t - Z * u) + z * (X * w - Y * u); }
    return v < 0 ? -1 : 1;
  }
  const like = d => d?.base || ({ brushed: 'aluminium', grass: 'earth' })[d?.tex] || d?.tex || (d?.glass > .3 ? 'glass' : d?.metal > .5 ? 'steel' : 'plastic');    // what an own material is made of
  /* → [{name, info, group, explode, spin, move, meshes}] with one mesh for each material of a part */
  window.holoBuild = function (plan) {
    const mu = { value: 1 }, cache = {}, get = name => cache[name] ||= material((plan.materials || {})[name] || LOOK[name] || LOOK.steel, mu), all = new T.Box3(), box = new T.Box3();
    const solid = s => { let g = MAKE[s.type](s); g = g.index ? g : T.mergeVertices(g); for (const n of Object.keys(g.attributes)) if (n !== 'position' && n !== 'normal') g.deleteAttribute(n); return g; };
    const out = plan.parts.map(part => {
      const byLook = new Map(), tools = (part.cut || []).flatMap(s => { const g = solid(s); return copies(s).map(m => { const c = g.clone().applyMatrix4(m); c.computeBoundingBox(); return c; }); });
      for (const s of part.shapes) {
        let g = MAKE[s.type](s);
        g = g.index && !tools.length ? g.toNonIndexed() : g;
        for (const n of Object.keys(g.attributes)) if (n !== 'position' && n !== 'normal') g.deleteAttribute(n);
        if (!byLook.has(s.mat)) byLook.set(s.mat, []);
        for (const m of copies(s)) byLook.get(s.mat).push(carve(g.clone().applyMatrix4(m), tools));
        g.dispose();
      }
      const meshes = [...byLook].map(([look, list]) => {
        const runs = list.map(x => [x.attributes.position.count / 3, outward(x)]), g = T.mergeVertices(T.mergeGeometries(list), 1e-5); list.forEach(x => x.dispose());
        const m = new T.Mesh(g, get(look)); m.userData.runs = runs; m.userData.look = LOOK[look] ? look : like((plan.materials || {})[look]); return m;
      });
      tools.forEach(t => t.dispose());
      const own = new T.Box3(); for (const m of meshes) { m.geometry.computeBoundingBox(); own.union(m.geometry.boundingBox); }
      if (part.fix) {
        const c = own.getCenter(new T.Vector3()), f = part.fix, M = new T.Matrix4().makeTranslation(c.x + f.shift[0], c.y + f.shift[1], c.z + f.shift[2]).scale(new T.Vector3(...f.scale)).multiply(new T.Matrix4().makeTranslation(-c.x, -c.y, -c.z));
        for (const m of meshes) m.geometry.applyMatrix4(M); own.applyMatrix4(M);
      }
      all.union(own);
      return { fix: part.fix || null, mat: part.shapes[0].mat, color: '#' + meshes[0].material.color.getHexString(), name: part.name, info: part.info || '', group: part.group || '', explode: part.explode || null, spin: part.spin || null, move: part.move || null, link: part.link || null, meshes };
    });
    const s = all.getSize(new T.Vector3()), big = Math.max(s.x, s.y, s.z) || 1; mu.value = (plan.size_m || 1.5) / big;
    return out;
  };
  /* Takes the cutters out of one solid. A shape that is not closed cannot be cut cleanly: it then stays whole. */
  let knife = null; function carve(g, tools) {
    if (!tools.length) return g; g.computeBoundingBox(); let a = g;
    for (const t of tools) {
      if (!a.boundingBox.intersectsBox(t.boundingBox)) continue;
      try {
        knife ||= Object.assign(new T.Evaluator(), { useGroups: false, attributes: ['position', 'normal'] });
        const x = new T.Brush(a.index ? a : T.mergeVertices(a)), y = new T.Brush(t); x.updateMatrixWorld(); y.updateMatrixWorld();
        const r = knife.evaluate(x, y, T.SUBTRACTION).geometry, n = Math.min(r.drawRange.count, r.index ? r.index.count : r.attributes.position.count); if (!n || !isFinite(n)) continue;
        const c = new T.BufferGeometry(); for (const k of ['position', 'normal']) { const from = r.attributes[k], arr = new Float32Array(n * 3); for (let i = 0; i < n; i++) { const v = r.index ? r.index.getX(i) : i; arr[i * 3] = from.getX(v); arr[i * 3 + 1] = from.getY(v); arr[i * 3 + 2] = from.getZ(v); } c.setAttribute(k, new T.BufferAttribute(arr, 3)); }
        c.computeBoundingBox(); if (a !== g) a.dispose(); a = c;
      } catch (e) { console.warn('kesilemedi: ' + e.message); }
    }
    return a.index ? a.toNonIndexed() : a;
  }
  window.holoMaterial = name => material(LOOK[name], { value: 1 });
  window.HOLO_LOOKS = Object.keys(LOOK);
})();
